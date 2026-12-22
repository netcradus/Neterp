"""Server-side access checks for the Tenant Admin module.

Every whitelisted method in this package starts with one of the ``require_*``
functions. The checks only use the authenticated Frappe session; nothing the
browser sends is trusted for identity or role decisions.
"""

import frappe
from frappe import _

from netryx.tenant_admin.constants import (
	PROTECTED_ROLES,
	PROTECTED_USERS,
	ROLE_TENANT_ADMIN,
	ROLE_TENANT_STAFF,
	TENANT_ROLES,
)


def _session_user() -> str:
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Please log in to continue."), frappe.AuthenticationError)

	enabled = frappe.db.get_value("User", user, "enabled")
	if not enabled:
		frappe.throw(_("Your account is disabled."), frappe.PermissionError)
	return user


def is_platform_user(user: str) -> bool:
	"""Platform operators (System Manager / Administrator) may act as tenant admin."""
	return user == "Administrator" or "System Manager" in frappe.get_roles(user)


def get_panel(user: str) -> str | None:
	"""Return which panel the user may open: 'admin', 'staff' or None."""
	roles = set(frappe.get_roles(user))
	if ROLE_TENANT_ADMIN in roles or is_platform_user(user):
		return "admin"
	if ROLE_TENANT_STAFF in roles:
		return "staff"
	return None


def require_tenant_member() -> str:
	"""Allow Tenant Admin, Tenant Staff and platform operators."""
	user = _session_user()
	if not get_panel(user):
		frappe.throw(_("You do not have access to this workspace."), frappe.PermissionError)
	return user


def require_tenant_admin() -> str:
	"""Allow only Tenant Admin (or a platform operator)."""
	user = _session_user()
	if get_panel(user) != "admin":
		frappe.throw(_("Only a Tenant Admin can do this."), frappe.PermissionError)
	return user


def is_protected_user(user: str) -> bool:
	if user in PROTECTED_USERS:
		return True
	return bool(PROTECTED_ROLES.intersection(frappe.get_roles(user)))


def is_tenant_user(user: str) -> bool:
	roles = frappe.get_roles(user)
	return any(role in roles for role in TENANT_ROLES)


def assert_manageable_user(user: str) -> None:
	"""A Tenant Admin may only manage tenant users, never platform accounts."""
	if not user or not frappe.db.exists("User", user):
		frappe.throw(_("User not found."), frappe.DoesNotExistError)
	if is_protected_user(user) or not is_tenant_user(user):
		frappe.throw(_("This account is managed by the platform and cannot be changed here."), frappe.PermissionError)


def tenant_user_names(enabled_only: bool = False) -> list[str]:
	"""Names of all users that hold a tenant role and are not platform accounts."""
	filters = {"parenttype": "User", "role": ["in", list(TENANT_ROLES)]}
	names = set(frappe.get_all("Has Role", filters=filters, pluck="parent"))
	names -= PROTECTED_USERS
	if not names:
		return []

	user_filters = {"name": ["in", list(names)]}
	if enabled_only:
		user_filters["enabled"] = 1
	candidates = frappe.get_all("User", filters=user_filters, pluck="name")

	protected = set(
		frappe.get_all(
			"Has Role",
			filters={"parenttype": "User", "parent": ["in", candidates], "role": ["in", list(PROTECTED_ROLES)]},
			pluck="parent",
		)
	) if candidates else set()
	return sorted(name for name in candidates if name not in protected)
