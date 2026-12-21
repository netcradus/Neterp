"""Tenant ERP Master Data APIs (Customer, Supplier, Item, Warehouse).

Permissions:
- Read endpoints: Tenant Admin, Super Admin, and Tenant Staff (read-only).
- Write endpoints: Tenant Admin (or Super Admin) only; Staff strictly blocked.
"""

import json
from typing import Any

import frappe
from frappe import _

from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.guards import require_tenant_admin, require_tenant_member

MASTER_CONFIG: dict[str, dict[str, Any]] = {
	"customer": {
		"doctype": "Netryx Customer",
		"code_field": "customer_code",
		"name_field": "customer_name",
		"list_fields": [
			"name", "customer_code", "customer_name", "status", "email", "phone",
			"credit_limit", "payment_terms_days", "tax_id", "billing_address",
			"shipping_address", "notes", "modified",
		],
		"editable_fields": (
			"customer_code", "customer_name", "status", "email", "phone",
			"credit_limit", "payment_terms_days", "tax_id", "billing_address",
			"shipping_address", "notes",
		),
		"allowed_statuses": ("Active", "On Hold", "Inactive"),
		"label": "Customer",
	},
	"supplier": {
		"doctype": "Netryx Supplier",
		"code_field": "supplier_code",
		"name_field": "supplier_name",
		"list_fields": [
			"name", "supplier_code", "supplier_name", "status", "email", "phone",
			"lead_time_days", "payment_terms_days", "tax_id", "address", "notes", "modified",
		],
		"editable_fields": (
			"supplier_code", "supplier_name", "status", "email", "phone",
			"lead_time_days", "payment_terms_days", "tax_id", "address", "notes",
		),
		"allowed_statuses": ("Active", "On Hold", "Inactive"),
		"label": "Supplier",
	},
	"item": {
		"doctype": "Netryx Item",
		"code_field": "item_code",
		"name_field": "item_name",
		"list_fields": [
			"name", "item_code", "item_name", "item_group", "uom", "status",
			"is_stock_item", "standard_buy_rate", "standard_sell_rate",
			"reorder_level", "default_warehouse", "description", "modified",
		],
		"editable_fields": (
			"item_code", "item_name", "item_group", "uom", "status",
			"is_stock_item", "standard_buy_rate", "standard_sell_rate",
			"reorder_level", "default_warehouse", "description",
		),
		"allowed_statuses": ("Active", "Inactive"),
		"label": "Item",
	},
	"warehouse": {
		"doctype": "Netryx Warehouse",
		"code_field": "warehouse_code",
		"name_field": "warehouse_name",
		"list_fields": [
			"name", "warehouse_code", "warehouse_name", "status",
			"is_default", "address", "notes", "modified",
		],
		"editable_fields": (
			"warehouse_code", "warehouse_name", "status", "is_default", "address", "notes",
		),
		"allowed_statuses": ("Active", "Inactive"),
		"label": "Warehouse",
	},
}


def _cfg(master_type: str) -> dict[str, Any]:
	key = (master_type or "").strip().lower()
	if key not in MASTER_CONFIG:
		frappe.throw(_("Invalid master type: {0}").format(master_type))
	return MASTER_CONFIG[key]


def _parse_data(data: dict | str | None) -> dict:
	if isinstance(data, str):
		try:
			parsed = json.loads(data)
		except ValueError:
			frappe.throw(_("Invalid JSON payload."))
		if not isinstance(parsed, dict):
			frappe.throw(_("Master payload must be an object."))
		return parsed
	if not isinstance(data, dict):
		frappe.throw(_("Master payload must be an object."))
	return data


@frappe.whitelist(methods=["GET"])
def list_masters(
	master_type: str,
	search: str | None = None,
	status: str | None = None,
	limit: int = 25,
	offset: int = 0,
) -> dict:
	"""List Customer, Supplier, Item, or Warehouse records with search and pagination."""
	ctx = require_tenant_member()
	cfg = _cfg(master_type)
	doctype = cfg["doctype"]

	clean_limit = max(1, min(int(limit or 25), 100))
	clean_offset = max(0, int(offset or 0))

	filters: dict[str, Any] = {}
	if status and status.strip():
		filters["status"] = status.strip()

	or_filters = None
	clean_search = (search or "").strip()[:100]
	if clean_search:
		pat = f"%{clean_search}%"
		or_filters = [
			[doctype, cfg["code_field"], "like", pat],
			[doctype, cfg["name_field"], "like", pat],
		]

	total = len(frappe.get_all(doctype, filters=filters, or_filters=or_filters, pluck="name"))
	rows = frappe.get_all(
		doctype,
		filters=filters,
		or_filters=or_filters,
		fields=cfg["list_fields"],
		order_by="modified desc",
		limit_start=clean_offset,
		limit_page_length=clean_limit,
	)
	for row in rows:
		row["modified"] = str(row["modified"])

	return {
		"master_type": master_type,
		"rows": rows,
		"total": total,
		"can_edit": ctx["role_mode"] in ("admin", "super"),
	}


@frappe.whitelist(methods=["GET"])
def get_master(master_type: str, name: str) -> dict:
	"""Fetch one master record by docname."""
	require_tenant_member()
	cfg = _cfg(master_type)
	if not name or not frappe.db.exists(cfg["doctype"], name):
		frappe.throw(_("{0} not found.").format(cfg["label"]), frappe.DoesNotExistError)
	doc = frappe.get_doc(cfg["doctype"], name)
	return {field: doc.get(field) for field in cfg["list_fields"]}


@frappe.whitelist(methods=["POST"])
def save_master(
	master_type: str,
	data: dict | str,
	name: str | None = None,
) -> dict:
	"""Create or update a Customer, Supplier, Item, or Warehouse record (Admin only)."""
	require_tenant_admin()
	cfg = _cfg(master_type)
	doctype = cfg["doctype"]
	payload = _parse_data(data)

	if name:
		if not frappe.db.exists(doctype, name):
			frappe.throw(_("{0} not found.").format(cfg["label"]), frappe.DoesNotExistError)
		doc = frappe.get_doc(doctype, name)
		action_label = f"{cfg['label']} Updated"
	else:
		doc = frappe.new_doc(doctype)
		action_label = f"{cfg['label']} Created"

	for field in cfg["editable_fields"]:
		if field in payload:
			val = payload[field]
			if field == "status" and val and val not in cfg["allowed_statuses"]:
				frappe.throw(_("Invalid status '{0}' for {1}.").format(val, cfg["label"]))
			doc.set(field, val)

	if name:
		doc.save(ignore_permissions=True)
	else:
		doc.insert(ignore_permissions=True)

	code = doc.get(cfg["code_field"])
	label_name = doc.get(cfg["name_field"])
	record_admin_audit(
		"Masters",
		action_label,
		f"{action_label}: {code} ({label_name})",
		target=doc.name,
		reference_doctype=doctype,
		reference_name=doc.name,
	)
	frappe.db.commit()
	return {field: doc.get(field) for field in cfg["list_fields"]}


@frappe.whitelist(methods=["POST"])
def set_master_status(master_type: str, name: str, status: str) -> dict:
	"""Change a master record's status (Admin only)."""
	require_tenant_admin()
	cfg = _cfg(master_type)
	doctype = cfg["doctype"]

	if not name or not frappe.db.exists(doctype, name):
		frappe.throw(_("{0} not found.").format(cfg["label"]), frappe.DoesNotExistError)
	clean_status = (status or "").strip()
	if clean_status not in cfg["allowed_statuses"]:
		frappe.throw(_("Invalid status '{0}' for {1}.").format(clean_status, cfg["label"]))

	doc = frappe.get_doc(doctype, name)
	doc.status = clean_status
	doc.save(ignore_permissions=True)
	record_admin_audit(
		"Masters",
		f"{cfg['label']} Status Updated",
		f"Set {doc.get(cfg['code_field'])} status to {clean_status}",
		target=doc.name,
		reference_doctype=doctype,
		reference_name=doc.name,
	)
	frappe.db.commit()
	return {"name": doc.name, "status": doc.status}


@frappe.whitelist(methods=["GET"])
def get_master_options() -> dict:
	"""Return active Warehouses and stock-maintained Items for Inventory forms."""
	require_tenant_member()
	warehouses = frappe.get_all(
		"Netryx Warehouse",
		filters={"status": "Active"},
		fields=["name", "warehouse_code", "warehouse_name", "is_default"],
		order_by="is_default desc, warehouse_code asc",
	)
	items = frappe.get_all(
		"Netryx Item",
		filters={"status": "Active"},
		fields=["name", "item_code", "item_name", "uom", "is_stock_item", "standard_buy_rate", "default_warehouse"],
		order_by="item_code asc",
	)
	return {"warehouses": warehouses, "items": items}
