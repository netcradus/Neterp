from __future__ import annotations

from decimal import Decimal

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, now_datetime, today

from netryx.inventory.stock_ledger import post_stock_entries
from netryx.inventory.uom_precision import (
	coerce_quantity_value,
	load_uom_precision_overrides,
	validate_quantity_for_uom,
)
from netryx.master_data.validators import get_currency_precision, normalize_text, parse_iso_date
from netryx.netryx.doctype.netryx_purchase_order.netryx_purchase_order import (
	RECEIVABLE_PO_STATUSES,
	_quantize_money,
	compute_purchase_line_totals,
)

GRN_STATUSES = ("Draft", "Posted", "Cancelled")


class NetryxPurchaseReceipt(Document):
	def validate(self) -> None:
		is_internal_post = bool(getattr(frappe, "flags", None) and frappe.flags.get("netryx_grn_posting"))
		if is_internal_post:
			return

		db = getattr(frappe, "db", None)
		use_sql_locks = bool(db and callable(getattr(db, "sql", None)))

		self.purchase_order = normalize_text(self.purchase_order)
		self.warehouse = normalize_text(self.warehouse)
		self.status = normalize_text(self.status) or "Draft"
		self.remarks = (self.remarks or "").strip()

		if self.status not in GRN_STATUSES:
			frappe.throw(_("Invalid Purchase Receipt status: '{0}'.").format(self.status), frappe.ValidationError)

		if not self.is_new():
			if use_sql_locks:
				rows = db.sql("SELECT status FROM `tabNetryx Purchase Receipt` WHERE name=%s FOR UPDATE", (self.name,))
				if not rows:
					frappe.throw(_("Purchase Receipt '{0}' was not found.").format(self.name), frappe.DoesNotExistError)
				prev_status = rows[0][0]
			else:
				prev_doc = self.get_doc_before_save()
				prev_status = prev_doc.status if prev_doc else self.status
			if prev_status != "Draft":
				frappe.throw(
					_("Purchase Receipt '{0}' cannot be modified while in status '{1}'.").format(self.name, prev_status),
					frappe.ValidationError,
				)

		if not self.purchase_order:
			frappe.throw(_("Purchase Order is required."), frappe.ValidationError)

		try:
			self.posting_date = parse_iso_date(self.posting_date or today(), label="Posting date")
		except ValueError as exc:
			frappe.throw(_(str(exc)), frappe.ValidationError)

		if not self.items:
			frappe.throw(_("Add at least one line item to receive."), frappe.ValidationError)

		po_meta, po_lines = _lock_po_and_lines(self.purchase_order, use_sql_locks=use_sql_locks)
		if not po_meta:
			frappe.throw(_("Purchase Order '{0}' was not found.").format(self.purchase_order), frappe.DoesNotExistError)
		if po_meta["status"] not in RECEIVABLE_PO_STATUSES:
			frappe.throw(
				_("Cannot receive goods against Purchase Order '{0}' in status '{1}'.").format(
					self.purchase_order, po_meta["status"]
				),
				frappe.ValidationError,
			)

		# Derive authoritative header values strictly from the locked PO.
		self.company = po_meta["company"]
		self.branch = po_meta.get("branch") or None
		self.supplier = po_meta["supplier"]
		self.supplier_name = po_meta.get("supplier_name") or po_meta["supplier"]
		self.currency = po_meta["currency"]
		if not self.warehouse:
			self.warehouse = po_meta["warehouse"]

		wh_row = _lock_or_get("Netryx Warehouse", self.warehouse, ["status"], use_sql_locks=use_sql_locks)
		if not wh_row or wh_row["status"] != "Active":
			frappe.throw(_("Warehouse '{0}' is missing or inactive.").format(self.warehouse), frappe.ValidationError)
		sup_row = _lock_or_get("Netryx Supplier", self.supplier, ["status"], use_sql_locks=use_sql_locks)
		if not sup_row or sup_row["status"] != "Active":
			frappe.throw(_("Supplier '{0}' is not Active.").format(self.supplier), frappe.ValidationError)

		currency_precision = get_currency_precision(self.currency)
		uom_overrides = load_uom_precision_overrides()
		seen_refs: set[str] = set()

		total_qty = Decimal("0")
		subtotal = Decimal("0")
		tax_total = Decimal("0")
		grand_total = Decimal("0")

		for idx, row in enumerate(self.items, start=1):
			ref = normalize_text(row.source_line_ref)
			if not ref:
				frappe.throw(_("Row {0}: source Purchase Order line reference is required.").format(idx), frappe.ValidationError)
			if ref in seen_refs:
				frappe.throw(_("Row {0}: duplicate Purchase Order line '{1}' in the same receipt.").format(idx, ref), frappe.ValidationError)
			seen_refs.add(ref)

			po_line = po_lines.get(ref)
			if not po_line:
				frappe.throw(
					_("Row {0}: line '{1}' does not belong to Purchase Order '{2}'.").format(idx, ref, self.purchase_order),
					frappe.ValidationError,
				)

			item_meta = _lock_or_get(
				"Netryx Item",
				po_line["item"],
				["status", "is_stock_item", "item_code", "item_name", "uom"],
				use_sql_locks=use_sql_locks,
			)
			if not item_meta or item_meta["status"] != "Active":
				frappe.throw(_("Row {0}: Item '{1}' is missing or inactive.").format(idx, po_line["item"]), frappe.ValidationError)
			if not cint(item_meta["is_stock_item"]):
				frappe.throw(_("Row {0}: Item '{1}' is not a stock-maintained item.").format(idx, po_line["item"]), frappe.ValidationError)

			row.source_line_ref = ref
			row.item = po_line["item"]
			row.item_code = item_meta["item_code"] or po_line["item"]
			row.item_name = item_meta["item_name"] or po_line["item"]
			row.uom = po_line["uom"] or item_meta["uom"] or "Nos"
			row.line_note = (row.line_note or "").strip()[:140]

			try:
				qty_val = validate_quantity_for_uom(
					row.qty,
					row.uom,
					settings=uom_overrides,
					field_label=f"Row {idx} received quantity",
				)
			except ValueError as exc:
				frappe.throw(_(str(exc)), frappe.ValidationError)
			qty_dec = Decimal(str(qty_val))
			if qty_dec <= 0:
				frappe.throw(_("Row {0}: received quantity must be greater than zero.").format(idx), frappe.ValidationError)

			ordered_dec = Decimal(str(po_line["qty"] or 0))
			already_received_dec = Decimal(str(po_line["received_qty"] or 0))
			remaining_dec = ordered_dec - already_received_dec
			if qty_dec > remaining_dec:
				frappe.throw(
					_("Row {0}: cannot receive {1} {2} for '{3}'. Remaining ordered quantity is {4}.").format(
						idx, qty_val, row.uom, row.item_code, coerce_quantity_value(float(max(remaining_dec, Decimal("0"))))
					),
					frappe.ValidationError,
				)

			# Copy authoritative pricing & tax strictly from locked PO line.
			rate_dec = Decimal(str(po_line["unit_rate"] or 0))
			tax_rate_dec = Decimal(str(po_line["tax_rate"] or 0))
			row.qty = qty_val
			row.received_qty = 0
			row.unit_rate = float(rate_dec)
			row.tax_rule = po_line.get("tax_rule") or None
			row.tax_code = po_line.get("tax_code") or ""
			row.tax_rate = float(tax_rate_dec)

			l_sub, l_tax, l_tot = compute_purchase_line_totals(qty_dec, rate_dec, tax_rate_dec, currency_precision)
			row.line_subtotal = float(l_sub)
			row.tax_amount = float(l_tax)
			row.line_total = float(l_tot)

			total_qty += qty_dec
			subtotal += l_sub
			tax_total += l_tax
			grand_total += l_tot

		self.total_qty = coerce_quantity_value(float(total_qty))
		self.subtotal = float(_quantize_money(subtotal, currency_precision))
		self.tax_total = float(_quantize_money(tax_total, currency_precision))
		self.grand_total = float(_quantize_money(grand_total, currency_precision))

	def post_receipt_atomically(self) -> list[str]:
		"""Post immutable positive Stock Ledger Entries and update linked PO atomically.

		Caller must execute inside a single MariaDB transaction; any raised error rolls
		back both SLE appends and PO received-qty/status updates.
		"""
		db = getattr(frappe, "db", None)
		use_sql_locks = bool(db and callable(getattr(db, "sql", None)))

		# Lock PO + PO lines BEFORE checking PR state (same canonical order as validate()).
		po_meta, po_lines = _lock_po_and_lines(self.purchase_order, use_sql_locks=use_sql_locks)
		if not po_meta:
			frappe.throw(_("Purchase Order '{0}' was not found.").format(self.purchase_order), frappe.DoesNotExistError)
		if po_meta["status"] not in RECEIVABLE_PO_STATUSES:
			frappe.throw(
				_("Cannot post GRN against Purchase Order '{0}' in status '{1}'.").format(
					self.purchase_order, po_meta["status"]
				),
				frappe.ValidationError,
			)

		if use_sql_locks:
			pr_rows = db.sql("SELECT status FROM `tabNetryx Purchase Receipt` WHERE name=%s FOR UPDATE", (self.name,))
			if not pr_rows:
				frappe.throw(_("Purchase Receipt '{0}' was not found.").format(self.name), frappe.DoesNotExistError)
			current_pr_status = pr_rows[0][0]
		else:
			current_pr_status = frappe.db.get_value("Netryx Purchase Receipt", self.name, "status") or self.status

		if current_pr_status != "Draft":
			frappe.throw(
				_("Purchase Receipt '{0}' has already been {1}.").format(self.name, current_pr_status.lower()),
				frappe.DuplicateEntryError,
			)
		if frappe.db.exists(
			"Netryx Stock Ledger Entry",
			{"voucher_doctype": "Netryx Purchase Receipt", "voucher_name": self.name},
		):
			frappe.throw(
				_("Stock Ledger Entries already exist for Purchase Receipt '{0}'.").format(self.name),
				frappe.DuplicateEntryError,
			)

		# Re-check over-receipt against locked PO lines immediately prior to posting.
		entries: list[dict] = []
		line_deltas: dict[str, Decimal] = {}
		for idx, row in enumerate(self.items, start=1):
			ref = normalize_text(row.source_line_ref)
			po_line = po_lines.get(ref)
			if not po_line:
				frappe.throw(_("Row {0}: PO line '{1}' no longer exists.").format(idx, ref), frappe.ValidationError)
			qty_dec = Decimal(str(row.qty))
			ordered_dec = Decimal(str(po_line["qty"] or 0))
			already_dec = Decimal(str(po_line["received_qty"] or 0))
			if already_dec + qty_dec > ordered_dec:
				frappe.throw(
					_("Row {0}: over-receipt blocked for '{1}'. Remaining: {2}, Attempted: {3}.").format(
						idx, row.item_code or row.item, coerce_quantity_value(float(max(ordered_dec - already_dec, Decimal("0")))), row.qty
					),
					frappe.ValidationError,
				)
			line_deltas[ref] = line_deltas.get(ref, Decimal("0")) + qty_dec
			entries.append({
				"item": row.item,
				"warehouse": self.warehouse,
				"uom": row.uom,
				"voucher_doctype": "Netryx Purchase Receipt",
				"voucher_name": self.name,
				"voucher_detail_no": ref,
				"qty_delta": float(qty_dec),
				"valuation_rate": float(Decimal(str(po_line["unit_rate"] or 0))),
				"remarks": f"GRN {self.name} for PO {self.purchase_order}",
			})

		posted_sles = post_stock_entries(entries, allow_negative=False)

		# Update PO lines & PO header atomically using the locked rows.
		new_received_total = Decimal("0")
		all_fully_received = True
		for line_name, po_line in po_lines.items():
			updated_received = Decimal(str(po_line["received_qty"] or 0)) + line_deltas.get(line_name, Decimal("0"))
			ordered_dec = Decimal(str(po_line["qty"] or 0))
			if updated_received < ordered_dec:
				all_fully_received = False
			new_received_total += updated_received
			if line_name in line_deltas:
				frappe.db.set_value(
					"Netryx Purchase Line",
					line_name,
					"received_qty",
					coerce_quantity_value(float(updated_received)),
					update_modified=False,
				)

		new_po_status = "Received" if all_fully_received else "Partially Received"
		prev_flag = frappe.flags.get("netryx_grn_update")
		frappe.flags.netryx_grn_update = True
		try:
			frappe.db.set_value(
				"Netryx Purchase Order",
				self.purchase_order,
				{
					"received_qty_total": coerce_quantity_value(float(new_received_total)),
					"status": new_po_status,
				},
				update_modified=True,
			)
		finally:
			frappe.flags.netryx_grn_update = prev_flag

		actor = frappe.session.user or "Administrator"
		posted_ts = now_datetime()
		prev_post_flag = frappe.flags.get("netryx_grn_posting")
		frappe.flags.netryx_grn_posting = True
		try:
			self.db_set(
				{
					"status": "Posted",
					"posted_by": actor,
					"posted_at": posted_ts,
				},
				update_modified=True,
			)
		finally:
			frappe.flags.netryx_grn_posting = prev_post_flag

		self.status = "Posted"
		self.posted_by = actor
		self.posted_at = posted_ts
		return posted_sles

	def on_trash(self) -> None:
		if self.status != "Draft":
			frappe.throw(
				_("Posted or cancelled Purchase Receipts cannot be deleted (audit & stock ledger integrity)."),
				frappe.ValidationError,
			)


def _lock_or_get(doctype: str, name: str, fields: list[str], *, use_sql_locks: bool) -> dict | None:
	if not name:
		return None
	if use_sql_locks:
		cols = ", ".join(f"`{f}`" for f in fields)
		rows = frappe.db.sql(f"SELECT {cols} FROM `tab{doctype}` WHERE name=%s FOR UPDATE", (name,))
		if not rows:
			return None
		return dict(zip(fields, rows[0]))
	val = frappe.db.get_value(doctype, name, fields, as_dict=True)
	return dict(val) if val else None


def _lock_po_and_lines(po_name: str, *, use_sql_locks: bool) -> tuple[dict | None, dict[str, dict]]:
	po_fields = ["company", "branch", "supplier", "supplier_name", "warehouse", "currency", "status"]
	line_fields = [
		"name", "item", "item_code", "item_name", "uom",
		"qty", "received_qty", "unit_rate", "tax_rule", "tax_code", "tax_rate",
	]
	po_meta = _lock_or_get("Netryx Purchase Order", po_name, po_fields, use_sql_locks=use_sql_locks)
	if not po_meta:
		return None, {}
	if use_sql_locks:
		cols = ", ".join(f"`{f}`" for f in line_fields)
		rows = frappe.db.sql(
			f"SELECT {cols} FROM `tabNetryx Purchase Line` "
			"WHERE parent=%s AND parenttype='Netryx Purchase Order' AND parentfield='items' "
			"ORDER BY name FOR UPDATE",
			(po_name,),
		)
		lines = {r[0]: dict(zip(line_fields, r)) for r in rows}
	else:
		rows = frappe.get_all(
			"Netryx Purchase Line",
			filters={"parent": po_name, "parenttype": "Netryx Purchase Order", "parentfield": "items"},
			fields=line_fields,
			order_by="idx asc",
		)
		lines = {r["name"]: dict(r) for r in rows}
	return po_meta, lines
