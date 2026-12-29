from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, today

from netryx.inventory.uom_precision import (
	coerce_quantity_value,
	load_uom_precision_overrides,
	validate_quantity_for_uom,
)
from netryx.master_data.validators import (
	MAX_PRICE_DECIMALS,
	get_currency_precision,
	is_tax_rule_effective,
	normalize_code,
	normalize_text,
	parse_finite_non_negative_decimal,
	parse_iso_date,
	validate_currency_code,
)

PO_STATUSES = (
	"Draft",
	"Pending Approval",
	"Approved",
	"Partially Received",
	"Received",
	"Closed",
	"Cancelled",
)

EDITABLE_PO_STATUSES = frozenset({"Draft"})
RECEIVABLE_PO_STATUSES = frozenset({"Approved", "Partially Received"})


def _quantize_money(value: Decimal, precision: int) -> Decimal:
	quant = Decimal("1") if precision <= 0 else Decimal("1").scaleb(-precision)
	return value.quantize(quant, rounding=ROUND_HALF_UP)


def compute_purchase_line_totals(
	qty_dec: Decimal,
	rate_dec: Decimal,
	tax_rate_dec: Decimal,
	currency_precision: int,
) -> tuple[Decimal, Decimal, Decimal]:
	"""Return server-computed (line_subtotal, tax_amount, line_total) using exact Decimal math."""
	line_subtotal = _quantize_money(qty_dec * rate_dec, currency_precision)
	tax_amount = _quantize_money(line_subtotal * tax_rate_dec / Decimal("100"), currency_precision)
	line_total = _quantize_money(line_subtotal + tax_amount, currency_precision)
	return line_subtotal, tax_amount, line_total


class NetryxPurchaseOrder(Document):
	def validate(self) -> None:
		is_internal_grn_update = bool(getattr(frappe, "flags", None) and frappe.flags.get("netryx_grn_update"))
		if is_internal_grn_update:
			return

		db = getattr(frappe, "db", None)
		use_sql_locks = bool(db and callable(getattr(db, "sql", None)))

		self.company = normalize_text(self.company)
		self.branch = normalize_text(self.branch) or None
		self.supplier = normalize_text(self.supplier)
		self.warehouse = normalize_text(self.warehouse)
		self.price_list = normalize_text(self.price_list) or None
		self.status = normalize_text(self.status) or "Draft"
		self.remarks = (self.remarks or "").strip()

		if self.status not in PO_STATUSES:
			frappe.throw(_("Invalid Purchase Order status: '{0}'.").format(self.status), frappe.ValidationError)

		if not self.is_new():
			if use_sql_locks:
				rows = db.sql("SELECT status FROM `tabNetryx Purchase Order` WHERE name=%s FOR UPDATE", (self.name,))
				if not rows:
					frappe.throw(_("Purchase Order '{0}' was not found.").format(self.name), frappe.DoesNotExistError)
				prev_status = rows[0][0]
			else:
				prev_doc = self.get_doc_before_save()
				prev_status = prev_doc.status if prev_doc else self.status
			if prev_status not in EDITABLE_PO_STATUSES:
				frappe.throw(
					_("Purchase Order '{0}' cannot be edited while in status '{1}'.").format(self.name, prev_status),
					frappe.ValidationError,
				)

		if not self.company:
			frappe.throw(_("Company is required."), frappe.ValidationError)
		if not self.supplier:
			frappe.throw(_("Supplier is required."), frappe.ValidationError)
		if not self.warehouse:
			frappe.throw(_("Target warehouse is required."), frappe.ValidationError)

		try:
			self.order_date = parse_iso_date(self.order_date or today(), label="Order date")
			self.expected_delivery_date = parse_iso_date(self.expected_delivery_date, label="Expected delivery date")
		except ValueError as exc:
			frappe.throw(_(str(exc)), frappe.ValidationError)
		if self.expected_delivery_date and self.order_date and self.expected_delivery_date < self.order_date:
			frappe.throw(_("Expected delivery date cannot be before order date."), frappe.ValidationError)

		if not self.items:
			frappe.throw(_("Add at least one line item to the Purchase Order."), frappe.ValidationError)

		# Canonical lock order: Company -> Branch -> Supplier -> Warehouse -> Price List -> Item -> Tax Rule
		company_row = self._lock_or_get(
			"Netryx Company", self.company, ["status", "default_currency"], use_sql_locks=use_sql_locks
		)
		if not company_row or company_row["status"] != "Active":
			frappe.throw(_("Company '{0}' is missing or inactive.").format(self.company), frappe.ValidationError)

		if self.branch:
			branch_row = self._lock_or_get(
				"Netryx Branch", self.branch, ["status", "company"], use_sql_locks=use_sql_locks
			)
			if not branch_row or branch_row["status"] != "Active":
				frappe.throw(_("Branch '{0}' is missing or inactive.").format(self.branch), frappe.ValidationError)
			if branch_row["company"] != self.company:
				frappe.throw(
					_("Branch '{0}' does not belong to Company '{1}'.").format(self.branch, self.company),
					frappe.ValidationError,
				)

		supplier_row = self._lock_or_get(
			"Netryx Supplier", self.supplier, ["status", "supplier_name"], use_sql_locks=use_sql_locks
		)
		if not supplier_row or supplier_row["status"] != "Active":
			frappe.throw(_("Supplier '{0}' is missing or not Active.").format(self.supplier), frappe.ValidationError)
		self.supplier_name = supplier_row["supplier_name"] or self.supplier

		wh_row = self._lock_or_get("Netryx Warehouse", self.warehouse, ["status"], use_sql_locks=use_sql_locks)
		if not wh_row or wh_row["status"] != "Active":
			frappe.throw(_("Warehouse '{0}' is missing or inactive.").format(self.warehouse), frappe.ValidationError)

		default_currency = normalize_code(company_row.get("default_currency") or "INR")
		if self.price_list:
			pl_row = self._lock_or_get(
				"Netryx Price List", self.price_list, ["is_active", "classification", "currency"], use_sql_locks=use_sql_locks
			)
			if not pl_row or not cint(pl_row["is_active"]):
				frappe.throw(_("Price List '{0}' is missing or inactive.").format(self.price_list), frappe.ValidationError)
			if pl_row["classification"] != "Buying":
				frappe.throw(_("Purchase Orders require a Buying Price List."), frappe.ValidationError)
			pl_currency = normalize_code(pl_row["currency"])
			if self.currency and normalize_code(self.currency) != pl_currency:
				frappe.throw(
					_("Currency '{0}' must match Buying Price List currency '{1}'.").format(
						normalize_code(self.currency), pl_currency
					),
					frappe.ValidationError,
				)
			self.currency = pl_currency
		else:
			try:
				self.currency = validate_currency_code(self.currency or default_currency)
			except ValueError as exc:
				frappe.throw(_(str(exc)), frappe.ValidationError)

		currency_precision = get_currency_precision(self.currency)
		uom_overrides = load_uom_precision_overrides()

		item_ids = sorted({normalize_text(r.item) for r in self.items if normalize_text(r.item)})
		tax_ids = sorted({normalize_text(r.tax_rule) for r in self.items if normalize_text(r.tax_rule)})
		items_map = {
			item_id: self._lock_or_get(
				"Netryx Item",
				item_id,
				["status", "item_code", "item_name", "uom", "is_stock_item"],
				use_sql_locks=use_sql_locks,
			)
			for item_id in item_ids
		}
		tax_map = {
			tax_id: self._lock_or_get(
				"Netryx Tax Rule",
				tax_id,
				["is_active", "tax_code", "tax_rate", "effective_from", "effective_to"],
				use_sql_locks=use_sql_locks,
			)
			for tax_id in tax_ids
		}

		total_qty = Decimal("0")
		subtotal = Decimal("0")
		tax_total = Decimal("0")
		grand_total = Decimal("0")

		for idx, row in enumerate(self.items, start=1):
			item_id = normalize_text(row.item)
			if not item_id:
				frappe.throw(_("Row {0}: Item is required.").format(idx), frappe.ValidationError)
			item_meta = items_map.get(item_id)
			if not item_meta or item_meta["status"] != "Active":
				frappe.throw(_("Row {0}: Item '{1}' is missing or inactive.").format(idx, item_id), frappe.ValidationError)

			row.item = item_id
			row.item_code = item_meta["item_code"] or item_id
			row.item_name = item_meta["item_name"] or item_id
			row.uom = item_meta["uom"] or "Nos"
			row.received_qty = 0
			row.source_line_ref = ""
			row.line_note = (row.line_note or "").strip()[:140]

			try:
				qty_val = validate_quantity_for_uom(
					row.qty,
					row.uom,
					settings=uom_overrides,
					field_label=f"Row {idx} quantity",
				)
			except ValueError as exc:
				frappe.throw(_(str(exc)), frappe.ValidationError)
			qty_dec = Decimal(str(qty_val))
			if qty_dec <= 0:
				frappe.throw(_("Row {0}: quantity must be greater than zero.").format(idx), frappe.ValidationError)
			row.qty = qty_val

			try:
				rate_dec = parse_finite_non_negative_decimal(
					row.unit_rate,
					label=f"Row {idx} unit rate",
					max_decimals=MAX_PRICE_DECIMALS,
				)
			except ValueError as exc:
				frappe.throw(_(str(exc)), frappe.ValidationError)
			row.unit_rate = float(rate_dec)

			tax_id = normalize_text(row.tax_rule) or None
			tax_rate_dec = Decimal("0")
			if tax_id:
				tax_meta = tax_map.get(tax_id)
				if not tax_meta or not is_tax_rule_effective(
					tax_meta["is_active"],
					tax_meta["effective_from"],
					tax_meta["effective_to"],
					on_date=self.order_date,
				):
					frappe.throw(
						_("Row {0}: Tax Rule '{1}' is inactive or not effective on {2}.").format(
							idx, tax_id, self.order_date
						),
						frappe.ValidationError,
					)
				row.tax_rule = tax_id
				row.tax_code = tax_meta["tax_code"] or tax_id
				tax_rate_dec = Decimal(str(tax_meta["tax_rate"] or 0))
				row.tax_rate = float(tax_rate_dec)
			else:
				row.tax_rule = None
				row.tax_code = ""
				row.tax_rate = 0.0

			l_sub, l_tax, l_tot = compute_purchase_line_totals(qty_dec, rate_dec, tax_rate_dec, currency_precision)
			row.line_subtotal = float(l_sub)
			row.tax_amount = float(l_tax)
			row.line_total = float(l_tot)

			total_qty += qty_dec
			subtotal += l_sub
			tax_total += l_tax
			grand_total += l_tot

		self.total_qty = coerce_quantity_value(float(total_qty))
		self.received_qty_total = 0
		self.subtotal = float(_quantize_money(subtotal, currency_precision))
		self.tax_total = float(_quantize_money(tax_total, currency_precision))
		self.grand_total = float(_quantize_money(grand_total, currency_precision))

	def _lock_or_get(self, doctype: str, name: str, fields: list[str], *, use_sql_locks: bool) -> dict | None:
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

	def on_trash(self) -> None:
		db = getattr(frappe, "db", None)
		if db and callable(getattr(db, "sql", None)):
			rows = db.sql(
				"SELECT status FROM `tabNetryx Purchase Order` WHERE name=%s FOR UPDATE",
				(self.name,),
			)
			if not rows:
				frappe.throw(_("Purchase Order '{0}' was not found.").format(self.name), frappe.DoesNotExistError)
			current_status = rows[0][0]
		else:
			current_status = self.status
		if current_status != "Draft":
			frappe.throw(
				_("Only Draft Purchase Orders can be deleted. Cancel or close '{0}' instead.").format(self.name),
				frappe.ValidationError,
			)
		if frappe.db.table_exists("Netryx Purchase Receipt") and frappe.db.exists(
			"Netryx Purchase Receipt", {"purchase_order": self.name}
		):
			frappe.throw(
				_("Cannot delete Purchase Order '{0}' because Purchase Receipts reference it.").format(self.name),
				frappe.LinkExistsError,
			)
