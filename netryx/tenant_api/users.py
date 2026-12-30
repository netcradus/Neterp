"""Tenant User Management APIs with strict role & quota enforcement."""

import frappe
from frappe import _
from frappe.utils import validate_email_address

from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.guards import (
	ASSIGNABLE_TENANT_ROLES,
	MODULE_ACCESS_DOCTYPE,
	ROLE_TENANT_ADMIN,
	ROLE_TENANT_STAFF,
	TENANT_ADMIN_ROLES,
	acquire_user_management_lock,
	assert_manageable_tenant_user,
	assert_manageable_tenant_user_from_snapshot,
	assert_not_last_active_tenant_admin,
	get_assignable_tenant_roles,
	get_entitlement_snapshot,
	get_password_change_required_map,
	list_tenant_user_names,
	read_locked_user_role_snapshot,
	refresh_user_management_snapshot,
	require_active_entitlement,
	require_tenant_admin,
	set_password_change_required,
	validate_assignable_roles,
)

MAX_PASSWORD_LEN = 512


def _validate_password_value(
	password: object,
	*,
	confirm_password: object = None,
	require_confirm: bool = False,
	label: str = "Password",
	check_strength: bool = False,
	user_data: tuple | None = None,
) -> str:
	"""Validate password presence, length, confirmation, and strength without logging secrets."""
	if not isinstance(password, str) or not password:
		frappe.throw(_("{0} is required.").format(label), frappe.ValidationError)
	if len(password) > MAX_PASSWORD_LEN:
		frappe.throw(_("{0} exceeds the maximum allowed length.").format(label), frappe.ValidationError)
	if len(password) < 8:
		frappe.throw(_("{0} must be at least 8 characters long.").format(label), frappe.ValidationError)
	if require_confirm or confirm_password is not None:
		if not isinstance(confirm_password, str) or password != confirm_password:
			frappe.throw(_("{0} and confirmation do not match.").format(label), frappe.ValidationError)
	if check_strength:
		has_upper = any(ch.isupper() for ch in password)
		has_lower = any(ch.islower() for ch in password)
		has_digit = any(ch.isdigit() for ch in password)
		if not (has_upper and has_lower and has_digit):
			frappe.throw(
				_("{0} must contain at least one uppercase letter, one lowercase letter, and one number.").format(label),
				frappe.ValidationError,
			)
		if getattr(frappe, "db", None) is not None and callable(getattr(frappe, "get_system_settings", None)):
			try:
				if frappe.get_system_settings("enable_password_policy"):
					from frappe.core.doctype.user.user import handle_password_test_fail, test_password_strength

					result = test_password_strength(password, user_data=user_data)
					feedback = (result or {}).get("feedback")
					if feedback and not feedback.get("password_policy_validation_passed", False):
						handle_password_test_fail(feedback)
			except frappe.ValidationError:
				raise
			except Exception:
				pass
	return password

ALLOWED_USER_PERMISSION_DOCTYPES = (
	"Company",
	"Department",
	"Branch",
	"Warehouse",
	"Cost Center",
	"Project",
	"Task",
	"ToDo",
)


def _validate_requested_modules(modules: list[str] | None, allowed_modules: list[str]) -> list[str]:
	"""Normalize module names and reject values outside the site's current entitlement."""
	if modules is None:
		return []
	if not isinstance(modules, (list, tuple)):
		frappe.throw(_("Module access must be supplied as a list."), frappe.ValidationError)

	allowed_set = set(allowed_modules)
	chosen = set()
	for value in modules:
		if not isinstance(value, str) or not value.strip():
			frappe.throw(_("Module names must be non-empty text values."), frappe.ValidationError)
		module = value.strip()
		if module not in allowed_set:
			frappe.throw(_("The module '{0}' is not included in this tenant's entitlement.").format(module), frappe.PermissionError)
		chosen.add(module)
	return sorted(chosen)


def _sync_user_modules(user: str, modules: list[str] | None, allowed_modules: list[str]) -> list[str]:
	"""Replace enabled Netryx User Module Access rows for a user within entitled modules."""
	if not frappe.db.table_exists(MODULE_ACCESS_DOCTYPE):
		frappe.throw(
			_("User module access is unavailable. Run the Netryx app migration before managing users."),
			frappe.ValidationError,
		)

	chosen = _validate_requested_modules(modules, allowed_modules)

	frappe.db.delete(MODULE_ACCESS_DOCTYPE, {"user": user})
	for mod in chosen:
		frappe.get_doc({
			"doctype": MODULE_ACCESS_DOCTYPE,
			"user": user,
			"module": mod,
			"enabled": 1,
		}).insert(ignore_permissions=True)
	return chosen


def _get_user_modules_map(users: list[str]) -> dict[str, list[str]]:
	if not users or not frappe.db.table_exists(MODULE_ACCESS_DOCTYPE):
		return {}
	rows = frappe.get_all(
		MODULE_ACCESS_DOCTYPE,
		filters={"user": ["in", users], "enabled": 1},
		fields=["user", "module"],
		order_by="module asc",
	)
	mapping: dict[str, list[str]] = {}
	for row in rows:
		mapping.setdefault(row.user, []).append(row.module)
	return mapping


def _get_user_roles_map(users: list[str]) -> dict[str, list[str]]:
	if not users:
		return {}
	allowed_roles = set(ASSIGNABLE_TENANT_ROLES) | set(get_assignable_tenant_roles())
	rows = frappe.get_all(
		"Has Role",
		filters={"parenttype": "User", "parent": ["in", users]},
		fields=["parent", "role"],
	)
	mapping: dict[str, list[str]] = {}
	for row in rows:
		if row.role in allowed_roles:
			mapping.setdefault(row.parent, []).append(row.role)
	return mapping


def _get_user_employee_map(users: list[str]) -> dict[str, dict]:
	"""Return linked Employee metadata when ERPNext Employee DocType is installed on this site."""
	if not users or not frappe.db.exists("DocType", "Employee"):
		return {}
	fields = ["name", "user_id", "employee_name", "status"]
	meta = frappe.get_meta("Employee")
	if meta.get_field("department"):
		fields.append("department")
	if meta.get_field("designation"):
		fields.append("designation")
	rows = frappe.get_all("Employee", filters={"user_id": ["in", users]}, fields=fields)
	return {
		row.user_id: {
			"name": row.name,
			"employee_name": row.get("employee_name") or row.name,
			"department": row.get("department") or "",
			"designation": row.get("designation") or "",
			"status": row.get("status") or "Active",
		}
		for row in rows
		if row.get("user_id")
	}


def _enforce_active_user_limit(
	*,
	for_update: bool = False,
	snapshot: tuple[dict[str, int], dict[str, set[str]], list[str]] | None = None,
	entitlement: dict | None = None,
) -> dict:
	active_users = list_tenant_user_names(enabled_only=True, for_update=for_update, snapshot=snapshot)
	resolved_entitlement = entitlement if entitlement is not None else get_entitlement_snapshot(for_update=for_update)
	user_limit = resolved_entitlement["user_limit"]
	if user_limit > 0:
		active_count = len(active_users)
		if active_count >= user_limit:
			frappe.throw(
				_("Active user limit reached ({0} of {1}). Upgrade your plan or deactivate an existing user.").format(
					active_count, user_limit
				),
				frappe.ValidationError,
			)
	return resolved_entitlement


def _escape_like(value: str) -> str:
	return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _parse_list_int(value: object, default: int, label: str, minimum: int, maximum: int) -> int:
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


@frappe.whitelist(methods=["GET"])
def list_users(
	search: str | None = None,
	status: str | None = None,
	role: str | None = None,
	limit: int = 50,
	offset: int = 0,
) -> dict:
	"""List tenant-scoped users with search, status, and role filters."""
	require_tenant_admin()

	limit = _parse_list_int(limit, 50, "Limit", 1, 100)
	offset = _parse_list_int(offset, 0, "Offset", 0, 1_000_000)

	if status is not None and not isinstance(status, str):
		frappe.throw(_("Status filter must be plain text."), frappe.ValidationError)
	if role is not None and not isinstance(role, str):
		frappe.throw(_("Role filter must be plain text."), frappe.ValidationError)
	if search is not None and not isinstance(search, str):
		frappe.throw(_("Search filter must be plain text."), frappe.ValidationError)

	tenant_users = list_tenant_user_names(enabled_only=False)
	entitlement = get_entitlement_snapshot()

	assignable_roles = get_assignable_tenant_roles()
	employee_module_installed = bool(frappe.db.exists("DocType", "Employee"))

	if not tenant_users:
		return {
			"users": [],
			"total": 0,
			"quota": {
				"active": 0,
				"limit": entitlement["user_limit"],
			},
			"assignable_roles": assignable_roles,
			"available_modules": entitlement["modules"],
			"employee_module_installed": employee_module_installed,
		}

	filters: dict = {"name": ["in", tenant_users]}
	if status == "active":
		filters["enabled"] = 1
	elif status == "inactive":
		filters["enabled"] = 0

	or_filters = []
	clean_search = (search or "").strip()[:100]
	if clean_search:
		pat = f"%{_escape_like(clean_search)}%"
		or_filters = [
			["User", "full_name", "like", pat],
			["User", "email", "like", pat],
			["User", "mobile_no", "like", pat],
		]

	role_filtered_users = tenant_users
	if role:
		if role not in assignable_roles:
			role_filtered_users = []
		else:
			role_filtered_users = sorted(
				set(tenant_users)
				& set(
					frappe.get_all(
						"Has Role",
						filters={"parenttype": "User", "parent": ["in", tenant_users], "role": role},
						pluck="parent",
					)
				)
			)

	if not role_filtered_users:
		return {
			"users": [],
			"total": 0,
			"quota": {"active": len(list_tenant_user_names(enabled_only=True)), "limit": entitlement["user_limit"]},
			"assignable_roles": assignable_roles,
			"available_modules": entitlement["modules"],
			"employee_module_installed": employee_module_installed,
		}

	filters["name"] = ["in", role_filtered_users]
	total = len(
		frappe.get_all(
			"User",
			filters=filters,
			or_filters=or_filters,
			pluck="name",
		)
	)
	rows = frappe.get_all(
		"User",
		filters=filters,
		or_filters=or_filters,
		fields=[
			"name",
			"email",
			"first_name",
			"last_name",
			"full_name",
			"mobile_no",
			"phone",
			"enabled",
			"creation",
			"last_active",
		],
		order_by="creation desc",
		limit_start=offset,
		limit_page_length=limit,
	)

	names = [r.name for r in rows]
	roles_map = _get_user_roles_map(names)
	modules_map = _get_user_modules_map(names)
	employee_map = _get_user_employee_map(names)
	must_change_set = get_password_change_required_map(names)

	users = []
	for r in rows:
		user_roles = roles_map.get(r.name, [])
		users.append({
			"name": r.name,
			"email": r.email or r.name,
			"first_name": r.first_name or "",
			"last_name": r.last_name or "",
			"full_name": r.full_name or r.email or r.name,
			"phone": r.mobile_no or r.phone or "",
			"enabled": int(r.enabled or 0),
			"must_change_password": 1 if r.name in must_change_set else 0,
			"role": user_roles[0] if user_roles else ROLE_TENANT_STAFF,
			"roles": user_roles,
			"modules": modules_map.get(r.name, []),
			"employee": employee_map.get(r.name),
			"creation": str(r.creation),
			"last_active": str(r.last_active) if r.last_active else None,
		})

	active_count = len(list_tenant_user_names(enabled_only=True))

	return {
		"users": users,
		"total": total,
		"quota": {
			"active": active_count,
			"limit": entitlement["user_limit"],
		},
		"assignable_roles": assignable_roles,
		"available_modules": entitlement["modules"],
		"employee_module_installed": employee_module_installed,
	}


@frappe.whitelist(methods=["POST"])
def create_user(
	first_name: str,
	email: str,
	password: str,
	last_name: str | None = None,
	phone: str | None = None,
	role: str = ROLE_TENANT_STAFF,
	modules: list[str] | None = None,
	must_change_password: int = 0,
) -> dict:
	"""Create a new tenant user with role validation and active user limit enforcement."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="create tenant users")

	first_name = (first_name or "").strip()
	last_name = (last_name or "").strip()
	email = (email or "").strip().lower()
	phone = (phone or "").strip()
	must_change_flag = 1 if int(must_change_password or 0) else 0

	if not first_name:
		frappe.throw(_("First name is required."))
	if not email:
		frappe.throw(_("Email address is required."))
	validate_email_address(email, throw=True)
	if not password or len(password) < 8:
		frappe.throw(_("Password must be at least 8 characters long."))

	validated_roles = validate_assignable_roles([role or ROLE_TENANT_STAFF])
	assigned_role = validated_roles[0]

	if frappe.db.exists("User", {"email": email}) or frappe.db.exists("User", email):
		frappe.throw(_("A user with this email already exists."))

	if not frappe.db.exists("Role", assigned_role):
		frappe.throw(_("Role {0} is not configured on this site.").format(assigned_role))

	with acquire_user_management_lock():
		# Refresh MVCC snapshot safely after acquiring the lock (avoids MariaDB 11.8
		# ER_CHECKREAD 1020 on stale pre-lock read views; refuses if writes exist).
		refresh_user_management_snapshot()
		# Canonical lock order: tabRole -> tabUser -> tabHas Role -> entitlement rows.
		snapshot = read_locked_user_role_snapshot()

		# Revalidate assigned role against the locked custom-role snapshot.
		validated_roles = validate_assignable_roles([assigned_role], custom_roles=snapshot[2])
		assigned_role = validated_roles[0]
		if assigned_role not in snapshot[2] and not frappe.db.exists("Role", assigned_role):
			frappe.throw(_("Role {0} is not configured on this site.").format(assigned_role))

		# Re-check email collision under lock across BOTH System Users and Website Users
		# (read_locked_user_role_snapshot only locks System Users). Keep before entitlement
		# lock to preserve canonical order: tabRole -> tabUser -> tabHas Role -> entitlement.
		if frappe.db.sql(
			"SELECT name FROM `tabUser` WHERE name = %s OR email = %s LIMIT 1 FOR UPDATE",
			(email, email),
		):
			frappe.throw(_("A user with this email already exists."), frappe.ValidationError)

		entitlement = get_entitlement_snapshot(for_update=True)
		require_active_entitlement(ctx, action="create tenant users", entitlement=entitlement)
		_enforce_active_user_limit(for_update=True, snapshot=snapshot, entitlement=entitlement)

		user_doc = frappe.get_doc({
			"doctype": "User",
			"email": email,
			"first_name": first_name,
			"last_name": last_name,
			"mobile_no": phone,
			"enabled": 1,
			"user_type": "System User",
			"send_welcome_email": 0,
		})
		user_doc.new_password = password
		user_doc.append("roles", {"role": assigned_role})
		user_doc.insert(ignore_permissions=True)

		if must_change_flag:
			set_password_change_required(user_doc.name, True)

		synced_modules = _sync_user_modules(user_doc.name, modules, entitlement["modules"])
		record_admin_audit(
			"Users",
			"User Created",
			f"Created user {user_doc.email} with role {assigned_role}"
			+ (" (password change required on first login)" if must_change_flag else ""),
			target=user_doc.name,
		)
		frappe.db.commit()

		return {
			"name": user_doc.name,
			"email": user_doc.email,
			"full_name": user_doc.full_name,
			"role": assigned_role,
			"modules": synced_modules,
			"enabled": 1,
			"must_change_password": must_change_flag,
		}


@frappe.whitelist(methods=["POST"])
def set_temporary_password(
	user: str,
	temporary_password: str,
	confirm_password: str,
) -> dict:
	"""Set a temporary password for a tenant staff user and require change on next login."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="set a temporary password")
	target_user = (user or "").strip() if isinstance(user, str) else ""
	if not target_user:
		frappe.throw(_("User is required."), frappe.ValidationError)
	if target_user == ctx["user"]:
		frappe.throw(_("Use Change Password to update your own account password."), frappe.ValidationError)

	clean_password = _validate_password_value(
		temporary_password,
		confirm_password=confirm_password,
		require_confirm=True,
		label="Temporary password",
		check_strength=True,
	)
	assert_manageable_tenant_user(target_user)

	with acquire_user_management_lock():
		refresh_user_management_snapshot()
		# Canonical lock order: tabRole -> tabUser -> tabHas Role -> entitlement rows.
		snapshot = read_locked_user_role_snapshot()
		assert_manageable_tenant_user_from_snapshot(target_user, snapshot)

		target_roles = snapshot[1].get(target_user, set())
		if ctx.get("role_mode") != "super" and target_roles.intersection(TENANT_ADMIN_ROLES):
			frappe.throw(
				_("Tenant Admin can only set temporary passwords for staff users."),
				frappe.PermissionError,
			)

		entitlement = get_entitlement_snapshot(for_update=True)
		require_active_entitlement(ctx, action="set a temporary password", entitlement=entitlement)

		doc = frappe.get_doc("User", target_user, for_update=True)

		from frappe.sessions import clear_sessions
		from frappe.utils.password import update_password as _update_password_hash

		_update_password_hash(user=doc.name, pwd=clean_password, logout_all_sessions=False)
		clear_sessions(user=doc.name, keep_current=False, force=True)
		frappe.db.set_value(
			"User",
			doc.name,
			{"reset_password_key": "", "last_reset_password_key_generated_on": None},
			update_modified=False,
		)
		set_password_change_required(doc.name, True)

		record_admin_audit(
			"Users",
			"Temporary Password Set",
			f"Temporary password configured for {doc.email or doc.name}; password change required on next login.",
			target=doc.name,
		)
		frappe.db.commit()

		return {
			"name": doc.name,
			"email": doc.email or doc.name,
			"must_change_password": 1,
		}


@frappe.whitelist(methods=["POST"])
def update_user(
	user: str,
	first_name: str | None = None,
	last_name: str | None = None,
	phone: str | None = None,
	role: str | None = None,
	modules: list[str] | None = None,
) -> dict:
	"""Update an existing tenant user's profile, tenant role, and module permissions."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="update tenant users")
	assert_manageable_tenant_user(user)

	with acquire_user_management_lock():
		refresh_user_management_snapshot()
		# Canonical lock order: tabRole -> tabUser -> tabHas Role -> entitlement rows.
		snapshot = read_locked_user_role_snapshot()
		assert_manageable_tenant_user_from_snapshot(user, snapshot)
		entitlement = get_entitlement_snapshot(for_update=True)
		require_active_entitlement(ctx, action="update tenant users", entitlement=entitlement)

		new_role = None
		if role is not None:
			# Validate against the locked custom role snapshot (zero unlocked tabRole read).
			validated_roles = validate_assignable_roles([role], custom_roles=snapshot[2])
			new_role = validated_roles[0]
			if new_role not in snapshot[2] and not frappe.db.exists("Role", new_role):
				frappe.throw(_("Role {0} is not configured on this site.").format(new_role))
			# Prevent an admin from accidentally stripping their own admin role via update.
			if user == ctx["user"] and new_role not in TENANT_ADMIN_ROLES:
				frappe.throw(_("You cannot demote your own Tenant Admin account."))
			if new_role not in TENANT_ADMIN_ROLES:
				assert_not_last_active_tenant_admin(user, for_update=True, snapshot=snapshot)

		doc = frappe.get_doc("User", user, for_update=True)

		if first_name is not None:
			clean_first = first_name.strip()
			if not clean_first:
				frappe.throw(_("First name cannot be empty."))
			doc.first_name = clean_first

		if last_name is not None:
			doc.last_name = last_name.strip()

		if phone is not None:
			doc.mobile_no = phone.strip()

		if new_role is not None:
			removable = set(ASSIGNABLE_TENANT_ROLES) | set(snapshot[2])
			doc.roles = [row for row in doc.roles if row.role not in removable]
			doc.append("roles", {"role": new_role})

		doc.save(ignore_permissions=True)

		synced_modules = None
		if modules is not None:
			synced_modules = _sync_user_modules(doc.name, modules, entitlement["modules"])

		record_admin_audit(
			"Users",
			"User Updated",
			f"Updated user {doc.email or doc.name}",
			target=doc.name,
		)
		frappe.db.commit()

		return {
			"name": doc.name,
			"email": doc.email,
			"full_name": doc.full_name,
			"phone": doc.mobile_no or "",
			"enabled": int(doc.enabled or 0),
			"modules": synced_modules if synced_modules is not None else _get_user_modules_map([doc.name]).get(doc.name, []),
		}


@frappe.whitelist(methods=["POST"])
def set_user_status(user: str, enabled: int) -> dict:
	"""Activate or deactivate a tenant user (never self, last admin, or platform accounts)."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="change tenant user status")
	assert_manageable_tenant_user(user)

	enabled_flag = 1 if int(enabled) else 0
	if user == ctx["user"] and enabled_flag == 0:
		frappe.throw(_("You cannot deactivate your own account."))

	with acquire_user_management_lock():
		refresh_user_management_snapshot()
		# Canonical lock order: tabRole -> tabUser -> tabHas Role -> entitlement rows.
		snapshot = read_locked_user_role_snapshot()
		assert_manageable_tenant_user_from_snapshot(user, snapshot)
		entitlement = get_entitlement_snapshot(for_update=True)
		require_active_entitlement(ctx, action="change tenant user status", entitlement=entitlement)

		current_enabled = snapshot[0][user]
		if enabled_flag == 1 and not current_enabled:
			_enforce_active_user_limit(for_update=True, snapshot=snapshot, entitlement=entitlement)
		elif enabled_flag == 0 and current_enabled:
			assert_not_last_active_tenant_admin(user, for_update=True, snapshot=snapshot)

		doc = frappe.get_doc("User", user, for_update=True)
		if int(doc.enabled or 0) == enabled_flag:
			return {
				"name": doc.name,
				"enabled": int(doc.enabled or 0),
			}

		doc.enabled = enabled_flag
		doc.save(ignore_permissions=True)
		record_admin_audit(
			"Users",
			"User Activated" if enabled_flag else "User Deactivated",
			f"{'Activated' if enabled_flag else 'Deactivated'} user {doc.email or doc.name}",
			target=doc.name,
		)
		frappe.db.commit()

		return {
			"name": doc.name,
			"enabled": int(doc.enabled),
		}


def _allowed_permission_doctypes() -> list[str]:
	return [dt for dt in ALLOWED_USER_PERMISSION_DOCTYPES if frappe.db.exists("DocType", dt)]


@frappe.whitelist(methods=["GET"])
def get_user_permissions(user: str) -> dict:
	"""List record-level User Permission rules for a tenant user."""
	require_tenant_admin()
	assert_manageable_tenant_user(user)

	allowed_doctypes = _allowed_permission_doctypes()
	rows = frappe.get_all(
		"User Permission",
		filters={"user": user},
		fields=["name", "allow", "for_value", "is_default", "apply_to_all_doctypes"],
		order_by="creation desc",
	)
	permissions = [
		{
			"name": r.name,
			"allow": r.allow,
			"for_value": r.for_value,
			"is_default": int(r.is_default or 0),
			"apply_to_all_doctypes": int(r.apply_to_all_doctypes or 0),
		}
		for r in rows
		if r.allow in allowed_doctypes
	]
	return {
		"user": user,
		"permissions": permissions,
		"allowed_doctypes": allowed_doctypes,
	}


@frappe.whitelist(methods=["POST"])
def add_user_permission(user: str, allow: str, for_value: str) -> dict:
	"""Assign a scoped record-level User Permission to a tenant user."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="assign user permissions")
	assert_manageable_tenant_user(user)

	clean_allow = (allow or "").strip()
	clean_value = (for_value or "").strip()
	allowed_doctypes = _allowed_permission_doctypes()
	if clean_allow not in allowed_doctypes:
		frappe.throw(
			_("Record permission scoping is not allowed for DocType: {0}").format(clean_allow),
			frappe.PermissionError,
		)
	if not clean_value:
		frappe.throw(_("Target record name is required."))
	if not frappe.db.exists(clean_allow, clean_value):
		frappe.throw(_("{0} '{1}' does not exist.").format(clean_allow, clean_value), frappe.DoesNotExistError)

	existing = frappe.db.get_value(
		"User Permission",
		{"user": user, "allow": clean_allow, "for_value": clean_value},
		"name",
	)
	if existing:
		return {"name": existing, "user": user, "allow": clean_allow, "for_value": clean_value}

	doc = frappe.get_doc({
		"doctype": "User Permission",
		"user": user,
		"allow": clean_allow,
		"for_value": clean_value,
		"apply_to_all_doctypes": 1,
	})
	doc.insert(ignore_permissions=True)
	record_admin_audit(
		"Users",
		"User Permission Added",
		f"Scoped {user} on {clean_allow}: {clean_value}",
		target=user,
	)
	frappe.db.commit()
	return {"name": doc.name, "user": user, "allow": clean_allow, "for_value": clean_value}


@frappe.whitelist(methods=["POST"])
def remove_user_permission(name: str) -> dict:
	"""Delete a tenant user's record-level User Permission."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="remove user permissions")
	clean_name = (name or "").strip()
	if not clean_name or not frappe.db.exists("User Permission", clean_name):
		frappe.throw(_("User permission not found."), frappe.DoesNotExistError)

	perm_doc = frappe.get_doc("User Permission", clean_name)
	assert_manageable_tenant_user(perm_doc.user)
	if perm_doc.allow not in _allowed_permission_doctypes():
		frappe.throw(_("This permission belongs to the platform and cannot be removed here."), frappe.PermissionError)

	frappe.delete_doc("User Permission", clean_name, ignore_permissions=True)
	record_admin_audit(
		"Users",
		"User Permission Removed",
		f"Removed scope {perm_doc.allow}: {perm_doc.for_value} for {perm_doc.user}",
		target=perm_doc.user,
	)
	frappe.db.commit()
	return {"deleted": clean_name}
