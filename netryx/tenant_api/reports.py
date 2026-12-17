"""Tenant Operational & Administrative Reports APIs."""

import csv
import io
from collections import Counter

import frappe
from frappe import _

from netryx.tenant_api.apps import _load_app_prefs
from netryx.tenant_api.guards import (
	ALL_MODULES,
	ASSIGNABLE_TENANT_ROLES,
	MODULE_ACCESS_DOCTYPE,
	get_assignable_tenant_roles,
	get_entitlement_snapshot,
	get_storage_usage_gb,
	list_tenant_user_names,
	require_tenant_admin,
)

VALID_REPORT_TYPES = ("user_directory", "app_usage", "workflow_approvals", "subscription_storage")


def _safe_csv_cell(val: object) -> str:
	text = "" if val is None else str(val)
	if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
		return f"'{text}"
	return text


def _build_csv(columns: list[dict], rows: list[dict]) -> str:
	buf = io.StringIO()
	writer = csv.writer(buf)
	writer.writerow([col["label"] for col in columns])
	for row in rows:
		writer.writerow([_safe_csv_cell(row.get(col["key"])) for col in columns])
	return buf.getvalue()


def _in_date_range(dt_val: object, from_date: str | None, to_date: str | None) -> bool:
	if not dt_val:
		return not (from_date or to_date)
	date_str = str(dt_val)[:10]
	if from_date and date_str < from_date:
		return False
	if to_date and date_str > to_date:
		return False
	return True


def _report_user_directory(from_date: str | None, to_date: str | None) -> dict:
	tenant_users = list_tenant_user_names(enabled_only=False)
	allowed_roles = set(ASSIGNABLE_TENANT_ROLES) | set(get_assignable_tenant_roles())
	columns = [
		{"key": "full_name", "label": "Full Name"},
		{"key": "email", "label": "Email"},
		{"key": "role", "label": "Assigned Role"},
		{"key": "status", "label": "Status"},
		{"key": "module_count", "label": "Modules"},
		{"key": "last_active", "label": "Last Active"},
		{"key": "creation", "label": "Created On"},
	]
	if not tenant_users:
		return {"columns": columns, "rows": [], "summary": {"total": 0, "active": 0, "inactive": 0}}

	role_rows = frappe.get_all(
		"Has Role",
		filters={"parenttype": "User", "parent": ["in", tenant_users]},
		fields=["parent", "role"],
	)
	role_map: dict[str, str] = {}
	for rr in role_rows:
		if rr.role in allowed_roles and rr.parent not in role_map:
			role_map[rr.parent] = rr.role

	mod_counts: dict[str, int] = {}
	if frappe.db.table_exists(MODULE_ACCESS_DOCTYPE):
		for m in frappe.get_all(
			MODULE_ACCESS_DOCTYPE,
			filters={"user": ["in", tenant_users], "enabled": 1},
			pluck="user",
		):
			mod_counts[m] = mod_counts.get(m, 0) + 1

	users = frappe.get_all(
		"User",
		filters={"name": ["in", tenant_users]},
		fields=["name", "full_name", "email", "enabled", "last_active", "creation"],
		order_by="creation desc",
	)
	rows = []
	active = 0
	for u in users:
		if not _in_date_range(u.creation, from_date, to_date):
			continue
		is_active = bool(u.enabled)
		if is_active:
			active += 1
		rows.append({
			"full_name": u.full_name or u.email or u.name,
			"email": u.email or u.name,
			"role": role_map.get(u.name, "Tenant Staff"),
			"status": "Active" if is_active else "Inactive",
			"module_count": mod_counts.get(u.name, 0),
			"last_active": str(u.last_active)[:19] if u.last_active else "Never",
			"creation": str(u.creation)[:10],
		})

	return {
		"columns": columns,
		"rows": rows,
		"summary": {
			"total": len(rows),
			"active": active,
			"inactive": max(0, len(rows) - active),
		},
	}


def _report_app_usage() -> dict:
	entitlement = get_entitlement_snapshot()
	entitled_set = set(entitlement["modules"])
	prefs = _load_app_prefs()
	active_users = list_tenant_user_names(enabled_only=True)
	total_active = len(active_users)

	counts: Counter[str] = Counter()
	if active_users and frappe.db.table_exists(MODULE_ACCESS_DOCTYPE):
		rows = frappe.get_all(
			MODULE_ACCESS_DOCTYPE,
			filters={"user": ["in", active_users], "enabled": 1},
			pluck="module",
		)
		counts.update(m for m in rows if m)

	columns = [
		{"key": "module", "label": "Application"},
		{"key": "entitled", "label": "Plan Status"},
		{"key": "workspace_enabled", "label": "Workspace Visibility"},
		{"key": "assigned_users", "label": "Assigned Users"},
		{"key": "adoption_pct", "label": "Adoption %"},
	]
	rows = []
	for mod in ALL_MODULES:
		is_entitled = mod in entitled_set
		pref = prefs.get(mod, {})
		visible = bool(pref.get("workspace_enabled", True)) if is_entitled else False
		assigned = counts.get(mod, 0) if is_entitled else 0
		pct = round((assigned / total_active) * 100) if total_active else 0
		rows.append({
			"module": mod,
			"entitled": "Included" if is_entitled else "Restricted",
			"workspace_enabled": "Enabled" if visible else "Hidden / Locked",
			"assigned_users": assigned,
			"adoption_pct": f"{pct}%",
		})

	return {
		"columns": columns,
		"rows": rows,
		"summary": {
			"entitled_apps": sum(1 for mod in ALL_MODULES if mod in entitled_set),
			"active_users": total_active,
		},
	}


def _report_workflow_approvals(
	from_date: str | None,
	to_date: str | None,
	status_filter: str | None = None,
) -> dict:
	columns = [
		{"key": "reference_doctype", "label": "Document Type"},
		{"key": "reference_name", "label": "Record"},
		{"key": "workflow_name", "label": "Workflow"},
		{"key": "current_stage_name", "label": "Stage"},
		{"key": "status", "label": "Status"},
		{"key": "priority", "label": "Priority"},
		{"key": "requested_by", "label": "Requested By"},
		{"key": "amount", "label": "Amount"},
		{"key": "creation", "label": "Requested On"},
	]
	if frappe.db.table_exists("Netryx Approval Request"):
		filters = {}
		if status_filter:
			filters["status"] = status_filter
		reqs = frappe.get_all(
			"Netryx Approval Request",
			filters=filters,
			fields=[
				"reference_doctype",
				"reference_name",
				"workflow_name",
				"current_stage_name",
				"status",
				"priority",
				"requested_by",
				"amount",
				"requested_on",
				"creation",
			],
			order_by="creation desc",
			limit=200,
		)
		rows = []
		pending_count = 0
		approved_count = 0
		rejected_count = 0
		for r in reqs:
			ts = r.requested_on or r.creation
			if not _in_date_range(ts, from_date, to_date):
				continue
			if r.status == "Pending":
				pending_count += 1
			elif r.status == "Approved":
				approved_count += 1
			elif r.status == "Rejected":
				rejected_count += 1
			rows.append({
				"reference_doctype": r.reference_doctype or "",
				"reference_name": r.reference_name or "",
				"workflow_name": r.workflow_name or "",
				"current_stage_name": r.current_stage_name or "",
				"status": r.status or "",
				"priority": r.priority or "Normal",
				"requested_by": r.requested_by or "",
				"amount": float(r.amount or 0),
				"creation": str(ts)[:19],
			})
		return {
			"columns": columns,
			"rows": rows,
			"summary": {
				"total": len(rows),
				"pending": pending_count,
				"approved": approved_count,
				"rejected": rejected_count,
			},
		}

	if not frappe.db.table_exists("Workflow Action"):
		return {"columns": columns, "rows": [], "summary": {"pending": 0, "approved": 0, "total": 0}}

	actions = frappe.get_all(
		"Workflow Action",
		fields=["reference_doctype", "reference_name", "workflow_state", "status", "user", "creation"],
		order_by="creation desc",
		limit=200,
	)
	rows = []
	open_count = 0
	completed_count = 0
	for a in actions:
		if not _in_date_range(a.creation, from_date, to_date):
			continue
		if status_filter and a.status != status_filter:
			continue
		if a.status == "Open":
			open_count += 1
		elif a.status == "Completed":
			completed_count += 1
		rows.append({
			"reference_doctype": a.reference_doctype or "",
			"reference_name": a.reference_name or "",
			"workflow_name": "Frappe Workflow",
			"current_stage_name": a.workflow_state or "",
			"status": a.status or "",
			"priority": "Normal",
			"requested_by": a.user or "",
			"amount": 0,
			"creation": str(a.creation)[:19],
		})

	return {
		"columns": columns,
		"rows": rows,
		"summary": {"total": len(rows), "pending": open_count, "approved": completed_count},
	}


def _report_subscription_storage() -> dict:
	entitlement = get_entitlement_snapshot()
	active_users = len(list_tenant_user_names(enabled_only=True))
	storage_used_gb = get_storage_usage_gb()

	columns = [
		{"key": "resource", "label": "Resource / File Group"},
		{"key": "count", "label": "Records / Seats"},
		{"key": "usage", "label": "Used"},
		{"key": "limit", "label": "Plan Limit"},
		{"key": "utilization", "label": "Utilization"},
	]
	user_limit = entitlement["user_limit"]
	storage_limit = entitlement["storage_limit_gb"]
	user_pct = f"{min(100, round((active_users / user_limit) * 100))}%" if user_limit > 0 else "Unlimited"
	storage_pct = f"{min(100, round((storage_used_gb / storage_limit) * 100))}%" if storage_limit > 0 else "Unlimited"

	rows = [
		{
			"resource": "Active Tenant Users",
			"count": active_users,
			"usage": f"{active_users} users",
			"limit": f"{user_limit} users" if user_limit > 0 else "Unlimited",
			"utilization": user_pct,
		},
		{
			"resource": "Uploaded Workspace Files",
			"count": frappe.db.count("File") if frappe.db.table_exists("File") else 0,
			"usage": f"{storage_used_gb:.4f} GB",
			"limit": f"{storage_limit} GB" if storage_limit > 0 else "Unlimited",
			"utilization": storage_pct,
		},
		{
			"resource": "Entitled Applications",
			"count": len(entitlement["modules"]),
			"usage": f"{len(entitlement['modules'])} active",
			"limit": f"{len(ALL_MODULES)} catalog total",
			"utilization": f"{round((len(entitlement['modules']) / len(ALL_MODULES)) * 100)}%",
		},
	]

	return {
		"columns": columns,
		"rows": rows,
		"summary": {
			"plan": entitlement["plan"],
			"status": entitlement["status"],
			"expiry_date": entitlement["expiry_date"] or "Not specified",
			"storage_used_gb": storage_used_gb,
		},
	}


@frappe.whitelist(methods=["GET"])
def get_reports_overview(from_date: str | None = None, to_date: str | None = None) -> dict:
	"""Return high-level summary cards across all tenant administrative reports."""
	require_tenant_admin()
	users_rep = _report_user_directory(from_date, to_date)
	apps_rep = _report_app_usage()
	wf_rep = _report_workflow_approvals(from_date, to_date)
	sub_rep = _report_subscription_storage()

	return {
		"catalog": [
			{"id": "user_directory", "title": "User Directory & Status", "summary": users_rep["summary"]},
			{"id": "app_usage", "title": "Application Adoption", "summary": apps_rep["summary"]},
			{"id": "workflow_approvals", "title": "Workflow & Approvals", "summary": wf_rep["summary"]},
			{"id": "subscription_storage", "title": "Subscription & Storage Quota", "summary": sub_rep["summary"]},
		],
		"default_report": {
			"report_type": "user_directory",
			**users_rep,
			"csv": _build_csv(users_rep["columns"], users_rep["rows"]),
		},
	}


@frappe.whitelist(methods=["GET"])
def run_report(
	report_type: str = "user_directory",
	from_date: str | None = None,
	to_date: str | None = None,
	status: str | None = None,
) -> dict:
	"""Execute a specific tenant-scoped report and return rows plus sanitized CSV data."""
	require_tenant_admin()

	clean_type = (report_type or "user_directory").strip()
	if clean_type not in VALID_REPORT_TYPES:
		frappe.throw(_("Invalid report type: {0}").format(clean_type))

	if clean_type == "user_directory":
		result = _report_user_directory(from_date, to_date)
	elif clean_type == "app_usage":
		result = _report_app_usage()
	elif clean_type == "workflow_approvals":
		result = _report_workflow_approvals(from_date, to_date, status_filter=(status or "").strip() or None)
	else:
		result = _report_subscription_storage()

	return {
		"report_type": clean_type,
		**result,
		"csv": _build_csv(result["columns"], result["rows"]),
	}
