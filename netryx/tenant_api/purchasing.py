"""Tenant Admin Purchasing Batch 1 APIs (Purchase Order & Goods Received Note).

Permissions:
- Read endpoints: Tenant Admin, Super Admin, and Tenant Staff (read-only).
- Write / transition / post endpoints: Tenant Admin (or Super Admin) only; Staff blocked.
- Entitlement gate: ``require_active_entitlement()`` blocks Suspended, Expired, and invalid states.

Tenant isolation:
- Site-per-tenant database isolation. Unexpected payload keys (including spoofed ``tenant_id``,
  ``subtotal``, ``tax_total``, ``grand_total``, or ``status``) are strictly rejected.
"""

from __future__ import annotations

import json
from typing import Any

import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime, today

from netryx.inventory.uom_precision import (
	coerce_quantity_value,
	get_uom_rule,
	load_uom_precision_overrides,
)
from netryx.master_data.validators import (
	get_currency_precision,
	is_tax_rule_effective,
	normalize_text,
	parse_iso_date,
)
from netryx.netryx.doctype.netryx_purchase_order.netryx_purchase_order import PO_STATUSES
from netryx.netryx.doctype.netryx_purchase_receipt.netryx_purchase_receipt import GRN_STATUSES
from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.guards import require_active_entitlement, require_tenant_admin, require_tenant_member

PO_DOCTYPE = "Netryx Purchase Order"
PR_DOCTYPE = "Netryx Purchase Receipt"
LINE_DOCTYPE = "Netryx Purchase Line"

_PO_HEADER_FIELDS = (
	"company",
	"branch",
	"supplier",
	"warehouse",
	"price_list",
	"currency",
	"order_date",
	"expected_delivery_date",
	"remarks",
	"items",
)
_PO_LINE_FIELDS = ("item", "qty", "unit_rate", "tax_rule", "line_note")

_PR_HEADER_FIELDS = ("purchase_order", "warehouse", "posting_date", "remarks", "items")
_PR_LINE_FIELDS = ("source_line_ref", "qty", "line_note")

_PO_TRANSITIONS: dict[str, tuple[set[str], str]] = {
	"submit_for_approval": ({"Draft"}, "Pending Approval"),
	"approve": ({"Draft", "Pending Approval"}, "Approved"),
	"reject_to_draft": ({"Pending Approval"}, "Draft"),
	"close": ({"Approved", "Partially Received"}, "Closed"),
	"cancel": ({"Draft", "Pending Approval", "Approved"}, "Cancelled"),
}

class ConcurrencyConflictError(frappe.ValidationError):
	"""Controlled HTTP 409 response for genuine MariaDB ER_CHECKREAD (1020) conflicts."""

	http_status_code = 409


def _is_snapshot_conflict_error(exc: BaseException) -> bool:
	"""Return True strictly for MariaDB ER_CHECKREAD (1020) snapshot conflicts."""
	if not isinstance(exc, frappe.QueryDeadlockError):
		return False
	args = getattr(exc, "args", ()) or ()
	if args and args[0] == 1020:
		return True
	text = str(exc).lower()
	return "1020" in text and "record has changed since last read" in text


def _handle_snapshot_conflict(message: str) -> None:
	db = getattr(frappe, "db", None)
	if db and callable(getattr(db, "rollback", None)):
		db.rollback()
	frappe.throw(_(message), ConcurrencyConflictError)


_MAX_LIMIT = 100
_MAX_OFFSET = 1_000_000


def _escape_like(value: str) -> str:
	return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _parse_int(value: object, default: int, label: str, minimum: int, maximum: int) -> int:
	if value in (None, ""):
		return default
	if isinstance(value, (bool, float)):
		frappe.throw(_("{0} must be a whole number.").format(label), frappe.ValidationError)
	if isinstance(value, str):
		stripped = value.strip()
		if not stripped:
			return default
		try:
			parsed = int(stripped)
		except ValueError:
			frappe.throw(_("{0} must be a whole number.").format(label), frappe.ValidationError)
	elif isinstance(value, int):
		parsed = value
	else:
		frappe.throw(_("{0} must be a whole number.").format(label), frappe.ValidationError)
	return max(minimum, min(parsed, maximum))


def _parse_bool(value: object, default: bool = False) -> bool:
	if value is None or value == "":
		return default
	if isinstance(value, bool):
		return value
	if isinstance(value, int) and value in (0, 1):
		return bool(value)
	if isinstance(value, str) and value.strip().lower() in ("0", "1", "true", "false"):
		return value.strip().lower() in ("1", "true")
	frappe.throw(_("Boolean flag must be true or false."), frappe.ValidationError)
	return default  # pragma: no cover


def _parse_payload(data: dict | str | None) -> dict[str, Any]:
	if isinstance(data, str):
		try:
			data = json.loads(data)
		except ValueError:
			frappe.throw(_("Invalid JSON payload."), frappe.ValidationError)
	if not isinstance(data, dict):
		frappe.throw(_("Payload must be a JSON object."), frappe.ValidationError)
	return data


def _validate_doc_name(value: object, label: str) -> str:
	if not isinstance(value, str) or not value.strip():
		frappe.throw(_("{0} is required.").format(label), frappe.ValidationError)
	return value.strip()


def _validate_text_filter(value: object, label: str) -> str:
	if value is None:
		return ""
	if not isinstance(value, str):
		frappe.throw(_("{0} must be plain text.").format(label), frappe.ValidationError)
	return value.strip()


def _serialize_line(row: Any) -> dict[str, Any]:
	get = row.get if isinstance(row, dict) else lambda k: getattr(row, k, None)
	qty = coerce_quantity_value(flt(get("qty"), 6))
	received_qty = coerce_quantity_value(flt(get("received_qty"), 6))
	remaining_qty = coerce_quantity_value(max(0.0, flt(flt(get("qty"), 6) - flt(get("received_qty"), 6), 6)))
	return {
		"name": get("name"),
		"item": get("item") or "",
		"item_code": get("item_code") or "",
		"item_name": get("item_name") or "",
		"uom": get("uom") or "Nos",
		"qty": qty,
		"received_qty": received_qty,
		"remaining_qty": remaining_qty,
		"unit_rate": flt(get("unit_rate"), 4),
		"tax_rule": get("tax_rule") or "",
		"tax_code": get("tax_code") or "",
		"tax_rate": flt(get("tax_rate"), 4),
		"line_subtotal": flt(get("line_subtotal"), 4),
		"tax_amount": flt(get("tax_amount"), 4),
		"line_total": flt(get("line_total"), 4),
		"source_line_ref": get("source_line_ref") or "",
		"line_note": get("line_note") or "",
	}


def _serialize_po(doc_or_row: Any, *, include_items: bool = False) -> dict[str, Any]:
	get = doc_or_row.get if isinstance(doc_or_row, dict) else lambda k: getattr(doc_or_row, k, None)
	out = {
		"name": get("name"),
		"company": get("company") or "",
		"branch": get("branch") or "",
		"supplier": get("supplier") or "",
		"supplier_name": get("supplier_name") or "",
		"warehouse": get("warehouse") or "",
		"price_list": get("price_list") or "",
		"currency": get("currency") or "INR",
		"currency_precision": get_currency_precision(get("currency") or "INR"),
		"order_date": str(get("order_date")) if get("order_date") else "",
		"expected_delivery_date": str(get("expected_delivery_date")) if get("expected_delivery_date") else "",
		"status": get("status") or "Draft",
		"total_qty": coerce_quantity_value(flt(get("total_qty"), 6)),
		"received_qty_total": coerce_quantity_value(flt(get("received_qty_total"), 6)),
		"subtotal": flt(get("subtotal"), 4),
		"tax_total": flt(get("tax_total"), 4),
		"grand_total": flt(get("grand_total"), 4),
		"approved_by": get("approved_by") or "",
		"approved_at": str(get("approved_at")) if get("approved_at") else "",
		"remarks": get("remarks") or "",
		"modified": str(get("modified")) if get("modified") else "",
	}
	if include_items:
		out["items"] = [_serialize_line(r) for r in (get("items") or [])]
	return out


def _serialize_pr(doc_or_row: Any, *, include_items: bool = False) -> dict[str, Any]:
	get = doc_or_row.get if isinstance(doc_or_row, dict) else lambda k: getattr(doc_or_row, k, None)
	out = {
		"name": get("name"),
		"purchase_order": get("purchase_order") or "",
		"company": get("company") or "",
		"branch": get("branch") or "",
		"supplier": get("supplier") or "",
		"supplier_name": get("supplier_name") or "",
		"warehouse": get("warehouse") or "",
		"currency": get("currency") or "INR",
		"currency_precision": get_currency_precision(get("currency") or "INR"),
		"posting_date": str(get("posting_date")) if get("posting_date") else "",
		"status": get("status") or "Draft",
		"total_qty": coerce_quantity_value(flt(get("total_qty"), 6)),
		"subtotal": flt(get("subtotal"), 4),
		"tax_total": flt(get("tax_total"), 4),
		"grand_total": flt(get("grand_total"), 4),
		"posted_by": get("posted_by") or "",
		"posted_at": str(get("posted_at")) if get("posted_at") else "",
		"remarks": get("remarks") or "",
		"modified": str(get("modified")) if get("modified") else "",
	}
	if include_items:
		out["items"] = [_serialize_line(r) for r in (get("items") or [])]
	return out


def _lookup_buying_item_price(item: str, price_list: str | None, on_date: str | None) -> float | None:
	if not item or not price_list or not frappe.db.table_exists("Netryx Item Price"):
		return None
	rows = frappe.get_all(
		"Netryx Item Price",
		filters={"item": item, "price_list": price_list, "is_active": 1},
		fields=["price", "valid_from", "valid_to"],
		order_by="modified desc",
	)
	ref = on_date or today()
	for r in rows:
		v_from = str(r.get("valid_from")) if r.get("valid_from") else None
		v_to = str(r.get("valid_to")) if r.get("valid_to") else None
		if (not v_from or ref >= v_from) and (not v_to or ref <= v_to):
			return flt(r.get("price"), 4)
	return None


@frappe.whitelist(methods=["GET"])
def get_purchasing_options() -> dict[str, Any]:
	"""Return active master options required to build Purchase Orders and GRNs."""
	ctx = require_tenant_member()
	uom_overrides = load_uom_precision_overrides()

	companies = (
		frappe.get_all(
			"Netryx Company",
			filters={"status": "Active"},
			fields=["name", "company_code", "company_name", "default_currency", "is_default"],
			order_by="is_default desc, company_name asc",
		)
		if frappe.db.table_exists("Netryx Company")
		else []
	)
	branches = (
		frappe.get_all(
			"Netryx Branch",
			filters={"status": "Active"},
			fields=["name", "branch_code", "branch_name", "company", "is_default"],
			order_by="company asc, is_default desc, branch_name asc",
		)
		if frappe.db.table_exists("Netryx Branch")
		else []
	)
	suppliers = (
		frappe.get_all(
			"Netryx Supplier",
			filters={"status": "Active"},
			fields=["name", "supplier_code", "supplier_name", "payment_terms_days"],
			order_by="supplier_name asc",
		)
		if frappe.db.table_exists("Netryx Supplier")
		else []
	)
	warehouses = (
		frappe.get_all(
			"Netryx Warehouse",
			filters={"status": "Active"},
			fields=["name", "warehouse_code", "warehouse_name"],
			order_by="warehouse_name asc",
		)
		if frappe.db.table_exists("Netryx Warehouse")
		else []
	)
	raw_items = (
		frappe.get_all(
			"Netryx Item",
			filters={"status": "Active"},
			fields=["name", "item_code", "item_name", "uom", "standard_buy_rate", "is_stock_item"],
			order_by="item_code asc",
		)
		if frappe.db.table_exists("Netryx Item")
		else []
	)
	items = []
	for it in raw_items:
		uom = it.get("uom") or "Nos"
		rule = get_uom_rule(uom, settings=uom_overrides)
		items.append({
			**it,
			"uom": uom,
			"must_be_whole_number": bool(rule["must_be_whole_number"]),
			"quantity_precision": int(rule["precision"]),
		})

	price_lists = (
		frappe.get_all(
			"Netryx Price List",
			filters={"is_active": 1, "classification": "Buying"},
			fields=["name", "price_list_code", "price_list_name", "currency"],
			order_by="price_list_name asc",
		)
		if frappe.db.table_exists("Netryx Price List")
		else []
	)
	raw_taxes = (
		frappe.get_all(
			"Netryx Tax Rule",
			filters={"is_active": 1},
			fields=["name", "tax_code", "tax_name", "tax_rate", "effective_from", "effective_to"],
			order_by="tax_code asc",
		)
		if frappe.db.table_exists("Netryx Tax Rule")
		else []
	)
	tax_rules = [
		{
			"name": t["name"],
			"tax_code": t["tax_code"],
			"tax_name": t["tax_name"],
			"tax_rate": flt(t["tax_rate"], 4),
		}
		for t in raw_taxes
		if is_tax_rule_effective(1, t.get("effective_from"), t.get("effective_to"))
	]

	return {
		"companies": companies,
		"branches": branches,
		"suppliers": suppliers,
		"warehouses": warehouses,
		"items": items,
		"price_lists": price_lists,
		"tax_rules": tax_rules,
		"po_statuses": list(PO_STATUSES),
		"grn_statuses": list(GRN_STATUSES),
		"available": frappe.db.table_exists(PO_DOCTYPE) and frappe.db.table_exists(PR_DOCTYPE),
		"can_edit": ctx["role_mode"] in ("admin", "super"),
	}


@frappe.whitelist(methods=["GET"])
def list_purchase_orders(
	search: str | None = None,
	status: str | None = None,
	company: str | None = None,
	supplier: str | None = None,
	limit: int | str = 25,
	offset: int | str = 0,
) -> dict[str, Any]:
	ctx = require_tenant_member()
	clean_limit = _parse_int(limit, 25, "Limit", 1, _MAX_LIMIT)
	clean_offset = _parse_int(offset, 0, "Offset", 0, _MAX_OFFSET)
	clean_search = _validate_text_filter(search, "Search filter")[:120]
	clean_status = _validate_text_filter(status, "Status filter")
	clean_company = _validate_text_filter(company, "Company filter")
	clean_supplier = _validate_text_filter(supplier, "Supplier filter")

	if not frappe.db.table_exists(PO_DOCTYPE):
		return {"rows": [], "total": 0, "available": False, "can_edit": ctx["role_mode"] in ("admin", "super")}

	filters: dict[str, Any] = {}
	if clean_status:
		if clean_status not in PO_STATUSES:
			frappe.throw(_("Invalid Purchase Order status filter."), frappe.ValidationError)
		filters["status"] = clean_status
	if clean_company:
		filters["company"] = clean_company
	if clean_supplier:
		filters["supplier"] = clean_supplier

	or_filters = None
	if clean_search:
		pat = f"%{_escape_like(clean_search)}%"
		or_filters = [
			[PO_DOCTYPE, "name", "like", pat],
			[PO_DOCTYPE, "supplier", "like", pat],
			[PO_DOCTYPE, "supplier_name", "like", pat],
		]

	count_rows = frappe.get_all(
		PO_DOCTYPE,
		filters=filters,
		or_filters=or_filters,
		fields=[{"COUNT": "name", "as": "total"}],
		limit_page_length=1,
	)
	total = cint(count_rows[0].get("total")) if count_rows else 0
	rows = frappe.get_all(
		PO_DOCTYPE,
		filters=filters,
		or_filters=or_filters,
		fields=[
			"name", "company", "branch", "supplier", "supplier_name", "warehouse",
			"price_list", "currency", "order_date", "expected_delivery_date",
			"status", "total_qty", "received_qty_total", "subtotal", "tax_total",
			"grand_total", "approved_by", "approved_at", "remarks", "modified",
		],
		order_by="modified desc",
		start=clean_offset,
		page_length=clean_limit,
	)
	return {
		"rows": [_serialize_po(r) for r in rows],
		"total": total,
		"available": True,
		"can_edit": ctx["role_mode"] in ("admin", "super"),
	}


@frappe.whitelist(methods=["GET"])
def get_purchase_order(name: str) -> dict[str, Any]:
	ctx = require_tenant_member()
	clean_name = _validate_doc_name(name, "Purchase Order ID")
	if not frappe.db.exists(PO_DOCTYPE, clean_name):
		frappe.throw(_("Purchase Order not found."), frappe.DoesNotExistError)
	doc = frappe.get_doc(PO_DOCTYPE, clean_name)
	data = _serialize_po(doc, include_items=True)
	receipts = (
		frappe.get_all(
			PR_DOCTYPE,
			filters={"purchase_order": clean_name},
			fields=["name", "warehouse", "posting_date", "status", "total_qty", "grand_total", "posted_at"],
			order_by="creation desc",
		)
		if frappe.db.table_exists(PR_DOCTYPE)
		else []
	)
	data["receipts"] = [_serialize_pr(r) for r in receipts]
	data["can_edit"] = ctx["role_mode"] in ("admin", "super")
	return data


@frappe.whitelist(methods=["POST"])
def save_purchase_order(data: dict | str, name: str | None = None) -> dict[str, Any]:
	"""Create or update a Draft Purchase Order with strict allowlist and server-computed totals."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="save purchase orders")
	payload = _parse_payload(data)

	unknown_header = set(payload) - set(_PO_HEADER_FIELDS)
	if unknown_header:
		frappe.throw(
			_("Unsupported Purchase Order fields: {0}").format(", ".join(sorted(unknown_header))),
			frappe.ValidationError,
		)

	raw_items = payload.get("items")
	if raw_items is None or not isinstance(raw_items, list) or not raw_items:
		frappe.throw(_("At least one Purchase Order line item is required."), frappe.ValidationError)

	for idx, item_row in enumerate(raw_items, start=1):
		if not isinstance(item_row, dict):
			frappe.throw(_("Row {0}: line item must be an object.").format(idx), frappe.ValidationError)
		unknown_line = set(item_row) - set(_PO_LINE_FIELDS)
		if unknown_line:
			frappe.throw(
				_("Row {0}: unsupported fields: {1}").format(idx, ", ".join(sorted(unknown_line))),
				frappe.ValidationError,
			)

	if name is not None:
		clean_name = _validate_doc_name(name, "Purchase Order ID")
		if not frappe.db.exists(PO_DOCTYPE, clean_name):
			frappe.throw(_("Purchase Order not found."), frappe.DoesNotExistError)
		doc = frappe.get_doc(PO_DOCTYPE, clean_name)
		action_label = "Updated Purchase Order"
	else:
		doc = frappe.new_doc(PO_DOCTYPE)
		doc.status = "Draft"
		action_label = "Created Purchase Order"

	for field in (
		"company", "branch", "supplier", "warehouse", "price_list",
		"currency", "order_date", "expected_delivery_date", "remarks",
	):
		if field in payload:
			doc.set(field, payload[field])

	order_date_for_price = None
	if doc.order_date:
		try:
			order_date_for_price = parse_iso_date(doc.order_date, label="Order date")
		except ValueError as exc:
			frappe.throw(_(str(exc)), frappe.ValidationError)

	doc.set("items", [])
	for item_row in raw_items:
		rate = item_row.get("unit_rate")
		if rate is None or rate == "":
			suggested = _lookup_buying_item_price(
				normalize_text(item_row.get("item")),
				normalize_text(doc.price_list) or None,
				order_date_for_price,
			)
			rate = suggested if suggested is not None else 0
		doc.append("items", {
			"item": item_row.get("item"),
			"qty": item_row.get("qty"),
			"unit_rate": rate,
			"tax_rule": item_row.get("tax_rule"),
			"line_note": item_row.get("line_note"),
		})

	try:
		doc.save(ignore_permissions=True)
	except Exception as exc:
		if _is_snapshot_conflict_error(exc):
			_handle_snapshot_conflict(
				"Another request updated this Purchase Order or numbering sequence simultaneously. Please refresh and try again."
			)
		raise
	record_admin_audit(
		"Purchasing",
		action_label,
		f"{doc.name}: supplier={doc.supplier}, total={doc.grand_total} {doc.currency}",
		target=doc.name,
		reference_doctype=PO_DOCTYPE,
		reference_name=doc.name,
	)
	return _serialize_po(doc, include_items=True)


@frappe.whitelist(methods=["POST"])
def transition_purchase_order(name: str, action: str, remarks: str | None = None) -> dict[str, Any]:
	"""Execute an allowed lifecycle transition on a Purchase Order under a row lock."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="update purchase order status")
	clean_name = _validate_doc_name(name, "Purchase Order ID")
	clean_action = _validate_doc_name(action, "Action").lower()
	if clean_action not in _PO_TRANSITIONS:
		frappe.throw(_("Unsupported Purchase Order action: '{0}'.").format(clean_action), frappe.ValidationError)

	allowed_from, target_status = _PO_TRANSITIONS[clean_action]
	try:
		rows = frappe.db.sql(
			"SELECT status, received_qty_total FROM `tabNetryx Purchase Order` WHERE name=%s FOR UPDATE",
			(clean_name,),
		)
	except Exception as exc:
		if _is_snapshot_conflict_error(exc):
			_handle_snapshot_conflict(
				"This Purchase Order was modified by another request. Please refresh and try again."
			)
		raise
	if not rows:
		frappe.throw(_("Purchase Order not found."), frappe.DoesNotExistError)
	current_status, received_total = rows[0][0], flt(rows[0][1], 6)

	if current_status not in allowed_from:
		frappe.throw(
			_("Cannot perform '{0}' on Purchase Order '{1}' while in status '{2}'.").format(
				clean_action, clean_name, current_status
			),
			frappe.ValidationError,
		)

	if clean_action == "cancel":
		if received_total > 0 or (
			frappe.db.table_exists(PR_DOCTYPE)
			and frappe.db.exists(PR_DOCTYPE, {"purchase_order": clean_name, "status": "Posted"})
		):
			frappe.throw(
				_("Cannot cancel Purchase Order '{0}' because goods have already been received.").format(clean_name),
				frappe.ValidationError,
			)

	updates: dict[str, Any] = {"status": target_status}
	if clean_action == "approve":
		updates["approved_by"] = ctx["user"]
		updates["approved_at"] = now_datetime()
	if remarks is not None:
		clean_remarks = _validate_text_filter(remarks, "Remarks")[:500]
		if clean_remarks:
			updates["remarks"] = clean_remarks

	prev_flag = frappe.flags.get("netryx_grn_update")
	frappe.flags.netryx_grn_update = True
	try:
		frappe.db.set_value(PO_DOCTYPE, clean_name, updates, update_modified=True)
	finally:
		frappe.flags.netryx_grn_update = prev_flag

	record_admin_audit(
		"Purchasing",
		f"PO {clean_action.replace('_', ' ').title()}",
		f"{clean_name}: {current_status} → {target_status}",
		target=clean_name,
		reference_doctype=PO_DOCTYPE,
		reference_name=clean_name,
	)
	return _serialize_po(frappe.get_doc(PO_DOCTYPE, clean_name), include_items=True)


@frappe.whitelist(methods=["GET"])
def list_purchase_receipts(
	search: str | None = None,
	status: str | None = None,
	purchase_order: str | None = None,
	warehouse: str | None = None,
	limit: int | str = 25,
	offset: int | str = 0,
) -> dict[str, Any]:
	ctx = require_tenant_member()
	clean_limit = _parse_int(limit, 25, "Limit", 1, _MAX_LIMIT)
	clean_offset = _parse_int(offset, 0, "Offset", 0, _MAX_OFFSET)
	clean_search = _validate_text_filter(search, "Search filter")[:120]
	clean_status = _validate_text_filter(status, "Status filter")
	clean_po = _validate_text_filter(purchase_order, "Purchase Order filter")
	clean_wh = _validate_text_filter(warehouse, "Warehouse filter")

	if not frappe.db.table_exists(PR_DOCTYPE):
		return {"rows": [], "total": 0, "available": False, "can_edit": ctx["role_mode"] in ("admin", "super")}

	filters: dict[str, Any] = {}
	if clean_status:
		if clean_status not in GRN_STATUSES:
			frappe.throw(_("Invalid Purchase Receipt status filter."), frappe.ValidationError)
		filters["status"] = clean_status
	if clean_po:
		filters["purchase_order"] = clean_po
	if clean_wh:
		filters["warehouse"] = clean_wh

	or_filters = None
	if clean_search:
		pat = f"%{_escape_like(clean_search)}%"
		or_filters = [
			[PR_DOCTYPE, "name", "like", pat],
			[PR_DOCTYPE, "purchase_order", "like", pat],
			[PR_DOCTYPE, "supplier_name", "like", pat],
		]

	count_rows = frappe.get_all(
		PR_DOCTYPE,
		filters=filters,
		or_filters=or_filters,
		fields=[{"COUNT": "name", "as": "total"}],
		limit_page_length=1,
	)
	total = cint(count_rows[0].get("total")) if count_rows else 0
	rows = frappe.get_all(
		PR_DOCTYPE,
		filters=filters,
		or_filters=or_filters,
		fields=[
			"name", "purchase_order", "company", "branch", "supplier", "supplier_name",
			"warehouse", "currency", "posting_date", "status", "total_qty",
			"subtotal", "tax_total", "grand_total", "posted_by", "posted_at",
			"remarks", "modified",
		],
		order_by="modified desc",
		start=clean_offset,
		page_length=clean_limit,
	)
	return {
		"rows": [_serialize_pr(r) for r in rows],
		"total": total,
		"available": True,
		"can_edit": ctx["role_mode"] in ("admin", "super"),
	}


@frappe.whitelist(methods=["GET"])
def get_purchase_receipt(name: str) -> dict[str, Any]:
	ctx = require_tenant_member()
	clean_name = _validate_doc_name(name, "Purchase Receipt ID")
	if not frappe.db.exists(PR_DOCTYPE, clean_name):
		frappe.throw(_("Purchase Receipt not found."), frappe.DoesNotExistError)
	doc = frappe.get_doc(PR_DOCTYPE, clean_name)
	data = _serialize_pr(doc, include_items=True)
	sle_rows = (
		frappe.get_all(
			"Netryx Stock Ledger Entry",
			filters={"voucher_doctype": PR_DOCTYPE, "voucher_name": clean_name},
			fields=["name", "item", "warehouse", "qty_delta", "balance_qty_after", "valuation_rate", "posting_datetime"],
			order_by="creation asc",
		)
		if frappe.db.table_exists("Netryx Stock Ledger Entry")
		else []
	)
	data["stock_ledger_entries"] = sle_rows
	data["can_edit"] = ctx["role_mode"] in ("admin", "super")
	return data


@frappe.whitelist(methods=["POST"])
def create_purchase_receipt(data: dict | str, post_immediately: int | bool | str = 1) -> dict[str, Any]:
	"""Create a GRN against an approved/partially-received PO and optionally post to Stock Ledger atomically."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="create purchase receipts")
	payload = _parse_payload(data)
	should_post = _parse_bool(post_immediately, default=True)

	unknown_header = set(payload) - set(_PR_HEADER_FIELDS)
	if unknown_header:
		frappe.throw(
			_("Unsupported Purchase Receipt fields: {0}").format(", ".join(sorted(unknown_header))),
			frappe.ValidationError,
		)

	raw_items = payload.get("items")
	if raw_items is None or not isinstance(raw_items, list) or not raw_items:
		frappe.throw(_("At least one received line item is required."), frappe.ValidationError)

	for idx, item_row in enumerate(raw_items, start=1):
		if not isinstance(item_row, dict):
			frappe.throw(_("Row {0}: line item must be an object.").format(idx), frappe.ValidationError)
		unknown_line = set(item_row) - set(_PR_LINE_FIELDS)
		if unknown_line:
			frappe.throw(
				_("Row {0}: unsupported fields: {1}").format(idx, ", ".join(sorted(unknown_line))),
				frappe.ValidationError,
			)

	doc = frappe.new_doc(PR_DOCTYPE)
	doc.purchase_order = payload.get("purchase_order")
	if payload.get("warehouse"):
		doc.warehouse = payload.get("warehouse")
	doc.posting_date = payload.get("posting_date") or today()
	doc.remarks = payload.get("remarks") or ""
	doc.status = "Draft"

	for item_row in raw_items:
		doc.append("items", {
			"source_line_ref": item_row.get("source_line_ref"),
			"qty": item_row.get("qty"),
			"line_note": item_row.get("line_note"),
		})

	try:
		doc.insert(ignore_permissions=True)
		posted_sles: list[str] = []
		if should_post:
			posted_sles = doc.post_receipt_atomically()
	except Exception as exc:
		if _is_snapshot_conflict_error(exc):
			_handle_snapshot_conflict(
				"This Purchase Order or receipt sequence was updated by another request. Please refresh and try again."
			)
		raise

	record_admin_audit(
		"Purchasing",
		"Posted Purchase Receipt" if should_post else "Created Draft Purchase Receipt",
		f"{doc.name}: PO={doc.purchase_order}, qty={doc.total_qty}, sle_count={len(posted_sles)}",
		target=doc.name,
		reference_doctype=PR_DOCTYPE,
		reference_name=doc.name,
	)
	out = _serialize_pr(doc, include_items=True)
	out["posted_stock_ledger_entries"] = posted_sles
	return out


@frappe.whitelist(methods=["POST"])
def post_purchase_receipt(name: str) -> dict[str, Any]:
	"""Post an existing Draft Purchase Receipt to the Stock Ledger atomically."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="post purchase receipts")
	clean_name = _validate_doc_name(name, "Purchase Receipt ID")
	if not frappe.db.exists(PR_DOCTYPE, clean_name):
		frappe.throw(_("Purchase Receipt not found."), frappe.DoesNotExistError)

	doc = frappe.get_doc(PR_DOCTYPE, clean_name)
	try:
		posted_sles = doc.post_receipt_atomically()
	except Exception as exc:
		if _is_snapshot_conflict_error(exc):
			_handle_snapshot_conflict(
				"This Purchase Order or receipt was updated by another request. Please refresh and try again."
			)
		raise
	record_admin_audit(
		"Purchasing",
		"Posted Purchase Receipt",
		f"{doc.name}: PO={doc.purchase_order}, qty={doc.total_qty}, sle_count={len(posted_sles)}",
		target=doc.name,
		reference_doctype=PR_DOCTYPE,
		reference_name=doc.name,
	)
	out = _serialize_pr(doc, include_items=True)
	out["posted_stock_ledger_entries"] = posted_sles
	return out
