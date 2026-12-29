"""Tenant Company & Branch Foundation APIs (site-per-tenant isolation).

Permissions:
- Read endpoints: Tenant Admin, Super Admin, and Tenant Staff (read-only).
- Write endpoints: Tenant Admin (or Super Admin) only; Staff strictly blocked.
"""

from __future__ import annotations

import json
from typing import Any

import frappe
from frappe import _
from frappe.utils import cint

from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.guards import require_active_entitlement, require_tenant_admin, require_tenant_member

COMPANY_DOCTYPE = "Netryx Company"
BRANCH_DOCTYPE = "Netryx Branch"

_COMPANY_FIELDS = (
	"company_code",
	"company_name",
	"status",
	"is_default",
	"default_currency",
	"fiscal_year_start",
	"fiscal_year_end",
	"country",
	"tax_id",
	"description",
)
_BRANCH_FIELDS = (
	"branch_code",
	"branch_name",
	"company",
	"status",
	"is_default",
	"phone",
	"email",
	"address",
)
_ALLOWED_STATUSES = ("Active", "Inactive")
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


def _serialize_company(doc_or_row: Any) -> dict[str, Any]:
	get = doc_or_row.get if isinstance(doc_or_row, dict) else lambda k: getattr(doc_or_row, k, None)
	return {
		"name": get("name"),
		"company_code": get("company_code") or "",
		"company_name": get("company_name") or "",
		"status": get("status") or "Active",
		"is_default": cint(get("is_default")),
		"default_currency": get("default_currency") or "INR",
		"fiscal_year_start": str(get("fiscal_year_start")) if get("fiscal_year_start") else "",
		"fiscal_year_end": str(get("fiscal_year_end")) if get("fiscal_year_end") else "",
		"country": get("country") or "",
		"tax_id": get("tax_id") or "",
		"description": get("description") or "",
		"modified": str(get("modified")) if get("modified") else "",
	}


def _serialize_branch(doc_or_row: Any, company_map: dict[str, dict[str, str]] | None = None) -> dict[str, Any]:
	get = doc_or_row.get if isinstance(doc_or_row, dict) else lambda k: getattr(doc_or_row, k, None)
	comp = get("company") or ""
	comp_info = (company_map or {}).get(comp, {})
	return {
		"name": get("name"),
		"branch_code": get("branch_code") or "",
		"branch_name": get("branch_name") or "",
		"company": comp,
		"company_name": comp_info.get("company_name") or "",
		"company_code": comp_info.get("company_code") or "",
		"status": get("status") or "Active",
		"is_default": cint(get("is_default")),
		"phone": get("phone") or "",
		"email": get("email") or "",
		"address": get("address") or "",
		"modified": str(get("modified")) if get("modified") else "",
	}


@frappe.whitelist(methods=["GET"])
def list_companies(
	search: str | None = None,
	status: str | None = None,
	limit: int | str = 50,
	offset: int | str = 0,
) -> dict[str, Any]:
	ctx = require_tenant_member()
	clean_limit = _parse_int(limit, 50, "Limit", 1, _MAX_LIMIT)
	clean_offset = _parse_int(offset, 0, "Offset", 0, _MAX_OFFSET)
	if status is not None and not isinstance(status, str):
		frappe.throw(_("Status filter must be plain text."), frappe.ValidationError)
	if search is not None and not isinstance(search, str):
		frappe.throw(_("Search filter must be plain text."), frappe.ValidationError)

	if not frappe.db.table_exists(COMPANY_DOCTYPE):
		return {"rows": [], "total": 0, "available": False, "can_edit": ctx["role_mode"] in ("admin", "super")}

	filters: dict[str, Any] = {}
	clean_status = (status or "").strip()
	if clean_status:
		if clean_status not in _ALLOWED_STATUSES:
			frappe.throw(_("Invalid status filter."), frappe.ValidationError)
		filters["status"] = clean_status

	or_filters = None
	clean_search = (search or "").strip()[:120]
	if clean_search:
		pat = f"%{_escape_like(clean_search)}%"
		or_filters = [
			[COMPANY_DOCTYPE, "company_code", "like", pat],
			[COMPANY_DOCTYPE, "company_name", "like", pat],
		]

	count_rows = frappe.get_all(
		COMPANY_DOCTYPE,
		filters=filters,
		or_filters=or_filters,
		fields=[{"COUNT": "name", "as": "total"}],
		limit_page_length=1,
	)
	total = cint(count_rows[0].get("total")) if count_rows else 0
	rows = frappe.get_all(
		COMPANY_DOCTYPE,
		filters=filters,
		or_filters=or_filters,
		fields=["name", *_COMPANY_FIELDS, "modified"],
		order_by="is_default desc, company_name asc",
		start=clean_offset,
		page_length=clean_limit,
	)
	return {
		"rows": [_serialize_company(r) for r in rows],
		"total": total,
		"available": True,
		"can_edit": ctx["role_mode"] in ("admin", "super"),
	}


@frappe.whitelist(methods=["POST"])
def save_company(data: dict | str, name: str | None = None) -> dict[str, Any]:
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="save companies")
	payload = _parse_payload(data)
	unknown = set(payload) - set(_COMPANY_FIELDS)
	if unknown:
		frappe.throw(_("Unsupported company fields: {0}").format(", ".join(sorted(unknown))), frappe.ValidationError)

	if name is not None:
		clean_name = _validate_doc_name(name, "Company ID")
		if not frappe.db.exists(COMPANY_DOCTYPE, clean_name):
			frappe.throw(_("Company not found."), frappe.DoesNotExistError)
		doc = frappe.get_doc(COMPANY_DOCTYPE, clean_name)
		action = "Updated Company"
	else:
		doc = frappe.new_doc(COMPANY_DOCTYPE)
		action = "Created Company"

	for field in _COMPANY_FIELDS:
		if field in payload:
			doc.set(field, payload[field])

	doc.save(ignore_permissions=True)
	record_admin_audit(
		"Masters",
		action,
		f"{doc.company_code} — {doc.company_name} ({doc.status})",
		target=doc.name,
		reference_doctype=COMPANY_DOCTYPE,
		reference_name=doc.name,
	)
	return _serialize_company(doc)


@frappe.whitelist(methods=["POST"])
def set_company_status(name: str, status: str) -> dict[str, Any]:
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="update company status")
	clean_name = _validate_doc_name(name, "Company ID")
	clean_status = _validate_doc_name(status, "Status")
	if clean_status not in _ALLOWED_STATUSES:
		frappe.throw(_("Status must be Active or Inactive."), frappe.ValidationError)
	if not frappe.db.exists(COMPANY_DOCTYPE, clean_name):
		frappe.throw(_("Company not found."), frappe.DoesNotExistError)

	doc = frappe.get_doc(COMPANY_DOCTYPE, clean_name)
	doc.status = clean_status
	if clean_status == "Inactive":
		doc.is_default = 0
	doc.save(ignore_permissions=True)
	record_admin_audit(
		"Masters",
		"Changed Company Status",
		f"{doc.company_code} → {clean_status}",
		target=doc.name,
		reference_doctype=COMPANY_DOCTYPE,
		reference_name=doc.name,
	)
	return _serialize_company(doc)


@frappe.whitelist(methods=["GET"])
def list_branches(
	company: str | None = None,
	search: str | None = None,
	status: str | None = None,
	limit: int | str = 50,
	offset: int | str = 0,
) -> dict[str, Any]:
	ctx = require_tenant_member()
	clean_limit = _parse_int(limit, 50, "Limit", 1, _MAX_LIMIT)
	clean_offset = _parse_int(offset, 0, "Offset", 0, _MAX_OFFSET)
	for val, label in ((company, "Company filter"), (status, "Status filter"), (search, "Search filter")):
		if val is not None and not isinstance(val, str):
			frappe.throw(_("{0} must be plain text.").format(label), frappe.ValidationError)

	if not frappe.db.table_exists(BRANCH_DOCTYPE):
		return {"rows": [], "total": 0, "available": False, "can_edit": ctx["role_mode"] in ("admin", "super")}

	filters: dict[str, Any] = {}
	clean_company = (company or "").strip()
	if clean_company:
		filters["company"] = clean_company
	clean_status = (status or "").strip()
	if clean_status:
		if clean_status not in _ALLOWED_STATUSES:
			frappe.throw(_("Invalid status filter."), frappe.ValidationError)
		filters["status"] = clean_status

	or_filters = None
	clean_search = (search or "").strip()[:120]
	if clean_search:
		pat = f"%{_escape_like(clean_search)}%"
		or_filters = [
			[BRANCH_DOCTYPE, "branch_code", "like", pat],
			[BRANCH_DOCTYPE, "branch_name", "like", pat],
		]

	count_rows = frappe.get_all(
		BRANCH_DOCTYPE,
		filters=filters,
		or_filters=or_filters,
		fields=[{"COUNT": "name", "as": "total"}],
		limit_page_length=1,
	)
	total = cint(count_rows[0].get("total")) if count_rows else 0
	rows = frappe.get_all(
		BRANCH_DOCTYPE,
		filters=filters,
		or_filters=or_filters,
		fields=["name", *_BRANCH_FIELDS, "modified"],
		order_by="company asc, is_default desc, branch_name asc",
		start=clean_offset,
		page_length=clean_limit,
	)
	company_ids = sorted({r.get("company") for r in rows if r.get("company")})
	company_map: dict[str, dict[str, str]] = {}
	if company_ids and frappe.db.table_exists(COMPANY_DOCTYPE):
		for comp in frappe.get_all(
			COMPANY_DOCTYPE,
			filters={"name": ["in", company_ids]},
			fields=["name", "company_code", "company_name"],
		):
			company_map[comp["name"]] = comp

	return {
		"rows": [_serialize_branch(r, company_map) for r in rows],
		"total": total,
		"available": True,
		"can_edit": ctx["role_mode"] in ("admin", "super"),
	}


@frappe.whitelist(methods=["POST"])
def save_branch(data: dict | str, name: str | None = None) -> dict[str, Any]:
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="save branches")
	payload = _parse_payload(data)
	unknown = set(payload) - set(_BRANCH_FIELDS)
	if unknown:
		frappe.throw(_("Unsupported branch fields: {0}").format(", ".join(sorted(unknown))), frappe.ValidationError)

	if name is not None:
		clean_name = _validate_doc_name(name, "Branch ID")
		if not frappe.db.exists(BRANCH_DOCTYPE, clean_name):
			frappe.throw(_("Branch not found."), frappe.DoesNotExistError)
		doc = frappe.get_doc(BRANCH_DOCTYPE, clean_name)
		action = "Updated Branch"
	else:
		doc = frappe.new_doc(BRANCH_DOCTYPE)
		action = "Created Branch"

	for field in _BRANCH_FIELDS:
		if field in payload:
			doc.set(field, payload[field])

	doc.save(ignore_permissions=True)
	record_admin_audit(
		"Masters",
		action,
		f"{doc.branch_code} — {doc.branch_name} ({doc.company}, {doc.status})",
		target=doc.name,
		reference_doctype=BRANCH_DOCTYPE,
		reference_name=doc.name,
	)
	company_map: dict[str, dict[str, str]] = {}
	if doc.company and frappe.db.table_exists(COMPANY_DOCTYPE):
		comp = frappe.db.get_value(COMPANY_DOCTYPE, doc.company, ["company_code", "company_name"], as_dict=True)
		if comp:
			company_map[doc.company] = comp
	return _serialize_branch(doc, company_map)


@frappe.whitelist(methods=["POST"])
def set_branch_status(name: str, status: str) -> dict[str, Any]:
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="update branch status")
	clean_name = _validate_doc_name(name, "Branch ID")
	clean_status = _validate_doc_name(status, "Status")
	if clean_status not in _ALLOWED_STATUSES:
		frappe.throw(_("Status must be Active or Inactive."), frappe.ValidationError)
	if not frappe.db.exists(BRANCH_DOCTYPE, clean_name):
		frappe.throw(_("Branch not found."), frappe.DoesNotExistError)

	doc = frappe.get_doc(BRANCH_DOCTYPE, clean_name)
	doc.status = clean_status
	if clean_status == "Inactive":
		doc.is_default = 0
	doc.save(ignore_permissions=True)
	record_admin_audit(
		"Masters",
		"Changed Branch Status",
		f"{doc.branch_code} → {clean_status}",
		target=doc.name,
		reference_doctype=BRANCH_DOCTYPE,
		reference_name=doc.name,
	)
	return _serialize_branch(doc)


@frappe.whitelist(methods=["GET"])
def get_organization_options() -> dict[str, Any]:
	require_tenant_member()
	companies = (
		frappe.get_all(
			COMPANY_DOCTYPE,
			filters={"status": "Active"},
			fields=["name", "company_code", "company_name", "default_currency", "is_default"],
			order_by="is_default desc, company_name asc",
		)
		if frappe.db.table_exists(COMPANY_DOCTYPE)
		else []
	)
	branches = (
		frappe.get_all(
			BRANCH_DOCTYPE,
			filters={"status": "Active"},
			fields=["name", "branch_code", "branch_name", "company", "is_default"],
			order_by="company asc, is_default desc, branch_name asc",
		)
		if frappe.db.table_exists(BRANCH_DOCTYPE)
		else []
	)
	return {"companies": companies, "branches": branches}
