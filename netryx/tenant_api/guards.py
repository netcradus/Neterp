"""Server-side authentication, role resolution, and tenant isolation guards for Netryx."""

from collections.abc import Iterable

import frappe
from frappe import _

from netryx.tenant_api.entitlement_policy import is_write_allowed, resolve_entitled_modules

ROLE_SUPER_ADMIN = "Netryx Super Admin"
ROLE_TENANT_ADMIN = "Netryx Tenant Admin"
ROLE_TENANT_STAFF = "Netryx Tenant Staff"
LEGACY_ROLE_TENANT_ADMIN = "Tenant Admin"
LEGACY_ROLE_TENANT_STAFF = "Tenant Staff"

SUPER_ADMIN_ROLES = frozenset({ROLE_SUPER_ADMIN, "System Manager"})
TENANT_ADMIN_ROLES = frozenset({ROLE_TENANT_ADMIN, LEGACY_ROLE_TENANT_ADMIN})
TENANT_STAFF_ROLES = frozenset({ROLE_TENANT_STAFF, LEGACY_ROLE_TENANT_STAFF, "Staff"})
ASSIGNABLE_TENANT_ROLES = (
	ROLE_TENANT_ADMIN,
	ROLE_TENANT_STAFF,
	LEGACY_ROLE_TENANT_ADMIN,
	LEGACY_ROLE_TENANT_STAFF,
)
PROTECTED_PLATFORM_ROLES = frozenset(
	{"Administrator", "System Manager", ROLE_SUPER_ADMIN, "Script Manager", "Workspace Manager"}
)
PROTECTED_USERS = frozenset({"Administrator", "Guest"})

PROFILE_DOCTYPE = "Netryx Tenant Profile"
ENTITLEMENT_DOCTYPE = "Netryx Tenant Entitlement"
MODULE_ACCESS_DOCTYPE = "Netryx User Module Access"

ALL_MODULES = (
	"Dashboard",
	"Chat",
	"Email",
	"Calendar",
	"To Do",
	"Kanban Board",
	"Task",
	"Event",
	"Files",
	"Workflow & Approvals",
	"Reports",
)

# Explicit minimal baseline allowed only when Netryx Tenant Entitlement exists
# with status="Not Configured" and no module rows yet. Never grants all modules.
DEFAULT_UNCONFIGURED_MODULES = (
	"Dashboard",
	"To Do",
	"Calendar",
	"Files",
	"Workflow & Approvals",
	"Reports",
)

ROLE_LABELS = {
	"super": "Super admin",
	"admin": "Admin",
	"staff": "Staff",
}


def get_custom_tenant_roles() -> list[str]:
	"""Return enabled tenant-scoped custom roles created via Tenant Roles management."""
	if not frappe.db.table_exists("Role"):
		return []
	roles = frappe.get_all(
		"Role",
		filters={"is_custom": 1, "home_page": "/tenant", "disabled": 0},
		pluck="name",
		order_by="name asc",
	)
	return [
		r
		for r in roles
		if r not in PROTECTED_PLATFORM_ROLES and r not in ("All", "Guest", "Administrator")
	]


def get_assignable_tenant_roles() -> list[str]:
	"""Return all roles assignable by Tenant Admin (built-in + tenant custom roles)."""
	ordered: list[str] = [ROLE_TENANT_ADMIN, ROLE_TENANT_STAFF]
	for role_name in get_custom_tenant_roles():
		if role_name not in ordered:
			ordered.append(role_name)
	return ordered


def _get_active_user_doc(user: str) -> dict:
	"""Load active System User metadata or raise PermissionError."""
	if not user or user == "Guest":
		frappe.throw(_("Login required."), frappe.PermissionError)

	account = frappe.db.get_value(
		"User",
		user,
		["name", "enabled", "user_type", "full_name", "first_name", "last_name", "email", "user_image"],
		as_dict=True,
	)

	if not account or not account.enabled:
		frappe.throw(_("Your account is disabled or unavailable."), frappe.PermissionError)

	if user != "Administrator" and account.user_type != "System User":
		frappe.throw(_("Only internal system users can access Netryx."), frappe.PermissionError)

	return account


def resolve_role_mode(user: str | None = None) -> str:
	"""Resolve the authoritative Netryx role mode ('super', 'admin', or 'staff') server-side."""
	target_user = user or frappe.session.user
	_get_active_user_doc(target_user)

	roles = set(frappe.get_roles(target_user))

	if target_user == "Administrator" or ROLE_SUPER_ADMIN in roles:
		return "super"

	# Tenant Admin role takes precedence over generic System Manager so a tenant admin
	# cannot accidentally gain Super Admin views if misconfigured.
	if roles.intersection(TENANT_ADMIN_ROLES):
		return "admin"

	if "System Manager" in roles:
		return "super"

	if roles.intersection(TENANT_STAFF_ROLES) or roles.intersection(get_custom_tenant_roles()):
		return "staff"

	frappe.throw(_("You do not have permission to access Netryx."), frappe.PermissionError)


def require_authenticated_tenant_user() -> dict:
	"""Validate the logged-in user and return authoritative user + role context."""
	user = frappe.session.user
	account = _get_active_user_doc(user)
	role_mode = resolve_role_mode(user)
	roles = sorted(r for r in frappe.get_roles(user) if r not in ("All", "Guest"))

	return {
		"user": user,
		"account": account,
		"role_mode": role_mode,
		"role_label": ROLE_LABELS[role_mode],
		"roles": roles,
	}


def require_tenant_admin() -> dict:
	"""Allow only Tenant Admin (or Super Admin on the same site) to invoke admin APIs."""
	ctx = require_authenticated_tenant_user()
	if ctx["role_mode"] not in ("admin", "super"):
		frappe.throw(_("Tenant Admin access is required."), frappe.PermissionError)
	return ctx


def require_tenant_member() -> dict:
	"""Allow Tenant Admin and Tenant Staff (incl. custom tenant roles); used by approver-facing APIs."""
	ctx = require_authenticated_tenant_user()
	if ctx["role_mode"] not in ("admin", "staff", "super"):
		frappe.throw(_("Tenant access is required."), frappe.PermissionError)
	return ctx


def require_super_admin() -> dict:
	"""Allow only Super Admin to invoke platform-level APIs."""
	ctx = require_authenticated_tenant_user()
	if ctx["role_mode"] != "super":
		frappe.throw(_("Super Admin access is required."), frappe.PermissionError)
	return ctx


def is_protected_platform_user(user: str) -> bool:
	"""Return True if the user is a built-in or platform-level account."""
	if not user or user in PROTECTED_USERS:
		return True
	return bool(PROTECTED_PLATFORM_ROLES.intersection(frappe.get_roles(user)))


def is_tenant_scoped_user(user: str) -> bool:
	"""Return True if the user holds at least one tenant role and no platform roles."""
	if is_protected_platform_user(user):
		return False
	roles = set(frappe.get_roles(user))
	tenant_roles = TENANT_ADMIN_ROLES | TENANT_STAFF_ROLES | set(get_custom_tenant_roles())
	return bool(roles.intersection(tenant_roles))


def assert_manageable_tenant_user(user: str) -> None:
	"""Block Tenant Admin from reading, editing, or disabling platform or non-tenant accounts."""
	if not user or not frappe.db.exists("User", user):
		frappe.throw(_("User not found."), frappe.DoesNotExistError)
	if is_protected_platform_user(user) or not is_tenant_scoped_user(user):
		frappe.throw(
			_("This account belongs to the platform and cannot be modified by Tenant Admin."),
			frappe.PermissionError,
		)


def validate_assignable_roles(roles: Iterable[str]) -> list[str]:
	"""Ensure Tenant Admin can only assign tenant-level roles and never escalate privileges."""
	allowed_roles = set(ASSIGNABLE_TENANT_ROLES) | set(get_custom_tenant_roles())
	cleaned = []
	for role in roles or []:
		role_name = (role or "").strip()
		if not role_name:
			continue
		if role_name in PROTECTED_PLATFORM_ROLES or role_name not in allowed_roles:
			frappe.throw(
				_("You are not allowed to assign role: {0}").format(role_name),
				frappe.PermissionError,
			)
		if role_name not in cleaned:
			cleaned.append(role_name)
	return cleaned


def list_tenant_user_names(enabled_only: bool = False) -> list[str]:
	"""Return all User docnames belonging to this tenant site (excluding platform users)."""
	target_roles = list(TENANT_ADMIN_ROLES | TENANT_STAFF_ROLES | set(get_custom_tenant_roles()))
	candidate_names = set(
		frappe.get_all(
			"Has Role",
			filters={"parenttype": "User", "role": ["in", target_roles]},
			pluck="parent",
		)
	)
	candidate_names -= PROTECTED_USERS
	if not candidate_names:
		return []

	user_filters: dict = {"name": ["in", list(candidate_names)], "user_type": "System User"}
	if enabled_only:
		user_filters["enabled"] = 1

	candidates = frappe.get_all("User", filters=user_filters, pluck="name")
	if not candidates:
		return []

	protected = set(
		frappe.get_all(
			"Has Role",
			filters={
				"parenttype": "User",
				"parent": ["in", candidates],
				"role": ["in", list(PROTECTED_PLATFORM_ROLES)],
			},
			pluck="parent",
		)
	)
	return sorted(name for name in candidates if name not in protected)


def get_entitlement_snapshot(*, for_update: bool = False) -> dict:
	"""Read the tenant's central entitlement mirror with an explicit fail-closed policy.

	Policy:
	- DocType missing -> fail-closed (no modules).
	- Status Suspended / Expired / unknown -> fail-closed (no modules).
	- Explicit module rows present -> strictly those modules.
	- Status Active with empty module table -> all catalog modules (per DocType schema).
	- Status Not Configured with empty module table -> explicit baseline modules only.
	"""
	if not frappe.db.exists("DocType", ENTITLEMENT_DOCTYPE):
		return {
			"tenant_id": frappe.local.site,
			"plan": "Not Configured",
			"status": "Not Configured",
			"entitlement_mode": "missing",
			"start_date": None,
			"expiry_date": None,
			"user_limit": 0,
			"storage_limit_gb": 0.0,
			"modules": [],
			"last_synced_at": None,
		}

	if for_update:
		doc = frappe.db.get_singles_dict(ENTITLEMENT_DOCTYPE, for_update=True) or {}
		explicit_modules = (
			frappe.db.sql(
				"""
				SELECT module FROM `tabNetryx Entitled Module`
				WHERE parent = %s AND parenttype = %s AND parentfield = 'modules'
				ORDER BY idx
				FOR UPDATE
				""",
				(ENTITLEMENT_DOCTYPE, ENTITLEMENT_DOCTYPE),
				pluck=True,
			)
			if frappe.db.table_exists("Netryx Entitled Module")
			else []
		)
	else:
		doc = frappe.get_single(ENTITLEMENT_DOCTYPE)
		explicit_modules = [row.module for row in (doc.get("modules") or []) if row.module]

	raw_status = doc.get("status")
	status = raw_status if isinstance(raw_status, str) and raw_status else "Unknown"

	effective_modules, entitlement_mode = resolve_entitled_modules(
		status,
		explicit_modules,
		ALL_MODULES,
		DEFAULT_UNCONFIGURED_MODULES,
	)

	return {
		"tenant_id": doc.get("tenant_id") or frappe.local.site,
		"plan": doc.get("plan") or "Not Assigned",
		"status": status,
		"entitlement_mode": entitlement_mode,
		"start_date": str(doc.get("start_date")) if doc.get("start_date") else None,
		"expiry_date": str(doc.get("expiry_date")) if doc.get("expiry_date") else None,
		"user_limit": int(doc.get("user_limit") or 0),
		"storage_limit_gb": float(doc.get("storage_limit_gb") or 0.0),
		"modules": effective_modules,
		"last_synced_at": str(doc.get("last_synced_at")) if doc.get("last_synced_at") else None,
	}


def require_active_entitlement(
	ctx: dict | None = None,
	*,
	action: str = "modify tenant data",
	for_update: bool = False,
	entitlement: dict | None = None,
) -> dict:
	"""Block tenant write operations when entitlement status is Suspended, Expired, or invalid.

	Preserves documented behavior:
	- Super Admin is never blocked.
	- Missing entitlement DocType (unmigrated/fresh site) and ``Not Configured`` remain allowed.
	- ``Active`` remains allowed.
	- ``Suspended``, ``Expired``, and unknown/invalid statuses raise ``frappe.PermissionError``.
	"""
	resolved_ctx = ctx if ctx is not None else require_tenant_admin()
	if isinstance(resolved_ctx, dict) and resolved_ctx.get("role_mode") == "super":
		return resolved_ctx

	snapshot = entitlement if entitlement is not None else get_entitlement_snapshot(for_update=for_update)
	if snapshot.get("entitlement_mode") == "missing":
		return resolved_ctx

	status = snapshot.get("status")
	if not is_write_allowed(status):
		frappe.throw(
			_("This tenant workspace is {0}. You cannot {1} until the subscription is restored.").format(
				status or "Unavailable", action
			),
			frappe.PermissionError,
		)
	return resolved_ctx


def get_storage_usage_gb() -> float:
	"""Calculate total uploaded File storage in GB for the current tenant site."""
	if not frappe.db.table_exists("File"):
		return 0.0
	res = frappe.db.sql("SELECT COALESCE(SUM(file_size), 0) FROM `tabFile`")
	total_bytes = float(res[0][0] or 0) if res else 0.0
	return round(total_bytes / (1024 * 1024 * 1024), 4)
