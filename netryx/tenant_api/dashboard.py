"""Tenant Dashboard Overview APIs."""

from collections import Counter

import frappe
from frappe.utils import now_datetime

from netryx.tenant_api.activity_policy import tenant_visible_actor
from netryx.tenant_api.audit import AUDIT_SUBJECT_PREFIX, parse_audit_comment
from netryx.tenant_api.auth import get_branding_snapshot
from netryx.tenant_api.guards import (
	MODULE_ACCESS_DOCTYPE,
	get_entitlement_snapshot,
	get_storage_usage_gb,
	get_user_assigned_modules,
	list_tenant_user_names,
	require_module_access,
	require_tenant_admin,
)


from netryx.tenant_api.workspace import get_dashboard_events_summary, get_dashboard_todos_summary


def _safe_dashboard_todos(ctx: dict) -> dict:
	try:
		return get_dashboard_todos_summary(ctx)
	except Exception:
		return {
			"available": False,
			"can_open_todo": False,
			"open_tasks": [],
			"due_today_tasks": [],
			"overdue_tasks": [],
			"recent_assigned_tasks": [],
		}


def _safe_dashboard_events(ctx: dict) -> dict:
	try:
		return get_dashboard_events_summary(ctx)
	except Exception:
		return {
			"available": False,
			"can_open_calendar": False,
			"today_events": [],
			"upcoming_events": [],
			"pending_invitations": [],
			"recent_events": [],
		}


def _safe_recent_activity(tenant_users: list[str]) -> list[dict]:
	"""Gather recent tenant activity from Admin Audit, Workflow Approval Log, Activity Log, and User updates."""
	items: list[dict] = []
	tenant_set = set(tenant_users)

	if frappe.db.table_exists("Comment"):
		comments = frappe.get_all(
			"Comment",
			filters={"subject": ["like", f"{AUDIT_SUBJECT_PREFIX}%"]},
			fields=["name", "subject", "content", "comment_email", "owner", "creation"],
			order_by="creation desc",
			limit=8,
		)
		for row in comments:
			parsed = parse_audit_comment(row)
			actor = tenant_visible_actor(parsed["actor"], tenant_set)
			if actor is None:
				continue
			items.append({
				"id": parsed["id"],
				"title": f"{parsed['action']}: {parsed['details']}",
				"actor": actor,
				"timestamp": parsed["timestamp"],
				"category": parsed["category"],
			})

	if frappe.db.table_exists("Netryx Approval Log"):
		wf_logs = frappe.get_all(
			"Netryx Approval Log",
			fields=["name", "action", "actor", "reference_doctype", "reference_name", "workflow_name", "creation"],
			order_by="creation desc",
			limit=8,
		)
		for row in wf_logs:
			actor = tenant_visible_actor(row.actor, tenant_set, fallback="Workflow Engine")
			if actor is None:
				continue
			ref = f"{row.reference_doctype} {row.reference_name}".strip() if row.reference_name else (row.workflow_name or "Workflow")
			items.append({
				"id": f"wflog-{row.name}",
				"title": f"{row.action} · {ref}",
				"actor": actor,
				"timestamp": str(row.creation),
				"category": "Workflows",
			})

	# Frappe 17 stores Activity Log as virtual/log backend; guard cleanly.
	try:
		if frappe.db.exists("DocType", "Activity Log") and tenant_users:
			logs = frappe.get_all(
				"Activity Log",
				filters={"user": ["in", tenant_users]},
				fields=["name", "subject", "operation", "user", "creation", "status"],
				order_by="creation desc",
				limit=6,
			)
			for row in logs:
				items.append({
					"id": row.name,
					"title": row.subject or row.operation or "Account activity",
					"actor": row.user,
					"timestamp": str(row.creation),
					"category": row.operation or "Activity",
				})
	except Exception:
		pass

	if len(items) < 6 and tenant_users:
		recent_users = frappe.get_all(
			"User",
			filters={"name": ["in", tenant_users]},
			fields=["name", "full_name", "email", "enabled", "modified"],
			order_by="modified desc",
			limit=5,
		)
		for row in recent_users:
			items.append({
				"id": f"user-{row.name}",
				"title": f"{row.full_name or row.email} ({'Active' if row.enabled else 'Inactive'})",
				"actor": row.email or row.name,
				"timestamp": str(row.modified),
				"category": "User Directory",
			})

	items.sort(key=lambda item: item["timestamp"], reverse=True)
	return items[:8]


def _safe_notifications(user: str, user_used: int, user_limit: int, storage_gb: float, storage_limit: float, entitlement: dict, pending_approvals: int) -> list[dict]:
	"""Return user notifications combined with actionable tenant health alerts."""
	notifications: list[dict] = []

	if frappe.db.table_exists("Notification Log"):
		rows = frappe.get_all(
			"Notification Log",
			filters={"for_user": user},
			fields=["name", "title", "subject", "type", "read", "creation", "document_type", "document_name"],
			order_by="creation desc",
			limit_page_length=6,
		)
		for row in rows:
			link = (
				f"calendar/{row.document_name}" if row.document_type == "Event" and row.document_name
				else f"chat/{row.document_name}" if row.document_type == "ChatRoom" and row.document_name
				else f"email/{row.document_name}" if row.document_type == "Communication" and row.document_name
				else f"todo/{row.document_name}" if row.document_type == "ToDo" and row.document_name
				else ("todo" if row.document_type == "ToDo" else "")
			)
			notifications.append({
				"id": row.name,
				"title": row.title or row.subject or "Notification",
				"type": row.type or "Info",
				"read": bool(row.read),
				"link": link,
				"timestamp": str(row.creation),
			})

	if user_limit > 0 and (user_used / user_limit) >= 0.8:
		notifications.append({
			"id": "alert-user-limit",
			"title": f"User quota at {round((user_used / user_limit) * 100)}% ({user_used} of {user_limit} active users)",
			"type": "Warning",
			"read": False,
			"timestamp": frappe.utils.now(),
		})

	if storage_limit > 0 and (storage_gb / storage_limit) >= 0.8:
		notifications.append({
			"id": "alert-storage-limit",
			"title": f"Storage usage at {round((storage_gb / storage_limit) * 100)}% ({storage_gb:.2f} of {storage_limit} GB)",
			"type": "Warning",
			"read": False,
			"timestamp": frappe.utils.now(),
		})

	if pending_approvals > 0:
		notifications.append({
			"id": "alert-approvals",
			"title": f"{pending_approvals} workflow approval(s) awaiting action",
			"type": "Action",
			"read": False,
			"timestamp": frappe.utils.now(),
		})

	if entitlement["status"] in ("Suspended", "Expired"):
		notifications.append({
			"id": "alert-sub-status",
			"title": f"Subscription status is {entitlement['status']}. Contact Netryx support to restore full service.",
			"type": "Alert",
			"read": False,
			"timestamp": frappe.utils.now(),
		})

	return notifications


@frappe.whitelist(methods=["GET"])
def get_dashboard_overview() -> dict:
	"""Return live Tenant Dashboard KPIs, subscription usage, activity, and notifications."""
	try:
		ctx = require_tenant_admin()
	except frappe.PermissionError:
		ctx = require_module_access("Dashboard")

	is_staff = isinstance(ctx, dict) and ctx.get("role_mode") == "staff"
	if is_staff:
		user = ctx["user"]
		assigned_modules = get_user_assigned_modules(user, ctx=ctx)
		pending_todos = (
			frappe.db.count("ToDo", {"status": "Open", "allocated_to": user})
			if frappe.db.table_exists("ToDo")
			else 0
		)
		pending_tasks = (
			frappe.db.count("Netryx Approval Task", {"status": "Open", "assigned_to": user})
			if frappe.db.table_exists("Netryx Approval Task")
			else 0
		)
		my_files = (
			frappe.db.count("File", {"is_folder": 0, "owner": user})
			if frappe.db.table_exists("File")
			else 0
		)
		unread_notifications = (
			frappe.db.count("Notification Log", {"for_user": user, "read": 0})
			if frappe.db.table_exists("Notification Log")
			else 0
		)
		branding = get_branding_snapshot()
		events_summary = _safe_dashboard_events(ctx)
		staff_notifs = []
		if frappe.db.table_exists("Notification Log"):
			for row in frappe.get_all(
				"Notification Log",
				filters={"for_user": user},
				fields=["name", "title", "subject", "type", "read", "creation", "document_type", "document_name"],
				order_by="creation desc",
				limit_page_length=6,
			):
				link = (
					f"calendar/{row.document_name}" if row.document_type == "Event" and row.document_name
					else f"chat/{row.document_name}" if row.document_type == "ChatRoom" and row.document_name
					else f"email/{row.document_name}" if row.document_type == "Communication" and row.document_name
					else f"todo/{row.document_name}" if row.document_type == "ToDo" and row.document_name
					else ("todo" if row.document_type == "ToDo" else "")
				)
				staff_notifs.append({
					"id": row.name,
					"title": row.title or row.subject or "Notification",
					"type": row.type or "Info",
					"read": bool(row.read),
					"link": link,
					"timestamp": str(row.creation),
				})
		return {
			"staff_mode": True,
			"branding": branding,
			"kpis": {
				"pending_todos": pending_todos,
				"pending_approvals": pending_tasks,
				"my_files": my_files,
				"assigned_modules_count": len(assigned_modules),
				"unread_notifications": unread_notifications,
				"upcoming_events_count": len(events_summary.get("today_events") or []) + len(events_summary.get("upcoming_events") or []),
			},
			"assigned_modules": assigned_modules,
			"events": events_summary,
			"tasks": _safe_dashboard_todos(ctx),
			"notifications": staff_notifs,
			"recent_activity": [],
			"subscription": {},
			"usage_stats": {"module_adoption": []},
		}

	all_tenant_users = list_tenant_user_names(enabled_only=False)
	active_tenant_users = list_tenant_user_names(enabled_only=True)
	total_users = len(all_tenant_users)
	active_users = len(active_tenant_users)
	inactive_users = max(0, total_users - active_users)

	entitlement = get_entitlement_snapshot()
	storage_used_gb = get_storage_usage_gb()
	user_limit = entitlement["user_limit"]
	storage_limit_gb = entitlement["storage_limit_gb"]

	is_super = isinstance(ctx, dict) and ctx.get("role_mode") == "super"

	netryx_pending = 0
	if frappe.db.table_exists("Netryx Approval Request"):
		if is_super:
			netryx_pending = frappe.db.count("Netryx Approval Request", {"status": "Pending"})
		elif all_tenant_users:
			netryx_pending = frappe.db.count(
				"Netryx Approval Request",
				{"status": "Pending", "requested_by": ["in", all_tenant_users]},
			)

	legacy_pending = 0
	if frappe.db.table_exists("Workflow Action"):
		if is_super:
			legacy_pending = frappe.db.count("Workflow Action", {"status": "Open"})
		elif all_tenant_users:
			legacy_pending = frappe.db.count(
				"Workflow Action",
				{"status": "Open", "user": ["in", all_tenant_users]},
			)
	pending_approvals = netryx_pending + legacy_pending

	netryx_active_wf = (
		frappe.db.count("Netryx Workflow Definition", {"status": "Active"})
		if frappe.db.table_exists("Netryx Workflow Definition")
		else 0
	)
	legacy_active_wf = (
		frappe.db.count("Workflow", {"is_active": 1})
		if frappe.db.table_exists("Workflow")
		else 0
	)
	active_workflows = netryx_active_wf + legacy_active_wf

	overdue_approvals = 0
	if frappe.db.table_exists("Netryx Approval Task"):
		if is_super:
			overdue_approvals = frappe.db.count(
				"Netryx Approval Task",
				{"status": "Open", "due_on": ["<", now_datetime()]},
			)
		elif all_tenant_users:
			overdue_approvals = frappe.db.count(
				"Netryx Approval Task",
				{"status": "Open", "due_on": ["<", now_datetime()], "assigned_to": ["in", all_tenant_users]},
			)
	employee_module_installed = bool(frappe.db.exists("DocType", "Employee"))
	total_employees = (
		frappe.db.count("Employee", {"status": "Active"})
		if employee_module_installed
		else 0
	)
	pending_todos = (
		frappe.db.count("ToDo", {"status": "Open", "allocated_to": ["in", all_tenant_users]})
		if all_tenant_users and frappe.db.table_exists("ToDo")
		else 0
	)
	unread_notifications = (
		frappe.db.count("Notification Log", {"for_user": ctx["user"], "read": 0})
		if frappe.db.table_exists("Notification Log")
		else 0
	)

	module_stats: list[dict] = []
	if frappe.db.table_exists(MODULE_ACCESS_DOCTYPE) and all_tenant_users:
		enabled_modules = frappe.get_all(
			MODULE_ACCESS_DOCTYPE,
			filters={"user": ["in", all_tenant_users], "enabled": 1},
			pluck="module",
		)
		counts = Counter(m for m in enabled_modules if m)
		module_stats = [
			{"module": mod, "users": count}
			for mod, count in counts.most_common()
		]

	user_usage_pct = min(100, round((active_users / user_limit) * 100)) if user_limit > 0 else 0
	storage_usage_pct = (
		min(100, round((storage_used_gb / storage_limit_gb) * 100)) if storage_limit_gb > 0 else 0
	)

	return {
		"branding": get_branding_snapshot(),
		"kpis": {
			"total_users": total_users,
			"active_users": active_users,
			"inactive_users": inactive_users,
			"active_workflows": active_workflows,
			"pending_approvals": pending_approvals,
			"overdue_approvals": overdue_approvals,
			"pending_todos": pending_todos,
			"total_employees": total_employees,
			"employee_module_installed": employee_module_installed,
			"unread_notifications": unread_notifications,
		},
		"subscription": {
			"plan": entitlement["plan"],
			"status": entitlement["status"],
			"expiry_date": entitlement["expiry_date"],
			"user_used": active_users,
			"user_limit": user_limit,
			"user_usage_pct": user_usage_pct,
			"storage_used_gb": storage_used_gb,
			"storage_limit_gb": storage_limit_gb,
			"storage_usage_pct": storage_usage_pct,
			"included_modules": entitlement["modules"],
		},
		"usage_stats": {
			"module_adoption": module_stats,
			"active_ratio_pct": round((active_users / total_users) * 100) if total_users else 0,
		},
		"recent_activity": _safe_recent_activity(all_tenant_users),
		"events": _safe_dashboard_events(ctx),
		"tasks": _safe_dashboard_todos(ctx),
		"notifications": _safe_notifications(
			ctx["user"],
			active_users,
			user_limit,
			storage_used_gb,
			storage_limit_gb,
			entitlement,
			pending_approvals,
		),
	}
