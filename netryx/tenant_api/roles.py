"""Tenant Roles & Permissions Management APIs with strict platform-role isolation."""

import re

import frappe
from frappe import _
from frappe.core.doctype.doctype.doctype import validate_permissions_for_doctype
from frappe.permissions import get_all_perms, setup_custom_perms, update_permission_property

from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.guards import (
	PROTECTED_PLATFORM_ROLES,
	ROLE_TENANT_ADMIN,
	ROLE_TENANT_STAFF,
	get_custom_tenant_roles,
	list_tenant_user_names,
	require_active_entitlement,
	require_tenant_admin,
)

# Built-in tenant roles visible to Tenant Admin alongside custom tenant roles.
SYSTEM_TENANT_ROLES = (ROLE_TENANT_ADMIN, ROLE_TENANT_STAFF)

# Only non-platform operational DocTypes may be configured by Tenant Admin.
TENANT_PERMISSION_DOCTYPES = (
	"ToDo",
	"Event",
	"Note",
	"Task",
	"Project",
	"Communication",
	"File",
	"Kanban Board",
	"Workflow Action",
	"ChatRoom",
	"ChatMessage",
	"Notification Log",
	"Employee",
	"Department",
	"Leave Application",
	"Expense Claim",
	"Customer",
	"Supplier",
	"Sales Order",
	"Purchase Order",
	"Quotation",
	"Sales Invoice",
	"Purchase Invoice",
	"Item",
	"Netryx Customer",
	"Netryx Supplier",
	"Netryx Item",
	"Netryx Warehouse",
	"Netryx Stock Ledger Entry",
	"Netryx Stock Transfer",
	"Netryx Stock Adjustment",
)

EDITABLE_PTYPES = ("read", "write", "create", "delete", "export", "print", "report", "if_owner")
IMMUTABLE_DOCTYPES = frozenset({"Netryx Stock Ledger Entry"})
IMMUTABLE_ALLOWED_PTYPES = frozenset({"read", "export", "print", "report"})
_INT_STR_RE = re.compile(r"^[+-]?\d+$")


def _parse_permission_flag(value: object) -> int:
	if isinstance(value, bool) or value is None:
		frappe.throw(_("Invalid permission value. Expected an integer."), frappe.ValidationError)
	if isinstance(value, int):
		return 1 if value else 0
	if isinstance(value, str):
		cleaned = value.strip()
		if not _INT_STR_RE.match(cleaned):
			frappe.throw(_("Invalid permission value. Expected an integer."), frappe.ValidationError)
		return 1 if int(cleaned) else 0
	frappe.throw(_("Invalid permission value. Expected an integer."), frappe.ValidationError)


def _allowed_permission_doctypes() -> list[str]:
	return [dt for dt in TENANT_PERMISSION_DOCTYPES if frappe.db.exists("DocType", dt)]


def _editable_tenant_roles() -> list[str]:
	roles = list(SYSTEM_TENANT_ROLES)
	for custom_role in get_custom_tenant_roles():
		if custom_role not in roles:
			roles.append(custom_role)
	return roles


def _assert_tenant_manageable_role(role: str, allow_system_roles: bool = True) -> str:
	clean_role = (role or "").strip()
	if not clean_role or not frappe.db.exists("Role", clean_role):
		frappe.throw(_("Role not found."), frappe.DoesNotExistError)

	if clean_role in PROTECTED_PLATFORM_ROLES or clean_role in ("All", "Guest"):
		frappe.throw(_("Platform roles cannot be accessed or modified."), frappe.PermissionError)

	role_doc = frappe.db.get_value(
		"Role",
		clean_role,
		["name", "is_custom", "home_page", "disabled"],
		as_dict=True,
	)
	is_builtin_tenant = clean_role in SYSTEM_TENANT_ROLES
	is_tenant_custom = bool(role_doc and role_doc.is_custom and role_doc.home_page == "/tenant")

	if not (is_builtin_tenant or is_tenant_custom):
		frappe.throw(_("This role belongs to the platform and cannot be managed here."), frappe.PermissionError)

	if not allow_system_roles and is_builtin_tenant:
		frappe.throw(_("Built-in Netryx Tenant roles cannot be disabled or altered directly."), frappe.PermissionError)

	return clean_role


@frappe.whitelist(methods=["GET"])
def list_roles() -> dict:
	"""List built-in and custom tenant roles along with assigned tenant user counts."""
	require_tenant_admin()

	tenant_users = list_tenant_user_names(enabled_only=False)
	role_user_counts: dict[str, int] = {}
	if tenant_users:
		has_roles = frappe.get_all(
			"Has Role",
			filters={"parenttype": "User", "parent": ["in", tenant_users]},
			fields=["parent", "role"],
		)
		for row in has_roles:
			role_user_counts[row.role] = role_user_counts.get(row.role, 0) + 1

	# Show built-in tenant roles plus all tenant custom roles (including disabled custom ones).
	custom_rows = frappe.get_all(
		"Role",
		filters={"is_custom": 1, "home_page": "/tenant"},
		fields=["name", "role_name", "desk_access", "two_factor_auth", "disabled", "is_custom", "home_page", "modified"],
		order_by="name asc",
	)
	custom_map = {r.name: r for r in custom_rows if r.name not in PROTECTED_PLATFORM_ROLES}

	builtin_rows = frappe.get_all(
		"Role",
		filters={"name": ["in", list(SYSTEM_TENANT_ROLES)]},
		fields=["name", "role_name", "desk_access", "two_factor_auth", "disabled", "is_custom", "home_page", "modified"],
	)
	builtin_map = {r.name: r for r in builtin_rows}

	ordered_names = list(SYSTEM_TENANT_ROLES) + [
		name for name in sorted(custom_map.keys()) if name not in SYSTEM_TENANT_ROLES
	]

	roles = []
	for role_name in ordered_names:
		row = builtin_map.get(role_name) or custom_map.get(role_name)
		if not row:
			continue
		is_system = role_name in SYSTEM_TENANT_ROLES
		roles.append({
			"name": row.name,
			"role_name": row.role_name or row.name,
			"is_system": is_system,
			"is_editable_permissions": role_name != ROLE_TENANT_ADMIN,
			"disabled": int(row.disabled or 0),
			"desk_access": int(row.desk_access or 0),
			"two_factor_auth": int(row.two_factor_auth or 0),
			"user_count": role_user_counts.get(row.name, 0),
			"modified": str(row.modified),
		})

	return {
		"roles": roles,
		"allowed_doctypes": _allowed_permission_doctypes(),
	}


@frappe.whitelist(methods=["POST"])
def create_role(
	role_name: str,
	desk_access: int = 1,
	two_factor_auth: int = 0,
) -> dict:
	"""Create a tenant-scoped custom Role locked to home_page='/tenant'."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="create custom roles")

	clean_name = " ".join((role_name or "").strip().split())
	if len(clean_name) < 2 or len(clean_name) > 60:
		frappe.throw(_("Role name must be between 2 and 60 characters."))

	lowered = clean_name.lower()
	forbidden_terms = ("administrator", "system manager", "super admin", "script manager", "workspace manager")
	if any(term in lowered for term in forbidden_terms) or clean_name in PROTECTED_PLATFORM_ROLES:
		frappe.throw(_("This role name is reserved for platform administration."), frappe.PermissionError)

	if frappe.db.exists("Role", clean_name):
		frappe.throw(_("A role named '{0}' already exists.").format(clean_name))

	doc = frappe.get_doc({
		"doctype": "Role",
		"role_name": clean_name,
		"is_custom": 1,
		"home_page": "/tenant",
		"desk_access": 1 if int(desk_access) else 0,
		"two_factor_auth": 1 if int(two_factor_auth) else 0,
		"disabled": 0,
	})
	doc.insert(ignore_permissions=True)
	record_admin_audit("Roles", "Role Created", f"Created custom tenant role '{doc.name}'", target=doc.name)
	frappe.db.commit()

	return {
		"name": doc.name,
		"role_name": doc.role_name,
		"is_system": False,
		"is_editable_permissions": True,
		"disabled": 0,
		"desk_access": int(doc.desk_access or 0),
		"two_factor_auth": int(doc.two_factor_auth or 0),
		"user_count": 0,
	}


@frappe.whitelist(methods=["POST"])
def update_role(
	role: str,
	new_role_name: str | None = None,
	desk_access: int = 1,
	two_factor_auth: int = 0,
) -> dict:
	"""Edit a tenant-created custom role's name or access flags (system tenant roles stay locked)."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="update custom roles")
	clean_role = _assert_tenant_manageable_role(role, allow_system_roles=False)

	target_name = clean_role
	if new_role_name is not None:
		proposed = " ".join(new_role_name.strip().split())
		if len(proposed) < 2 or len(proposed) > 60:
			frappe.throw(_("Role name must be between 2 and 60 characters."))
		lowered = proposed.lower()
		forbidden_terms = ("administrator", "system manager", "super admin", "script manager", "workspace manager")
		if any(term in lowered for term in forbidden_terms) or proposed in PROTECTED_PLATFORM_ROLES:
			frappe.throw(_("This role name is reserved for platform administration."), frappe.PermissionError)
		if proposed != clean_role:
			if frappe.db.exists("Role", proposed):
				frappe.throw(_("A role named '{0}' already exists.").format(proposed))
			from frappe.model.rename_doc import rename_doc

			rename_doc("Role", clean_role, proposed, force=True, ignore_permissions=True)
			target_name = proposed

	doc = frappe.get_doc("Role", target_name)
	doc.home_page = "/tenant"
	doc.desk_access = 1 if int(desk_access) else 0
	doc.two_factor_auth = 1 if int(two_factor_auth) else 0
	doc.save(ignore_permissions=True)
	record_admin_audit(
		"Roles",
		"Role Updated",
		f"Updated tenant role '{doc.name}'" + (f" (renamed from '{clean_role}')" if target_name != clean_role else ""),
		target=doc.name,
	)
	frappe.db.commit()

	return {
		"name": doc.name,
		"role_name": doc.role_name or doc.name,
		"is_system": False,
		"is_editable_permissions": True,
		"disabled": int(doc.disabled or 0),
		"desk_access": int(doc.desk_access or 0),
		"two_factor_auth": int(doc.two_factor_auth or 0),
	}


@frappe.whitelist(methods=["POST"])
def toggle_role_status(role: str, disabled: int) -> dict:
	"""Enable or disable a tenant-created custom role."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="change role status")
	clean_role = _assert_tenant_manageable_role(role, allow_system_roles=False)

	doc = frappe.get_doc("Role", clean_role)
	doc.disabled = 1 if int(disabled) else 0
	doc.save(ignore_permissions=True)
	record_admin_audit(
		"Roles",
		"Role Disabled" if doc.disabled else "Role Enabled",
		f"{'Disabled' if doc.disabled else 'Enabled'} custom role '{doc.name}'",
		target=doc.name,
	)
	frappe.db.commit()
	return {"name": doc.name, "disabled": int(doc.disabled or 0)}


@frappe.whitelist(methods=["GET"])
def get_role_permissions(role: str) -> dict:
	"""Return effective DocType permissions for a tenant role on safe operational DocTypes."""
	require_tenant_admin()
	clean_role = _assert_tenant_manageable_role(role, allow_system_roles=True)

	allowed_doctypes = _allowed_permission_doctypes()
	all_perms = get_all_perms(clean_role) or []
	perm_by_dt: dict[str, dict] = {}
	for row in all_perms:
		if row.get("parent") in allowed_doctypes and int(row.get("permlevel") or 0) == 0:
			perm_by_dt[row["parent"]] = row

	matrix = []
	for dt in allowed_doctypes:
		rule = perm_by_dt.get(dt) or {}
		matrix.append({
			"doctype": dt,
			"has_rule": bool(rule),
			"immutable": dt in IMMUTABLE_DOCTYPES,
			"editable_ptypes": (
				[p for p in EDITABLE_PTYPES if p in IMMUTABLE_ALLOWED_PTYPES]
				if dt in IMMUTABLE_DOCTYPES
				else list(EDITABLE_PTYPES)
			),
			"read": int(rule.get("read") or 0),
			"write": int(rule.get("write") or 0),
			"create": int(rule.get("create") or 0),
			"delete": int(rule.get("delete") or 0),
			"export": int(rule.get("export") or 0),
			"print": int(rule.get("print") or 0),
			"report": int(rule.get("report") or 0),
			"if_owner": int(rule.get("if_owner") or 0),
		})

	return {
		"role": clean_role,
		"editable": clean_role != ROLE_TENANT_ADMIN,
		"permissions": matrix,
	}


@frappe.whitelist(methods=["POST"])
def update_role_permission(role: str, doctype: str, ptype: str, value: int) -> dict:
	"""Safely grant or revoke a single DocType permission on a non-admin tenant role."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="update role permissions")
	clean_role = _assert_tenant_manageable_role(role, allow_system_roles=True)
	if clean_role == ROLE_TENANT_ADMIN:
		frappe.throw(
			_("Netryx Tenant Admin baseline permissions cannot be altered from here."),
			frappe.PermissionError,
		)

	clean_doctype = (doctype or "").strip()
	if clean_doctype not in _allowed_permission_doctypes():
		frappe.throw(
			_("DocType '{0}' is protected or unavailable for tenant permission editing.").format(clean_doctype),
			frappe.PermissionError,
		)

	clean_ptype = (ptype or "").strip()
	if clean_ptype not in EDITABLE_PTYPES:
		frappe.throw(_("Invalid permission flag: {0}").format(clean_ptype))

	flag = _parse_permission_flag(value)
	if clean_doctype in IMMUTABLE_DOCTYPES and clean_ptype not in IMMUTABLE_ALLOWED_PTYPES and flag == 1:
		frappe.throw(
			_("DocType '{0}' is immutable; '{1}' permission cannot be granted.").format(clean_doctype, clean_ptype),
			frappe.PermissionError,
		)

	setup_custom_perms(clean_doctype)
	existing = frappe.db.get_value(
		"Custom DocPerm",
		{"parent": clean_doctype, "role": clean_role, "permlevel": 0},
		"name",
	)
	if not existing:
		custom_docperm = frappe.get_doc({
			"doctype": "Custom DocPerm",
			"__islocal": 1,
			"parent": clean_doctype,
			"parenttype": "DocType",
			"parentfield": "permissions",
			"role": clean_role,
			"permlevel": 0,
			clean_ptype: flag,
		})
		custom_docperm.save(ignore_permissions=True)
		validate_permissions_for_doctype(clean_doctype)
	else:
		update_permission_property(
			clean_doctype,
			clean_role,
			0,
			clean_ptype,
			value=flag,
			validate=True,
		)
	frappe.clear_cache(doctype=clean_doctype)
	record_admin_audit(
		"Roles",
		"Permission Updated",
		f"Set {clean_ptype}={flag} on {clean_doctype} for role '{clean_role}'",
		target=clean_role,
	)
	frappe.db.commit()

	return {
		"role": clean_role,
		"doctype": clean_doctype,
		"ptype": clean_ptype,
		"value": flag,
	}
