"""Read-only Tenant Admin register for existing Purchase and Sales Orders."""

import frappe
from frappe import _
from frappe.utils import flt

from netryx.tenant_api.guards import require_module_access, require_tenant_admin
from netryx.tenant_api.order_register_policy import ORDER_CONFIGS, normalize_order_query


@frappe.whitelist(methods=["GET"])
def get_order_register(
	order_type: str = "purchase",
	search: str | None = None,
	limit: int = 25,
	offset: int = 0,
) -> dict:
	"""List existing order records without changing their workflow state.

	Frappe's normal list permission checks remain active. The fixed order-type
	allowlist and Tenant Admin guard prevent caller-selected DocType access.
	"""
	try:
		require_tenant_admin()
	except frappe.PermissionError:
		if order_type == "sales":
			require_module_access("Sales", allow_sales_role=True)
		else:
			require_module_access("Purchasing")
	try:
		clean_type, clean_search, page_length, start = normalize_order_query(
			order_type,
			search,
			limit,
			offset,
		)
	except ValueError as exc:
		frappe.throw(_(str(exc)), frappe.ValidationError)

	doctype, party_field, party_name_field = ORDER_CONFIGS[clean_type]
	result = {
		"order_type": clean_type,
		"doctype": doctype,
		"available": False,
		"rows": [],
		"has_more": False,
	}
	if not frappe.db.exists("DocType", doctype):
		return result

	meta_fields = {field.fieldname for field in frappe.get_meta(doctype).fields}
	system_fields = {"name", "docstatus", "modified"}
	requested_fields = [
		field
		for field in (
			"name",
			party_field,
			party_name_field,
			"transaction_date",
			"status",
			"docstatus",
			"currency",
			"grand_total",
			"modified",
		)
		if field in system_fields or field in meta_fields
	]
	filters = {}
	or_filters = []
	if clean_search:
		escaped = clean_search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
		pattern = f"%{escaped}%"
		or_filters.append([doctype, "name", "like", pattern])
		for field in (party_field, party_name_field):
			if field in meta_fields:
				or_filters.append([doctype, field, "like", pattern])

	rows = frappe.get_list(
		doctype,
		filters=filters,
		or_filters=or_filters or None,
		fields=requested_fields,
		order_by="modified desc",
		limit_start=start,
		limit_page_length=page_length + 1,
	)
	has_more = len(rows) > page_length
	page_rows = rows[:page_length]
	serialized = []
	for row in page_rows:
		serialized.append({
			"name": row.get("name") or "",
			"party": row.get(party_name_field) or row.get(party_field) or "",
			"transaction_date": str(row.get("transaction_date")) if row.get("transaction_date") else "",
			"status": row.get("status") or "Draft",
			"docstatus": int(row.get("docstatus") or 0),
			"currency": row.get("currency") or "",
			"grand_total": flt(row.get("grand_total")),
			"modified": str(row.get("modified")) if row.get("modified") else "",
		})

	result.update({"available": True, "rows": serialized, "has_more": has_more})
	return result
