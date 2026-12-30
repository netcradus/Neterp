"""Server-side authentication, role resolution, and tenant isolation guards for Netryx."""

from collections.abc import Iterable
from contextlib import contextmanager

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
MUST_CHANGE_PASSWORD_KEY = "netryx_must_change_password"


class PasswordChangeRequiredError(frappe.PermissionError):
	"""Raised when a tenant user must replace a temporary password before proceeding."""

	http_status_code = 403

ALL_MODULES = (
	"Dashboard",
	"Chat",
	"Email",
	"Calendar",
	"To Do",
	"Files",
	"Workflow & Approvals",
	"Reports",
	"Masters",
	"Inventory",
	"Purchasing",
	"Sales",
	"Finance & Accounting",
)

# Explicit baseline modules permitted when Netryx Tenant Entitlement exists with
# status="Not Configured" and no module rows yet (never unlocks every module silently).
DEFAULT_UNCONFIGURED_MODULES = (
	"Dashboard",
	"To Do",
	"Calendar",
	"Files",
	"Workflow & Approvals",
	"Reports",
	"Masters",
	"Inventory",
	"Purchasing",
	"Sales",
	"Finance & Accounting",
)

SALES_ROLE_NAMES = frozenset({"sales department", "sales manager", "sales user"})

MODULE_TO_PAGE_ID: dict[str, str] = {
	"Dashboard": "overview",
	"Chat": "chat",
	"Email": "email",
	"To Do": "todo",
	"Calendar": "calendar",
	"Event": "calendar",
	"Files": "files",
	"Workflow & Approvals": "workflows",
	"Reports": "reports",
	"Masters": "masters",
	"Inventory": "inventory",
	"Purchasing": "orders",
	"Sales": "sales",
}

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


def is_password_change_required(user: str | None = None, *, for_update: bool = False) -> bool:
	"""Return True when ``user`` has a pending mandatory first-login password change."""
	if user is None:
		try:
			raw_user = getattr(getattr(frappe, "session", None), "user", None)
		except RuntimeError:
			return False
	else:
		raw_user = user
	target = (raw_user or "").strip()
	if not target or target in PROTECTED_USERS:
		return False
	db = getattr(frappe, "db", None)
	if db is None or not callable(getattr(db, "sql", None)):
		return False
	lock_clause = " FOR UPDATE" if for_update else ""
	rows = db.sql(
		f"SELECT defvalue FROM `tabDefaultValue` WHERE parent = %s AND defkey = %s LIMIT 1{lock_clause}",
		(target, MUST_CHANGE_PASSWORD_KEY),
	)
	if not rows or not isinstance(rows, (list, tuple)):
		return False
	first = rows[0]
	val = first.get("defvalue") if isinstance(first, dict) else (first[0] if isinstance(first, (list, tuple)) and first else None)
	return str(val or "").strip() == "1"


def get_password_change_required_map(users: list[str]) -> set[str]:
	"""Batch-fetch users currently flagged for mandatory first-login password change."""
	clean_users = [u for u in (users or []) if u and u not in PROTECTED_USERS]
	if not clean_users:
		return set()
	db = getattr(frappe, "db", None)
	if db is None or not callable(getattr(db, "sql", None)):
		return set()
	placeholders = ", ".join(["%s"] * len(clean_users))
	rows = db.sql(
		f"SELECT parent FROM `tabDefaultValue` WHERE defkey = %s AND defvalue = '1' AND parent IN ({placeholders})",
		tuple([MUST_CHANGE_PASSWORD_KEY, *clean_users]),
	)
	if not rows or not isinstance(rows, (list, tuple)):
		return set()
	result: set[str] = set()
	for row in rows:
		parent = row.get("parent") if isinstance(row, dict) else (row[0] if isinstance(row, (list, tuple)) and row else None)
		if isinstance(parent, str) and parent:
			result.add(parent)
	return result


def set_password_change_required(user: str, required: bool) -> None:
	"""Persist or clear the mandatory password-change flag in internal DefaultValue storage."""
	target = (user or "").strip()
	if not target or target in PROTECTED_USERS:
		return
	from frappe import defaults as frappe_defaults

	if required:
		frappe_defaults.set_default(MUST_CHANGE_PASSWORD_KEY, "1", parent=target, parenttype="User")
	else:
		frappe_defaults.clear_default(key=MUST_CHANGE_PASSWORD_KEY, parent=target)


def require_authenticated_tenant_user(*, allow_password_change_pending: bool = False) -> dict:
	"""Validate the logged-in user and return authoritative user + role context."""
	user = frappe.session.user
	account = _get_active_user_doc(user)
	role_mode = resolve_role_mode(user)
	roles = sorted(r for r in frappe.get_roles(user) if r not in ("All", "Guest"))
	must_change_password = role_mode != "super" and is_password_change_required(user)

	if must_change_password and not allow_password_change_pending:
		frappe.throw(
			_("You must set a new password before accessing the workspace."),
			PasswordChangeRequiredError,
		)

	return {
		"user": user,
		"account": account,
		"role_mode": role_mode,
		"role_label": ROLE_LABELS[role_mode],
		"roles": roles,
		"must_change_password": must_change_password,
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


def is_sales_role(roles: Iterable[str] | None) -> bool:
	"""Return True when the user holds a Sales Department / Sales role."""
	return any(str(r or "").strip().lower() in SALES_ROLE_NAMES for r in (roles or ()))


def get_user_assigned_modules(
	user: str | None = None,
	*,
	ctx: dict | None = None,
	entitlement: dict | None = None,
) -> list[str]:
	"""Return effective entitled modules assigned to ``user`` from Netryx User Module Access."""
	resolved_ctx = ctx if ctx is not None else require_authenticated_tenant_user()
	target_user = user or resolved_ctx["user"]
	ent = entitlement if entitlement is not None else get_entitlement_snapshot()
	entitled_set = set(ent.get("modules") or [])

	if target_user == resolved_ctx["user"] and resolved_ctx.get("role_mode") in ("admin", "super"):
		return sorted(entitled_set)

	assigned: set[str] = set()
	if frappe.db.table_exists(MODULE_ACCESS_DOCTYPE):
		rows = frappe.get_all(
			MODULE_ACCESS_DOCTYPE,
			filters={"user": target_user, "enabled": 1},
			pluck="module",
		)
		assigned.update(str(m).strip() for m in rows if m and str(m).strip() in entitled_set)

	roles = resolved_ctx.get("roles") if target_user == resolved_ctx["user"] else frappe.get_roles(target_user)
	if is_sales_role(roles) and "Sales" in entitled_set:
		assigned.add("Sales")

	return sorted(assigned)


def get_allowed_pages_for_user(assigned_modules: Iterable[str], role_mode: str) -> list[str] | None:
	"""Map effective assigned modules to authorized frontend route IDs."""
	if role_mode in ("admin", "super"):
		return None
	pages: list[str] = []
	for mod in assigned_modules:
		page_id = MODULE_TO_PAGE_ID.get(mod)
		if page_id and page_id not in pages:
			pages.append(page_id)
	if "notifications" not in pages:
		pages.append("notifications")
	if "account" not in pages:
		pages.append("account")
	return pages


def require_module_access(
	modules: str | Iterable[str],
	*,
	ctx: dict | None = None,
	allow_sales_role: bool = False,
) -> dict:
	"""Enforce that Staff callers hold at least one entitled module assignment (Admin/Super always pass)."""
	resolved_ctx = ctx if ctx is not None else require_authenticated_tenant_user()
	if resolved_ctx.get("role_mode") in ("admin", "super"):
		return resolved_ctx

	required = [modules] if isinstance(modules, str) else list(modules)
	required_set = {m for m in required if m}
	assigned = set(get_user_assigned_modules(resolved_ctx["user"], ctx=resolved_ctx))

	if required_set.intersection(assigned):
		return resolved_ctx
	if allow_sales_role and is_sales_role(resolved_ctx.get("roles")):
		ent = get_entitlement_snapshot()
		if "Sales" in set(ent.get("modules") or []):
			return resolved_ctx

	label = " / ".join(sorted(required_set)) or "requested"
	frappe.throw(
		_("You do not have access to the '{0}' module.").format(label),
		frappe.PermissionError,
	)


def get_effective_doctype_permissions(
	doctype: str,
	*,
	user: str | None = None,
	ctx: dict | None = None,
) -> dict[str, int]:
	"""Return effective permlevel-0 flags from live Frappe DocPerm / Custom DocPerm tables.

	Admin and Super Admin always keep full permissions. Staff permissions are read
	directly from MariaDB (Custom DocPerm overrides DocPerm when present for ``doctype``)
	so Tenant Admin updates in Roles & Permissions take effect immediately.
	"""
	resolved_ctx = ctx if ctx is not None else require_authenticated_tenant_user()
	if resolved_ctx.get("role_mode") in ("admin", "super"):
		return {
			"read": 1,
			"write": 1,
			"create": 1,
			"delete": 1,
			"export": 1,
			"print": 1,
			"report": 1,
			"if_owner": 0,
		}

	empty = {
		"read": 0,
		"write": 0,
		"create": 0,
		"delete": 0,
		"export": 0,
		"print": 0,
		"report": 0,
		"if_owner": 0,
	}
	target_user = user or resolved_ctx["user"]
	raw_roles = (
		resolved_ctx.get("roles")
		if target_user == resolved_ctx["user"]
		else frappe.get_roles(target_user)
	)
	roles = [r for r in (raw_roles or []) if r and r not in ("All", "Guest")]
	if not roles or not doctype:
		return empty

	has_custom = (
		frappe.db.table_exists("Custom DocPerm")
		and bool(frappe.db.exists("Custom DocPerm", {"parent": doctype, "permlevel": 0}))
	)
	table = "Custom DocPerm" if has_custom else "DocPerm"
	rows = frappe.get_all(
		table,
		filters={"parent": doctype, "permlevel": 0, "role": ["in", roles]},
		fields=["read", "write", "create", "delete", "export", "print", "report", "if_owner"],
	)
	if not rows:
		return empty

	perms = dict(empty)
	unrestricted_read = False
	if_owner_read = False
	for row in rows:
		for key in ("read", "write", "create", "delete", "export", "print", "report"):
			if int(row.get(key) or 0):
				perms[key] = 1
		if int(row.get("read") or 0):
			if int(row.get("if_owner") or 0):
				if_owner_read = True
			else:
				unrestricted_read = True
	perms["if_owner"] = 1 if (if_owner_read and not unrestricted_read) else 0
	return perms


def require_doctype_permission(
	doctype: str,
	ptype: str,
	*,
	ctx: dict | None = None,
	owner: str | None = None,
) -> dict[str, int]:
	"""Enforce a specific live DocPerm/Custom DocPerm flag (plus ``if_owner`` check)."""
	resolved_ctx = ctx if ctx is not None else require_authenticated_tenant_user()
	perms = get_effective_doctype_permissions(doctype, ctx=resolved_ctx)
	if not perms.get(ptype):
		frappe.throw(
			_("You do not have '{0}' permission for {1}.").format(ptype, doctype),
			frappe.PermissionError,
		)
	if (
		resolved_ctx.get("role_mode") == "staff"
		and perms.get("if_owner")
		and owner is not None
		and owner != resolved_ctx["user"]
	):
		frappe.throw(
			_("You can only access {0} records you created.").format(doctype),
			frappe.PermissionError,
		)
	return perms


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


def assert_manageable_tenant_user_from_snapshot(
	user: str,
	snapshot: tuple[dict[str, int], dict[str, set[str]], list[str]],
) -> None:
	"""Revalidate that ``user`` is a manageable tenant user using a locked role snapshot."""
	enabled_by_user, roles_by_user, custom_roles = snapshot
	if not user or user in PROTECTED_USERS or user not in enabled_by_user:
		frappe.throw(
			_("This account belongs to the platform or is not manageable by Tenant Admin."),
			frappe.PermissionError,
		)
	user_roles = roles_by_user.get(user, set())
	tenant_roles = TENANT_ADMIN_ROLES | TENANT_STAFF_ROLES | set(custom_roles)
	if user_roles.intersection(PROTECTED_PLATFORM_ROLES) or not user_roles.intersection(tenant_roles):
		frappe.throw(
			_("This account belongs to the platform and cannot be modified by Tenant Admin."),
			frappe.PermissionError,
		)


def assert_manageable_tenant_user(user: str) -> None:
	"""Block Tenant Admin from reading, editing, or disabling platform or non-tenant accounts."""
	if not user or not frappe.db.exists("User", user):
		frappe.throw(_("User not found."), frappe.DoesNotExistError)
	if is_protected_platform_user(user) or not is_tenant_scoped_user(user):
		frappe.throw(
			_("This account belongs to the platform and cannot be modified by Tenant Admin."),
			frappe.PermissionError,
		)


def validate_assignable_roles(
	roles: Iterable[str],
	*,
	custom_roles: Iterable[str] | None = None,
) -> list[str]:
	"""Ensure Tenant Admin can only assign tenant-level roles and never escalate privileges."""
	resolved_custom = custom_roles if custom_roles is not None else get_custom_tenant_roles()
	allowed_roles = set(ASSIGNABLE_TENANT_ROLES) | set(resolved_custom)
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


def read_locked_user_role_snapshot(
	*, include_admin: bool = False
) -> tuple[dict[str, int], dict[str, set[str]], list[str]]:
	"""Perform current locking reads in canonical order: tabRole -> tabUser -> tabHas Role.

	Bypasses both MariaDB REPEATABLE-READ stale MVCC snapshots and Frappe's Redis
	``roles`` hash cache. Must be called inside the caller's transaction (typically
	while holding ``acquire_user_management_lock()``).
	"""
	custom_roles: list[str] = []
	if frappe.db.table_exists("Role"):
		rows = frappe.db.sql(
			"""
			SELECT name FROM `tabRole`
			WHERE is_custom = 1 AND home_page = '/tenant' AND disabled = 0
			ORDER BY name
			FOR UPDATE
			""",
			pluck=True,
		)
		custom_roles = [
			r
			for r in rows
			if r not in PROTECTED_PLATFORM_ROLES and r not in ("All", "Guest", "Administrator")
		]

	if include_admin:
		user_rows = frappe.db.sql(
			"""
			SELECT name, enabled FROM `tabUser`
			WHERE user_type = 'System User' AND name != 'Guest'
			ORDER BY name
			FOR UPDATE
			""",
			as_dict=True,
		)
	else:
		user_rows = frappe.db.sql(
			"""
			SELECT name, enabled FROM `tabUser`
			WHERE user_type = 'System User' AND name NOT IN ('Administrator', 'Guest')
			ORDER BY name
			FOR UPDATE
			""",
			as_dict=True,
		)

	enabled_by_user = {row["name"]: int(row.get("enabled") or 0) for row in user_rows}
	roles_by_user: dict[str, set[str]] = {name: set() for name in enabled_by_user}

	if enabled_by_user:
		names = list(enabled_by_user.keys())
		placeholders = ", ".join(["%s"] * len(names))
		role_rows = frappe.db.sql(
			f"""
			SELECT parent, role FROM `tabHas Role`
			WHERE parenttype = 'User' AND parent IN ({placeholders})
			ORDER BY parent, name
			FOR UPDATE
			""",
			tuple(names),
			as_dict=True,
		)
		for row in role_rows:
			parent = row.get("parent")
			role = row.get("role")
			if parent in roles_by_user and role:
				roles_by_user[parent].add(role)

	return enabled_by_user, roles_by_user, custom_roles


def list_tenant_user_names(
	enabled_only: bool = False,
	*,
	for_update: bool = False,
	snapshot: tuple[dict[str, int], dict[str, set[str]], list[str]] | None = None,
) -> list[str]:
	"""Return all User docnames belonging to this tenant site (excluding platform users).

	Pass ``for_update=True`` inside user-management transactions to perform fresh
	locking reads in canonical order (``tabRole`` -> ``tabUser`` -> ``tabHas Role``).
	"""
	if for_update or snapshot is not None:
		enabled_by_user, roles_by_user, custom_roles = (
			snapshot if snapshot is not None else read_locked_user_role_snapshot()
		)
		target_role_set = TENANT_ADMIN_ROLES | TENANT_STAFF_ROLES | set(custom_roles)
		result = []
		for name, enabled in enabled_by_user.items():
			if name in PROTECTED_USERS:
				continue
			if enabled_only and not enabled:
				continue
			user_roles = roles_by_user.get(name, set())
			if user_roles.intersection(PROTECTED_PLATFORM_ROLES):
				continue
			if user_roles.intersection(target_role_set):
				result.append(name)
		return sorted(result)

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


@contextmanager
def acquire_user_management_lock(*, timeout: int = 30, blocking_timeout: int = 10):
	"""Serialize tenant user quota and last-admin mutations per site."""
	lock = frappe.cache.lock(
		f"netryx:create-user:{frappe.local.site}",
		timeout=timeout,
		blocking_timeout=blocking_timeout,
	)
	if not lock.acquire(blocking=True):
		frappe.throw(_("Another user update is in progress. Please retry."))
	try:
		yield
	finally:
		try:
			lock.release()
		except Exception:
			# Log release failures (e.g., expired TTL or Redis disconnect) without
			# masking an original exception or introducing a database commit.
			try:
				frappe.log_error(
					title="Netryx user-management lock release failed",
					message=frappe.get_traceback(),
				)
			except Exception:
				pass


def refresh_user_management_snapshot() -> None:
	"""Refresh the MariaDB MVCC snapshot via rollback ONLY when proven safe.

	Under MariaDB 11.8 ``REPEATABLE-READ`` with ``innodb_snapshot_isolation = 1``,
	reads executed before waiting on ``acquire_user_management_lock()`` pin a
	stale MVCC read view that can trigger ``ER_CHECKREAD (1020)`` (mapped to
	``frappe.QueryDeadlockError``) when locking ``tabUser`` after another worker
	commits.

	Refreshes (``frappe.db.rollback()`` -> ``ROLLBACK; START TRANSACTION;``) ONLY
	when ALL of the following preconditions hold:
	- ``frappe.flags.in_test`` is falsy (never rolls back a test harness tx).
	- ``frappe.db`` exposes ``transaction_writes``, callback managers, and
	  ``_disable_transaction_control`` / ``in_read_only_transaction`` flags.
	- ``transaction_writes == 0`` (no uncommitted INSERT/UPDATE/DELETE, including
	  ``clear_active_sessions()`` when ``deny_multiple_sessions=1``).
	- ``before_commit``, ``after_commit``, ``before_rollback``, and
	  ``after_rollback`` queues are empty (checked via ``len()``, NOT ``bool()``,
	  because Frappe's ``CallbackManager.__bool__`` always returns ``True``).
	- ``_disable_transaction_control`` is falsy and ``in_read_only_transaction``
	  is falsy.
	- ``active_savepoints`` (if tracked by the DB adapter) is empty. Note:
	  Frappe 16.68 does not track raw SQL ``SAVEPOINT`` statements, so callers
	  must not hold an open savepoint when invoking user-management mutations.

	If any precondition fails, raises ``frappe.ValidationError`` rather than
	discarding uncommitted work or silently continuing with a stale snapshot.
	"""
	flags = getattr(frappe, "flags", None)
	if flags and getattr(flags, "in_test", False):
		frappe.throw(
			_("Cannot refresh user-management transaction snapshot inside an active test transaction."),
			frappe.ValidationError,
		)

	db = getattr(frappe, "db", None)
	required_attrs = (
		"transaction_writes",
		"before_commit",
		"after_commit",
		"before_rollback",
		"after_rollback",
		"_disable_transaction_control",
		"in_read_only_transaction",
		"rollback",
	)
	if db is None or any(not hasattr(db, attr) for attr in required_attrs):
		frappe.throw(
			_("Cannot safely refresh the current database transaction state. Please retry."),
			frappe.ValidationError,
		)

	if getattr(db, "_disable_transaction_control", 0):
		frappe.throw(
			_("Cannot safely refresh the current database transaction because transaction control is disabled."),
			frappe.ValidationError,
		)

	if getattr(db, "in_read_only_transaction", False):
		frappe.throw(
			_("Cannot safely refresh a read-only database transaction."),
			frappe.ValidationError,
		)

	active_savepoints = getattr(db, "active_savepoints", None)
	if active_savepoints:
		frappe.throw(
			_("Cannot safely refresh the current database transaction while a savepoint is active."),
			frappe.ValidationError,
		)

	if int(getattr(db, "transaction_writes", 0) or 0) != 0:
		frappe.throw(
			_("Cannot safely refresh transaction state while uncommitted changes exist. Please retry."),
			frappe.ValidationError,
		)

	for cb_name in ("before_commit", "after_commit", "before_rollback", "after_rollback"):
		callbacks = getattr(db, cb_name, None)
		if callbacks is None:
			frappe.throw(
				_("Cannot safely verify pending transaction callbacks. Please retry."),
				frappe.ValidationError,
			)
		try:
			pending = len(callbacks)
		except TypeError:
			frappe.throw(
				_("Cannot safely verify pending transaction callbacks. Please retry."),
				frappe.ValidationError,
			)
		if pending > 0:
			frappe.throw(
				_("Cannot safely refresh transaction state while transaction callbacks are pending. Please retry."),
				frappe.ValidationError,
			)

	db.rollback()


def assert_not_last_active_tenant_admin(
	target_user: str,
	*,
	for_update: bool = False,
	snapshot: tuple[dict[str, int], dict[str, set[str]], list[str]] | None = None,
) -> None:
	"""Prevent deleting, disabling, or demoting the last active Tenant Admin account.

	Pass ``for_update=True`` (or a pre-locked ``snapshot``) inside mutations to read
	current committed ``User.enabled`` and ``Has Role`` rows without stale MVCC
	snapshots or Redis ``roles`` cache.
	"""
	if for_update or snapshot is not None:
		enabled_by_user, roles_by_user, _custom_roles = (
			snapshot if snapshot is not None else read_locked_user_role_snapshot()
		)
		if not enabled_by_user.get(target_user):
			return
		target_roles = roles_by_user.get(target_user, set())
		if not target_roles.intersection(TENANT_ADMIN_ROLES):
			return
		for candidate, enabled in enabled_by_user.items():
			if candidate == target_user or candidate in PROTECTED_USERS or not enabled:
				continue
			candidate_roles = roles_by_user.get(candidate, set())
			if candidate_roles.intersection(PROTECTED_PLATFORM_ROLES):
				continue
			if candidate_roles.intersection(TENANT_ADMIN_ROLES):
				return
		frappe.throw(
			_("Cannot remove or deactivate the last active Tenant Admin account. Assign another active Tenant Admin first."),
			frappe.ValidationError,
		)

	target_roles = set(frappe.get_roles(target_user))
	if not target_roles.intersection(TENANT_ADMIN_ROLES):
		return

	active_tenant_users = list_tenant_user_names(enabled_only=True)
	other_candidates = [u for u in active_tenant_users if u != target_user]
	if other_candidates:
		other_admins = frappe.get_all(
			"Has Role",
			filters={
				"parenttype": "User",
				"parent": ["in", other_candidates],
				"role": ["in", list(TENANT_ADMIN_ROLES)],
			},
			pluck="parent",
		)
		if other_admins:
			return

	frappe.throw(
		_("Cannot remove or deactivate the last active Tenant Admin account. Assign another active Tenant Admin first."),
		frappe.ValidationError,
	)


def get_entitlement_snapshot(*, for_update: bool = False) -> dict:
	"""Read the tenant's central entitlement mirror with an explicit fail-safe policy.

	Policy:
	- DocType missing -> fail-closed (no modules).
	- Status Suspended / Expired -> fail-closed (no modules).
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
