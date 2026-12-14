"""Legacy module-access helpers secured and typed for Frappe 17."""

import frappe

from netryx.tenant_api.guards import (
	MODULE_ACCESS_DOCTYPE,
	ROLE_TENANT_STAFF,
	assert_manageable_tenant_user,
	get_entitlement_snapshot,
	require_authenticated_tenant_user,
	require_tenant_admin,
)


@frappe.whitelist(methods=["POST"])
def create_staff(
	first_name: str,
	email: str,
	password: str,
	modules: list[str] | str | None = None,
) -> dict:
	"""Create a Tenant Staff user safely via tenant_api.users (admin-only)."""
	require_tenant_admin()

	parsed_modules = frappe.parse_json(modules) if isinstance(modules, str) else modules
	from netryx.tenant_api.users import create_user

	created = create_user(
		first_name=first_name,
		email=email,
		password=password,
		role=ROLE_TENANT_STAFF,
		modules=parsed_modules,
	)
	return {
		"success": True,
		"user": created["name"],
	}


@frappe.whitelist(methods=["GET"])
def get_user_modules(user: str | None = None) -> list[str]:
	"""Return enabled, centrally entitled modules for the current user (or managed user for admins)."""
	ctx = require_authenticated_tenant_user()
	target_user = (user or ctx["user"]).strip()

	if target_user != ctx["user"]:
		require_tenant_admin()
		assert_manageable_tenant_user(target_user)

	if not frappe.db.table_exists(MODULE_ACCESS_DOCTYPE):
		return []

	allowed = set(get_entitlement_snapshot()["modules"])
	records = frappe.get_all(
		MODULE_ACCESS_DOCTYPE,
		filters={
			"user": target_user,
			"enabled": 1,
		},
		pluck="module",
		order_by="module asc",
	)
	return [mod for mod in records if mod in allowed]
