"""Centralized immutable stock ledger posting & balance calculation service.

Single source of truth: balances are ALWAYS derived from ``tabNetryx Stock Ledger Entry``.
Concurrent operations acquire deterministic sorted ``FOR UPDATE`` row locks on the
involved ``Netryx Item`` and ``Netryx Warehouse`` master rows to eliminate deadlocks
and prevent overselling / duplicate postings.
"""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import flt, now_datetime

from netryx.inventory.uom_precision import (
	coerce_quantity_value,
	format_quantity,
	get_uom_rule,
	load_uom_precision_overrides,
	validate_quantity_for_uom,
)

SLE_DOCTYPE = "Netryx Stock Ledger Entry"
ITEM_DOCTYPE = "Netryx Item"
WAREHOUSE_DOCTYPE = "Netryx Warehouse"


def _lock_masters(entries: list[dict]) -> None:
	"""Acquire deterministic sorted row locks on involved Items and Warehouses."""
	items = sorted({e["item"] for e in entries if e.get("item")})
	warehouses = sorted({e["warehouse"] for e in entries if e.get("warehouse")})
	for item in items:
		frappe.db.sql(f"SELECT name FROM `tab{ITEM_DOCTYPE}` WHERE name=%s FOR UPDATE", item)
	for wh in warehouses:
		frappe.db.sql(f"SELECT name FROM `tab{WAREHOUSE_DOCTYPE}` WHERE name=%s FOR UPDATE", wh)


def get_stock_balance(item: str, warehouse: str, *, for_update: bool = False) -> float:
	"""Return authoritative on-hand quantity derived purely from Stock Ledger Entries.

	When ``for_update=True`` (used during transactional posting), performs a locking
	current read so MariaDB REPEATABLE READ never returns a stale MVCC snapshot.
	"""
	if not item or not warehouse:
		return 0.0
	if for_update:
		rows = frappe.db.sql(
			f"SELECT qty_delta FROM `tab{SLE_DOCTYPE}` WHERE item=%s AND warehouse=%s FOR UPDATE",
			(item, warehouse),
		)
		return flt(sum(flt(r[0]) for r in rows), 6)
	res = frappe.db.sql(
		f"SELECT COALESCE(SUM(qty_delta), 0) FROM `tab{SLE_DOCTYPE}` WHERE item=%s AND warehouse=%s",
		(item, warehouse),
	)
	return flt(res[0][0] if res else 0.0, 6)


def get_stock_balances(
	item: str | None = None,
	warehouse: str | None = None,
	search: str | None = None,
) -> list[dict]:
	"""Return aggregated stock balances per (item, warehouse) from Stock Ledger Entries."""
	conditions = ["1=1"]
	params: list = []
	if item:
		conditions.append("sle.item = %s")
		params.append(item)
	if warehouse:
		conditions.append("sle.warehouse = %s")
		params.append(warehouse)
	if search and search.strip():
		pat = f"%{search.strip()}%"
		conditions.append("(it.item_code LIKE %s OR it.item_name LIKE %s OR wh.warehouse_code LIKE %s OR wh.warehouse_name LIKE %s)")
		params.extend([pat, pat, pat, pat])

	where_sql = " AND ".join(conditions)
	rows = frappe.db.sql(
		f"""
		SELECT
			sle.item,
			it.item_code,
			it.item_name,
			it.uom,
			it.reorder_level,
			it.standard_buy_rate,
			it.standard_sell_rate,
			sle.warehouse,
			wh.warehouse_code,
			wh.warehouse_name,
			COALESCE(SUM(sle.qty_delta), 0) AS qty_on_hand,
			COALESCE(SUM(sle.stock_value_delta), 0) AS stock_value,
			MAX(sle.posting_datetime) AS last_movement
		FROM `tab{SLE_DOCTYPE}` sle
		LEFT JOIN `tab{ITEM_DOCTYPE}` it ON it.name = sle.item
		LEFT JOIN `tab{WAREHOUSE_DOCTYPE}` wh ON wh.name = sle.warehouse
		WHERE {where_sql}
		GROUP BY sle.item, sle.warehouse, it.item_code, it.item_name, it.uom,
		         it.reorder_level, it.standard_buy_rate, it.standard_sell_rate,
		         wh.warehouse_code, wh.warehouse_name
		ORDER BY it.item_code ASC, wh.warehouse_code ASC
		""",
		tuple(params),
		as_dict=True,
	)
	uom_overrides = load_uom_precision_overrides()
	out = []
	for r in rows:
		uom_label = r.uom or "Nos"
		rule = get_uom_rule(uom_label, settings=uom_overrides)
		qty_raw = flt(r.qty_on_hand, 6)
		reorder_raw = flt(r.reorder_level, 6)
		qty = coerce_quantity_value(qty_raw)
		reorder = coerce_quantity_value(reorder_raw)
		out.append({
			"item": r.item,
			"item_code": r.item_code or r.item,
			"item_name": r.item_name or r.item,
			"uom": uom_label,
			"uom_precision": rule["precision"],
			"must_be_whole_number": rule["must_be_whole_number"],
			"warehouse": r.warehouse,
			"warehouse_code": r.warehouse_code or r.warehouse,
			"warehouse_name": r.warehouse_name or r.warehouse,
			"qty_on_hand": qty,
			"qty_display": format_quantity(qty_raw),
			"stock_value": flt(r.stock_value, 2),
			"reorder_level": reorder,
			"reorder_display": format_quantity(reorder_raw),
			"low_stock": bool(reorder_raw > 0 and qty_raw <= reorder_raw),
			"last_movement": str(r.last_movement) if r.last_movement else None,
		})
	return out


def post_stock_entries(
	entries: list[dict],
	*,
	allow_negative: bool = False,
	is_reversal: bool = False,
) -> list[str]:
	"""Atomically validate, lock, and append immutable Stock Ledger Entries.

	Each entry dict expects:
	  item, warehouse, voucher_doctype, voucher_name, qty_delta
	Optional keys:
	  voucher_detail_no, valuation_rate, posting_datetime, uom, reversal_of, remarks
	"""
	if not entries:
		return []

	_lock_masters(entries)
	uom_overrides = load_uom_precision_overrides()

	running_balances: dict[tuple[str, str], float] = {}
	net_by_pair: dict[tuple[str, str], float] = defaultdict(float)

	# Pre-validate items, warehouses, duplicates, and compute resulting balances.
	for entry in entries:
		item = entry.get("item")
		warehouse = entry.get("warehouse")
		voucher_doctype = entry.get("voucher_doctype")
		voucher_name = entry.get("voucher_name")
		voucher_detail_no = str(entry.get("voucher_detail_no") or "")
		qty_delta = flt(entry.get("qty_delta"), 6)

		if not item or not frappe.db.exists(ITEM_DOCTYPE, item):
			frappe.throw(_("Item '{0}' does not exist.").format(item))
		if not warehouse or not frappe.db.exists(WAREHOUSE_DOCTYPE, warehouse):
			frappe.throw(_("Warehouse '{0}' does not exist.").format(warehouse))
		if not voucher_doctype or not voucher_name:
			frappe.throw(_("Voucher reference is required for stock ledger posting."))
		if qty_delta == 0:
			frappe.throw(_("Stock ledger quantity change cannot be zero."))

		item_meta = frappe.db.get_value(ITEM_DOCTYPE, item, ["is_stock_item", "uom", "status"], as_dict=True)
		if not item_meta or not int(item_meta.is_stock_item or 0):
			frappe.throw(_("Item '{0}' is not marked as a stock item.").format(item))
		if not is_reversal:
			if item_meta.status != "Active":
				frappe.throw(
					_("Cannot post stock entry for {0} Item '{1}'.").format(
						item_meta.status or "inactive", item
					),
					frappe.ValidationError,
				)
			wh_status = frappe.db.get_value(WAREHOUSE_DOCTYPE, warehouse, "status")
			if wh_status != "Active":
				frappe.throw(
					_("Cannot post stock entry for {0} Warehouse '{1}'.").format(
						wh_status or "inactive", warehouse
					),
					frappe.ValidationError,
				)
			raw_qty = entry.get("qty_delta")
			effective_uom = entry.get("uom") or item_meta.uom or "Nos"
			try:
				validate_quantity_for_uom(
					raw_qty,
					effective_uom,
					settings=uom_overrides,
					field_label="Stock quantity",
				)
			except ValueError as exc:
				frappe.throw(_(str(exc)), frappe.ValidationError)

		dup_filter = {
			"voucher_doctype": voucher_doctype,
			"voucher_name": voucher_name,
			"voucher_detail_no": voucher_detail_no,
			"warehouse": warehouse,
			"item": item,
			"is_reversal": 1 if is_reversal else 0,
		}
		if entry.get("reversal_of"):
			dup_filter["reversal_of"] = entry["reversal_of"]
		if frappe.db.exists(SLE_DOCTYPE, dup_filter):
			frappe.throw(
				_("Duplicate stock posting blocked for {0} {1} ({2} / {3}).").format(
					voucher_doctype, voucher_name, item, warehouse
				),
				frappe.DuplicateEntryError,
			)

		pair = (item, warehouse)
		if pair not in running_balances:
			running_balances[pair] = get_stock_balance(item, warehouse, for_update=True)
		net_by_pair[pair] += qty_delta

	if not allow_negative:
		for (item, warehouse), delta in net_by_pair.items():
			projected = flt(running_balances[(item, warehouse)] + delta, 6)
			if projected < 0:
				frappe.throw(
					_("Insufficient stock for {0} in {1}. Available: {2}, Required: {3}.").format(
						item, warehouse, running_balances[(item, warehouse)], abs(delta)
					),
					frappe.ValidationError,
				)

	posted_names: list[str] = []
	posting_ts = now_datetime()
	actor = frappe.session.user or "Administrator"

	prev_flag = frappe.flags.get("netryx_stock_posting")
	frappe.flags.netryx_stock_posting = True
	try:
		for entry in entries:
			item = entry["item"]
			warehouse = entry["warehouse"]
			pair = (item, warehouse)
			qty_delta = flt(entry["qty_delta"], 6)
			valuation_rate = flt(entry.get("valuation_rate") or 0.0, 4)
			new_balance = flt(running_balances[pair] + qty_delta, 6)
			if not allow_negative and new_balance < 0:
				frappe.throw(
					_("Insufficient stock for {0} in {1}. Available: {2}, Change: {3}.").format(
						item, warehouse, running_balances[pair], qty_delta
					),
					frappe.ValidationError,
				)
			running_balances[pair] = new_balance

			uom = entry.get("uom") or frappe.db.get_value(ITEM_DOCTYPE, item, "uom") or "Nos"
			doc = frappe.get_doc({
				"doctype": SLE_DOCTYPE,
				"posting_datetime": entry.get("posting_datetime") or posting_ts,
				"item": item,
				"warehouse": warehouse,
				"uom": uom,
				"voucher_doctype": entry["voucher_doctype"],
				"voucher_name": entry["voucher_name"],
				"voucher_detail_no": str(entry.get("voucher_detail_no") or ""),
				"qty_delta": qty_delta,
				"balance_qty_after": new_balance,
				"valuation_rate": valuation_rate,
				"stock_value_delta": flt(qty_delta * valuation_rate, 2),
				"is_reversal": 1 if is_reversal else 0,
				"reversal_of": entry.get("reversal_of"),
				"posted_by": actor,
				"remarks": entry.get("remarks") or "",
			})
			doc.insert(ignore_permissions=True)
			posted_names.append(doc.name)
	finally:
		frappe.flags.netryx_stock_posting = prev_flag

	return posted_names


def reverse_stock_entries(
	voucher_doctype: str,
	voucher_name: str,
	*,
	allow_negative: bool = False,
	remarks: str | None = None,
) -> list[str]:
	"""Append exact reversing Stock Ledger Entries for a previously posted voucher."""
	originals = frappe.get_all(
		SLE_DOCTYPE,
		filters={
			"voucher_doctype": voucher_doctype,
			"voucher_name": voucher_name,
			"is_reversal": 0,
		},
		fields=[
			"name",
			"item",
			"warehouse",
			"uom",
			"voucher_detail_no",
			"qty_delta",
			"valuation_rate",
		],
		order_by="creation desc",
	)
	if not originals:
		return []

	reversals = []
	for orig in originals:
		if frappe.db.exists(SLE_DOCTYPE, {"reversal_of": orig.name, "is_reversal": 1}):
			continue
		reversals.append({
			"item": orig.item,
			"warehouse": orig.warehouse,
			"uom": orig.uom,
			"voucher_doctype": voucher_doctype,
			"voucher_name": voucher_name,
			"voucher_detail_no": orig.voucher_detail_no or orig.name,
			"qty_delta": -flt(orig.qty_delta, 6),
			"valuation_rate": flt(orig.valuation_rate, 4),
			"reversal_of": orig.name,
			"remarks": remarks or f"Reversal of {orig.name}",
		})
	if not reversals:
		return []

	return post_stock_entries(reversals, allow_negative=allow_negative, is_reversal=True)
