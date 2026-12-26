"""Tenant Applications & Central Entitlements APIs."""

import json

import frappe
from frappe import _
from frappe.defaults import get_defaults_for, set_default

from netryx.tenant_admin.constants import MODULES as MODULE_METADATA
from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.guards import (
	ALL_MODULES,
	MODULE_ACCESS_DOCTYPE,
	get_entitlement_snapshot,
	list_tenant_user_names,
	require_active_entitlement,
	require_tenant_admin,
)

APP_PREFS_DEFAULT_KEY = "netryx_tenant_app_prefs"

APP_DESCRIPTIONS = {
	"Dashboard": ("Core", "Operational KPIs, user telemetry, and tenant workspace overview."),
	"Chat": ("Collaboration", "Real-time team messaging channels and direct workspace chat."),
	"Email": ("Communication", "Integrated communication inbox and outgoing mail tracking."),
	"Calendar": ("Productivity", "Shared team schedules, meetings, and milestone events."),
	"To Do": ("Productivity", "Personal and assigned action items across tenant operations."),
	"Kanban Board": ("Operations", "Visual stage boards for tasks and operational pipelines."),
	"Task": ("Operations", "Project deliverables, assignees, and execution tracking."),
	"Event": ("Productivity", "Calendar appointments, reminders, and participant scheduling."),
	"Files": ("Storage", "Tenant document attachments, shared assets, and media files."),
	"Workflow & Approvals": ("Governance", "Multi-stage approval chains and policy sign-off queues."),
	"Reports": ("Analytics", "Tenant administrative, usage, and operational intelligence."),
}


def _load_app_prefs() -> dict[str, dict]:
	raw = get_defaults_for("__default").get(APP_PREFS_DEFAULT_KEY)
	if not raw:
		return {}
	try:
		parsed = json.loads(raw)
		return parsed if isinstance(parsed, dict) else {}
	except Exception:
		return {}


def _save_app_prefs(prefs: dict[str, dict]) -> None:
	set_default(APP_PREFS_DEFAULT_KEY, json.dumps(prefs, sort_keys=True), parent="__default")


def _build_apps_payload() -> dict:
	entitlement = get_entitlement_snapshot()
	entitled_set = set(entitlement["modules"])
	prefs = _load_app_prefs()

	tenant_users = list_tenant_user_names(enabled_only=True)
	assigned_by_module: dict[str, list[str]] = {mod: [] for mod in ALL_MODULES}
	if tenant_users and frappe.db.table_exists(MODULE_ACCESS_DOCTYPE):
		rows = frappe.get_all(
			MODULE_ACCESS_DOCTYPE,
			filters={"user": ["in", tenant_users], "enabled": 1},
			fields=["user", "module"],
		)
		for row in rows:
			if row.module in assigned_by_module and row.user not in assigned_by_module[row.module]:
				assigned_by_module[row.module].append(row.user)

	apps = []
	for mod in ALL_MODULES:
		meta = MODULE_METADATA.get(mod, {})
		doctype_req = meta.get("doctype")
		doctype_available = True if not doctype_req else bool(frappe.db.exists("DocType", doctype_req))
		is_entitled = mod in entitled_set
		pref = prefs.get(mod, {})
		# Centrally restricted apps can never show as workspace-enabled or pinned.
		workspace_enabled = bool(pref.get("workspace_enabled", True)) if is_entitled else False
		pinned = bool(pref.get("pinned", False)) if is_entitled else False
		category, description = APP_DESCRIPTIONS.get(mod, ("Workspace", ""))
		assigned_users = sorted(assigned_by_module.get(mod, [])) if is_entitled else []

		apps.append({
			"name": mod,
			"category": category,
			"description": description,
			"route": meta.get("route") or "/tenant#overview",
			"doctype": doctype_req,
			"doctype_available": doctype_available,
			"is_entitled": is_entitled,
			"workspace_enabled": workspace_enabled,
			"pinned": pinned,
			"assigned_users": assigned_users,
			"assigned_user_count": len(assigned_users),
		})

	return {
		"plan": entitlement["plan"],
		"status": entitlement["status"],
		"entitled_count": sum(1 for a in apps if a["is_entitled"]),
		"total_count": len(apps),
		"apps": apps,
		"active_users": len(tenant_users),
	}


@frappe.whitelist(methods=["GET"])
def get_applications() -> dict:
	"""List all workspace applications with central plan entitlements and tenant preferences."""
	require_tenant_admin()
	return _build_apps_payload()


@frappe.whitelist(methods=["POST"])
def update_app_preferences(module: str, workspace_enabled: int = 1, pinned: int = 0) -> dict:
	"""Save tenant workspace preferences for a centrally entitled application."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="update application preferences")

	clean_mod = (module or "").strip()
	if clean_mod not in ALL_MODULES:
		frappe.throw(_("Unknown application module: {0}").format(clean_mod))

	entitlement = get_entitlement_snapshot()
	if clean_mod not in entitlement["modules"]:
		frappe.throw(
			_("'{0}' is not included in your assigned '{1}' subscription plan and cannot be enabled.").format(
				clean_mod, entitlement["plan"]
			),
			frappe.PermissionError,
		)

	prefs = _load_app_prefs()
	enabled_flag = bool(int(workspace_enabled))
	prefs[clean_mod] = {
		"workspace_enabled": enabled_flag,
		"pinned": bool(int(pinned)) if enabled_flag else False,
	}
	_save_app_prefs(prefs)
	record_admin_audit(
		"Applications",
		"App Preferences Updated",
		f"Updated {clean_mod} (visible={enabled_flag}, pinned={bool(int(pinned)) if enabled_flag else False})",
		target=clean_mod,
	)
	frappe.db.commit()

	return _build_apps_payload()


@frappe.whitelist(methods=["POST"])
def assign_app_users(module: str, users: list[str] | str) -> dict:
	"""Assign which active tenant users may access an entitled application module."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="assign application users")

	clean_mod = (module or "").strip()
	if clean_mod not in ALL_MODULES:
		frappe.throw(_("Unknown application module: {0}").format(clean_mod))

	entitlement = get_entitlement_snapshot()
	if clean_mod not in entitlement["modules"]:
		frappe.throw(
			_("'{0}' is restricted by your central subscription plan.").format(clean_mod),
			frappe.PermissionError,
		)

	parsed_users = frappe.parse_json(users) if isinstance(users, str) else (users or [])
	valid_tenant_users = set(list_tenant_user_names(enabled_only=True))
	chosen_users = {u for u in parsed_users if isinstance(u, str) and u in valid_tenant_users}

	if frappe.db.table_exists(MODULE_ACCESS_DOCTYPE) and valid_tenant_users:
		frappe.db.delete(
			MODULE_ACCESS_DOCTYPE,
			{"module": clean_mod, "user": ["in", list(valid_tenant_users)]},
		)
		for user_name in sorted(chosen_users):
			frappe.get_doc({
				"doctype": MODULE_ACCESS_DOCTYPE,
				"user": user_name,
				"module": clean_mod,
				"enabled": 1,
			}).insert(ignore_permissions=True)
		record_admin_audit(
			"Applications",
			"App Access Updated",
			f"Assigned {len(chosen_users)} active user(s) to {clean_mod}",
			target=clean_mod,
		)
		frappe.db.commit()

	return _build_apps_payload()
