"""Tenant Inventory, Immutable Stock Ledger, Transfer & Adjustment APIs."""

import json
from typing import Any

import frappe
from frappe import _
from frappe.defaults import set_default
from frappe.utils import cint, flt, today

from netryx.inventory import stock_ledger
from netryx.inventory.uom_precision import (
	UOM_SETTINGS_DEFAULT_KEY,
	coerce_quantity_value,
	format_quantity,
	get_effective_uom_settings_payload,
	get_uom_rule,
	load_uom_precision_overrides,
	normalize_uom_overrides,
	validate_quantity_for_uom,
)
from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.guards import require_tenant_admin, require_tenant_member

TRANSFER_DOCTYPE = "Netryx Stock Transfer"
ADJUSTMENT_DOCTYPE = "Netryx Stock Adjustment"
SLE_DOCTYPE = "Netryx Stock Ledger Entry"


def _parse_items(items: list[dict] | str | None) -> list[dict]:
	if isinstance(items, str):
		try:
			parsed = json.loads(items)
		except ValueError:
			frappe.throw(_("Invalid items JSON payload."))
	else:
		parsed = items
	if not isinstance(parsed, list) or not parsed:
		frappe.throw(_("At least one item line is required."))
	uom_overrides = load_uom_precision_overrides()
	cleaned = []
	for idx, row in enumerate(parsed, start=1):
		if not isinstance(row, dict):
			frappe.throw(_("Each item line must be an object."))
		item_name = (row.get("item") or "").strip()
		raw_qty = row.get("qty")
		item_uom = (
			frappe.db.get_value("Netryx Item", item_name, "uom") or "Nos"
			if item_name and frappe.db.exists("Netryx Item", item_name)
			else "Nos"
		)
		try:
			qty_val = validate_quantity_for_uom(
				raw_qty,
				item_uom,
				settings=uom_overrides,
				field_label=f"Row {idx} quantity",
			)
		except ValueError as exc:
			frappe.throw(_(str(exc)), frappe.ValidationError)
		cleaned.append({
			"item": item_name,
			"qty": qty_val,
			"valuation_rate": flt(row.get("valuation_rate") or 0, 4),
			"line_note": (row.get("line_note") or "").strip()[:140],
		})
	return cleaned


@frappe.whitelist(methods=["GET"])
def get_uom_precision_settings() -> dict:
	"""Return effective built-in UOM precision rules and tenant overrides."""
	ctx = require_tenant_member()
	return {
		**get_effective_uom_settings_payload(),
		"can_edit": ctx["role_mode"] in ("admin", "super"),
	}


@frappe.whitelist(methods=["POST"])
def save_uom_precision_settings(settings: dict | str) -> dict:
	"""Persist tenant-level UOM quantity precision overrides (Tenant Admin only)."""
	require_tenant_admin()
	if isinstance(settings, str):
		try:
			parsed = json.loads(settings)
		except ValueError:
			frappe.throw(_("Invalid UOM settings JSON payload."), frappe.ValidationError)
	else:
		parsed = settings
	try:
		normalized = normalize_uom_overrides(parsed, strict=True)
	except ValueError as exc:
		frappe.throw(_(str(exc)), frappe.ValidationError)

	set_default(UOM_SETTINGS_DEFAULT_KEY, json.dumps(normalized, sort_keys=True), parent="__default")
	record_admin_audit(
		"Inventory",
		"UOM Precision Settings Updated",
		f"Updated precision rules for {len(normalized)} UOM(s)",
		target=UOM_SETTINGS_DEFAULT_KEY,
	)
	frappe.db.commit()
	return {
		**get_effective_uom_settings_payload(normalized),
		"can_edit": True,
	}


@frappe.whitelist(methods=["GET"])
def get_stock_balances(
	item: str | None = None,
	warehouse: str | None = None,
	search: str | None = None,
) -> dict:
	"""Return live stock balances derived exclusively from Stock Ledger Entries."""
	ctx = require_tenant_member()
	rows = stock_ledger.get_stock_balances(
		item=(item or "").strip() or None,
		warehouse=(warehouse or "").strip() or None,
		search=(search or "").strip() or None,
	)
	total_value = round(sum(flt(r["stock_value"]) for r in rows), 2)
	low_stock_count = sum(1 for r in rows if r["low_stock"])
	return {
		"rows": rows,
		"total_skus": len({r["item"] for r in rows}),
		"total_value": total_value,
		"low_stock_count": low_stock_count,
		"can_edit": ctx["role_mode"] in ("admin", "super"),
	}


@frappe.whitelist(methods=["GET"])
def get_stock_ledger(
	item: str | None = None,
	warehouse: str | None = None,
	voucher_doctype: str | None = None,
	voucher_name: str | None = None,
	limit: int = 40,
	offset: int = 0,
) -> dict:
	"""Return paginated immutable Stock Ledger Entries with filters."""
	require_tenant_member()
	clean_limit = max(1, min(int(limit or 40), 100))
	clean_offset = max(0, int(offset or 0))

	filters: dict[str, Any] = {}
	if item and item.strip():
		filters["item"] = item.strip()
	if warehouse and warehouse.strip():
		filters["warehouse"] = warehouse.strip()
	if voucher_doctype and voucher_doctype.strip():
		filters["voucher_doctype"] = voucher_doctype.strip()
	if voucher_name and voucher_name.strip():
		filters["voucher_name"] = voucher_name.strip()

	total = len(frappe.get_all(SLE_DOCTYPE, filters=filters, pluck="name"))
	rows = frappe.get_all(
		SLE_DOCTYPE,
		filters=filters,
		fields=[
			"name", "posting_datetime", "item", "warehouse", "uom",
			"voucher_doctype", "voucher_name", "qty_delta", "balance_qty_after",
			"valuation_rate", "stock_value_delta", "is_reversal", "reversal_of",
			"posted_by", "remarks",
		],
		order_by="posting_datetime desc, creation desc",
		limit_start=clean_offset,
		limit_page_length=clean_limit,
	)
	item_codes = {
		r.name: r.item_code
		for r in frappe.get_all("Netryx Item", pluck=None, fields=["name", "item_code"])
	} if rows else {}
	wh_codes = {
		r.name: r.warehouse_code
		for r in frappe.get_all("Netryx Warehouse", fields=["name", "warehouse_code"])
	} if rows else {}

	uom_overrides = load_uom_precision_overrides()
	for r in rows:
		uom_label = r.get("uom") or "Nos"
		rule = get_uom_rule(uom_label, settings=uom_overrides)
		qty_raw = flt(r.get("qty_delta"), 6)
		bal_raw = flt(r.get("balance_qty_after"), 6)
		r["posting_datetime"] = str(r["posting_datetime"])
		r["item_code"] = item_codes.get(r["item"], r["item"])
		r["warehouse_code"] = wh_codes.get(r["warehouse"], r["warehouse"])
		r["uom_precision"] = rule["precision"]
		r["must_be_whole_number"] = rule["must_be_whole_number"]
		r["qty_delta"] = coerce_quantity_value(qty_raw)
		r["balance_qty_after"] = coerce_quantity_value(bal_raw)
		r["qty_display"] = format_quantity(qty_raw)
		r["balance_display"] = format_quantity(bal_raw)

	return {"rows": rows, "total": total}


@frappe.whitelist(methods=["GET"])
def list_stock_transfers(
	status: str | None = None,
	warehouse: str | None = None,
	limit: int = 25,
	offset: int = 0,
) -> dict:
	"""List Stock Transfers with child item summaries."""
	ctx = require_tenant_member()
	clean_limit = max(1, min(int(limit or 25), 100))
	clean_offset = max(0, int(offset or 0))
	filters: dict[str, Any] = {}
	if status and status.strip():
		filters["status"] = status.strip()
	or_filters = None
	if warehouse and warehouse.strip():
		w = warehouse.strip()
		or_filters = [
			[TRANSFER_DOCTYPE, "from_warehouse", "=", w],
			[TRANSFER_DOCTYPE, "to_warehouse", "=", w],
		]

	total = len(frappe.get_all(TRANSFER_DOCTYPE, filters=filters, or_filters=or_filters, pluck="name"))
	rows = frappe.get_all(
		TRANSFER_DOCTYPE,
		filters=filters,
		or_filters=or_filters,
		fields=["name", "posting_date", "from_warehouse", "to_warehouse", "total_qty", "status", "docstatus", "remarks", "modified"],
		order_by="creation desc",
		limit_start=clean_offset,
		limit_page_length=clean_limit,
	)
	for r in rows:
		r["posting_date"] = str(r["posting_date"])
		r["modified"] = str(r["modified"])
		r["total_qty"] = coerce_quantity_value(flt(r.get("total_qty"), 6))
		r["total_qty_display"] = format_quantity(flt(r.get("total_qty"), 6))
	return {"rows": rows, "total": total, "can_edit": ctx["role_mode"] in ("admin", "super")}


@frappe.whitelist(methods=["POST"])
def create_stock_transfer(
	from_warehouse: str,
	to_warehouse: str,
	items: list[dict] | str,
	posting_date: str | None = None,
	remarks: str | None = None,
	submit: int = 0,
) -> dict:
	"""Create (and optionally submit) a Stock Transfer voucher."""
	require_tenant_admin()
	parsed_items = _parse_items(items)
	doc = frappe.get_doc({
		"doctype": TRANSFER_DOCTYPE,
		"posting_date": posting_date or today(),
		"from_warehouse": (from_warehouse or "").strip(),
		"to_warehouse": (to_warehouse or "").strip(),
		"remarks": (remarks or "").strip(),
		"items": parsed_items,
	})
	doc.insert(ignore_permissions=True)
	record_admin_audit(
		"Inventory",
		"Stock Transfer Created",
		f"Created {doc.name}: {doc.from_warehouse} → {doc.to_warehouse} ({doc.total_qty} qty)",
		target=doc.name,
		reference_doctype=TRANSFER_DOCTYPE,
		reference_name=doc.name,
	)
	if cint(submit):
		doc.submit()
		record_admin_audit(
			"Inventory",
			"Stock Transfer Submitted",
			f"Submitted {doc.name}: posted paired ledger entries",
			target=doc.name,
			reference_doctype=TRANSFER_DOCTYPE,
			reference_name=doc.name,
		)
	frappe.db.commit()
	return {
		"name": doc.name,
		"status": doc.status,
		"docstatus": doc.docstatus,
		"total_qty": doc.total_qty,
	}


@frappe.whitelist(methods=["POST"])
def submit_stock_transfer(name: str) -> dict:
	"""Submit a Draft Stock Transfer and post paired Stock Ledger Entries."""
	require_tenant_admin()
	if not name or not frappe.db.exists(TRANSFER_DOCTYPE, name):
		frappe.throw(_("Stock Transfer not found."), frappe.DoesNotExistError)
	doc = frappe.get_doc(TRANSFER_DOCTYPE, name)
	if doc.docstatus != 0:
		frappe.throw(_("Only Draft Stock Transfers can be submitted."))
	doc.submit()
	record_admin_audit(
		"Inventory",
		"Stock Transfer Submitted",
		f"Submitted {doc.name}: {doc.from_warehouse} → {doc.to_warehouse}",
		target=doc.name,
		reference_doctype=TRANSFER_DOCTYPE,
		reference_name=doc.name,
	)
	frappe.db.commit()
	return {"name": doc.name, "status": doc.status, "docstatus": doc.docstatus}


@frappe.whitelist(methods=["POST"])
def cancel_stock_transfer(name: str) -> dict:
	"""Cancel a Submitted Stock Transfer by appending reversing Stock Ledger Entries."""
	require_tenant_admin()
	if not name or not frappe.db.exists(TRANSFER_DOCTYPE, name):
		frappe.throw(_("Stock Transfer not found."), frappe.DoesNotExistError)
	doc = frappe.get_doc(TRANSFER_DOCTYPE, name)
	if doc.docstatus != 1:
		frappe.throw(_("Only Submitted Stock Transfers can be cancelled."))
	doc.cancel()
	record_admin_audit(
		"Inventory",
		"Stock Transfer Cancelled",
		f"Cancelled {doc.name}: posted reversal ledger entries",
		target=doc.name,
		reference_doctype=TRANSFER_DOCTYPE,
		reference_name=doc.name,
	)
	frappe.db.commit()
	return {"name": doc.name, "status": doc.status, "docstatus": doc.docstatus}


@frappe.whitelist(methods=["GET"])
def list_stock_adjustments(
	status: str | None = None,
	warehouse: str | None = None,
	direction: str | None = None,
	limit: int = 25,
	offset: int = 0,
) -> dict:
	"""List Stock Adjustments with filters and pagination."""
	ctx = require_tenant_member()
	clean_limit = max(1, min(int(limit or 25), 100))
	clean_offset = max(0, int(offset or 0))
	filters: dict[str, Any] = {}
	if status and status.strip():
		filters["status"] = status.strip()
	if warehouse and warehouse.strip():
		filters["warehouse"] = warehouse.strip()
	if direction and direction.strip():
		filters["direction"] = direction.strip()

	total = len(frappe.get_all(ADJUSTMENT_DOCTYPE, filters=filters, pluck="name"))
	rows = frappe.get_all(
		ADJUSTMENT_DOCTYPE,
		filters=filters,
		fields=[
			"name", "posting_date", "warehouse", "adjustment_type", "direction",
			"total_qty", "status", "docstatus", "reason", "modified",
		],
		order_by="creation desc",
		limit_start=clean_offset,
		limit_page_length=clean_limit,
	)
	for r in rows:
		r["posting_date"] = str(r["posting_date"])
		r["modified"] = str(r["modified"])
		r["total_qty"] = coerce_quantity_value(flt(r.get("total_qty"), 6))
		r["total_qty_display"] = format_quantity(flt(r.get("total_qty"), 6))
	return {"rows": rows, "total": total, "can_edit": ctx["role_mode"] in ("admin", "super")}


@frappe.whitelist(methods=["POST"])
def create_stock_adjustment(
	warehouse: str,
	adjustment_type: str,
	direction: str,
	reason: str,
	items: list[dict] | str,
	posting_date: str | None = None,
	submit: int = 0,
) -> dict:
	"""Create (and optionally submit) a Stock Adjustment voucher."""
	require_tenant_admin()
	parsed_items = _parse_items(items)
	doc = frappe.get_doc({
		"doctype": ADJUSTMENT_DOCTYPE,
		"posting_date": posting_date or today(),
		"warehouse": (warehouse or "").strip(),
		"adjustment_type": (adjustment_type or "Count").strip(),
		"direction": (direction or "Increase").strip(),
		"reason": (reason or "").strip(),
		"items": parsed_items,
	})
	doc.insert(ignore_permissions=True)
	record_admin_audit(
		"Inventory",
		"Stock Adjustment Created",
		f"Created {doc.name}: {doc.adjustment_type} ({doc.direction}) at {doc.warehouse} ({doc.total_qty} qty)",
		target=doc.name,
		reference_doctype=ADJUSTMENT_DOCTYPE,
		reference_name=doc.name,
	)
	if cint(submit):
		doc.submit()
		record_admin_audit(
			"Inventory",
			"Stock Adjustment Submitted",
			f"Submitted {doc.name}: posted stock ledger adjustment",
			target=doc.name,
			reference_doctype=ADJUSTMENT_DOCTYPE,
			reference_name=doc.name,
		)
	frappe.db.commit()
	return {
		"name": doc.name,
		"status": doc.status,
		"docstatus": doc.docstatus,
		"total_qty": doc.total_qty,
	}


@frappe.whitelist(methods=["POST"])
def submit_stock_adjustment(name: str) -> dict:
	"""Submit a Draft Stock Adjustment and post Stock Ledger Entries."""
	require_tenant_admin()
	if not name or not frappe.db.exists(ADJUSTMENT_DOCTYPE, name):
		frappe.throw(_("Stock Adjustment not found."), frappe.DoesNotExistError)
	doc = frappe.get_doc(ADJUSTMENT_DOCTYPE, name)
	if doc.docstatus != 0:
		frappe.throw(_("Only Draft Stock Adjustments can be submitted."))
	doc.submit()
	record_admin_audit(
		"Inventory",
		"Stock Adjustment Submitted",
		f"Submitted {doc.name}: {doc.adjustment_type} ({doc.direction})",
		target=doc.name,
		reference_doctype=ADJUSTMENT_DOCTYPE,
		reference_name=doc.name,
	)
	frappe.db.commit()
	return {"name": doc.name, "status": doc.status, "docstatus": doc.docstatus}


@frappe.whitelist(methods=["POST"])
def cancel_stock_adjustment(name: str) -> dict:
	"""Cancel a Submitted Stock Adjustment by appending reversing Stock Ledger Entries."""
	require_tenant_admin()
	if not name or not frappe.db.exists(ADJUSTMENT_DOCTYPE, name):
		frappe.throw(_("Stock Adjustment not found."), frappe.DoesNotExistError)
	doc = frappe.get_doc(ADJUSTMENT_DOCTYPE, name)
	if doc.docstatus != 1:
		frappe.throw(_("Only Submitted Stock Adjustments can be cancelled."))
	doc.cancel()
	record_admin_audit(
		"Inventory",
		"Stock Adjustment Cancelled",
		f"Cancelled {doc.name}: posted reversal ledger entries",
		target=doc.name,
		reference_doctype=ADJUSTMENT_DOCTYPE,
		reference_name=doc.name,
	)
	frappe.db.commit()
	return {"name": doc.name, "status": doc.status, "docstatus": doc.docstatus}
