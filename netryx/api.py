"""Legacy module-access helpers secured and typed for Frappe 17."""

import frappe
from frappe.utils import getdate, today

from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.guards import (
	MODULE_ACCESS_DOCTYPE,
	PROFILE_DOCTYPE,
	ROLE_TENANT_STAFF,
	acquire_user_management_lock,
	assert_manageable_tenant_user,
	assert_not_last_active_tenant_admin,
	get_entitlement_snapshot,
	read_locked_user_role_snapshot,
	refresh_user_management_snapshot,
	require_authenticated_tenant_user,
	require_tenant_admin,
	set_password_change_required,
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


def _current_user_doc():
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw("Login required", frappe.AuthenticationError)
	return frappe.get_doc("User", user)


@frappe.whitelist(methods=["GET"])
def get_my_profile() -> dict:
	"""Return the current authenticated user's profile fields."""
	user = _current_user_doc()

	age = None
	if user.birth_date:
		dob = getdate(user.birth_date)
		current = getdate(today())
		age = current.year - dob.year - ((current.month, current.day) < (dob.month, dob.day))

	return {
		"name": user.full_name or user.first_name or user.name,
		"first_name": user.first_name or "",
		"middle_name": user.middle_name or "",
		"last_name": user.last_name or "",
		"email": user.email,
		"birth_date": str(user.birth_date) if user.birth_date else "",
		"age": age,
		"user_image": user.user_image or "",
		"phone": user.phone or "",
		"mobile_no": user.mobile_no or "",
		"location": user.location or "",
		"bio": user.bio or "",
	}


@frappe.whitelist(methods=["POST"])
def update_my_profile(
	first_name: str,
	middle_name: str | None = None,
	last_name: str | None = None,
	birth_date: str | None = None,
	phone: str | None = None,
	mobile_no: str | None = None,
	location: str | None = None,
	bio: str | None = None,
) -> dict:
	"""Update the current authenticated user's own profile fields."""
	user = _current_user_doc()

	first_name = (first_name or "").strip()
	if not first_name:
		frappe.throw("First name is required.")

	user.first_name = first_name
	user.middle_name = (middle_name or "").strip()
	user.last_name = (last_name or "").strip()

	if birth_date:
		dob = getdate(birth_date)
		if dob > getdate(today()):
			frappe.throw("Date of birth cannot be in the future.")
		user.birth_date = dob
	else:
		user.birth_date = None

	user.phone = (phone or "").strip()
	user.mobile_no = (mobile_no or "").strip()
	user.location = (location or "").strip()
	user.bio = (bio or "").strip()

	user.save(ignore_permissions=True)
	return get_my_profile()


@frappe.whitelist(methods=["POST"])
def change_my_password(
	old_password: str,
	new_password: str,
	confirm_password: str | None = None,
) -> dict | str | None:
	"""Change the current user's password via Frappe's authenticated password handler."""
	_current_user_doc()

	if not old_password or not new_password:
		frappe.throw("Current and new passwords are required.")

	if old_password == new_password:
		frappe.throw("New password must be different from your current password.")

	from netryx.tenant_api.users import _validate_password_value

	_validate_password_value(
		new_password,
		confirm_password=confirm_password,
		require_confirm=confirm_password is not None,
		label="New password",
		check_strength=True,
	)

	from frappe.core.doctype.user.user import update_password

	return update_password(
		new_password=new_password,
		old_password=old_password,
		logout_all_sessions=1,
	)


@frappe.whitelist(methods=["POST"])
def complete_first_login_password_change(
	new_password: str,
	confirm_password: str,
) -> dict:
	"""Complete mandatory first-login password change for users with a temporary password."""
	ctx = require_authenticated_tenant_user(allow_password_change_pending=True)
	username = ctx["user"]

	if ctx.get("role_mode") == "super":
		frappe.throw("First-login temporary password flow does not apply to Super Admin accounts.", frappe.PermissionError)

	if not ctx.get("must_change_password"):
		frappe.throw("No mandatory password change is pending for this account.", frappe.ValidationError)

	account = ctx.get("account") or {}
	user_data = (
		account.get("first_name"),
		account.get("middle_name"),
		account.get("last_name"),
		account.get("email"),
		account.get("birth_date"),
	)
	from netryx.tenant_api.users import _validate_password_value

	clean_password = _validate_password_value(
		new_password,
		confirm_password=confirm_password,
		require_confirm=True,
		label="New password",
		check_strength=True,
		user_data=user_data,
	)

	from frappe.utils.password import Auth, passlibctx
	from frappe.utils.password import update_password as _update_password_hash

	current_rows = (
		frappe.qb.from_(Auth)
		.select(Auth.password)
		.where(
			(Auth.doctype == "User")
			& (Auth.name == username)
			& (Auth.fieldname == "password")
			& (Auth.encrypted == 0)
		)
		.limit(1)
		.run(as_dict=True)
	)
	if current_rows and current_rows[0].get("password") and passlibctx.verify(clean_password, current_rows[0]["password"]):
		frappe.throw("New password must be different from your temporary password.", frappe.ValidationError)

	_update_password_hash(user=username, pwd=clean_password, logout_all_sessions=1)
	frappe.db.set_value(
		"User",
		username,
		{
			"last_password_reset_date": today(),
			"reset_password_key": "",
			"last_reset_password_key_generated_on": None,
		},
		update_modified=False,
	)
	set_password_change_required(username, False)
	record_admin_audit(
		"Users",
		"First-Login Password Changed",
		f"User {username} completed mandatory first-login password change.",
		target=username,
	)
	frappe.db.commit()

	return {
		"success": True,
		"must_change_password": 0,
		"home_route": "/tenant",
	}


@frappe.whitelist(methods=["POST"])
def delete_my_account(old_password: str, confirmation: str) -> dict:
	"""Delete the current non-system user account after password re-authentication."""
	_current_user_doc()
	username = frappe.session.user

	if username in ("Administrator", "Guest"):
		frappe.throw("This system account cannot be deleted.")

	if confirmation != "DELETE MY ACCOUNT":
		frappe.throw("The confirmation phrase does not match.")

	if not old_password:
		frappe.throw("Your current password is required.")

	frappe.local.login_manager.check_password(username, old_password)

	with acquire_user_management_lock():
		refresh_user_management_snapshot()
		snapshot = read_locked_user_role_snapshot(include_admin=True)
		enabled_by_user, roles_by_user, _custom_roles = snapshot
		if username not in enabled_by_user or not enabled_by_user[username]:
			frappe.throw("Your account is disabled or unavailable.", frappe.PermissionError)

		roles = roles_by_user.get(username, set())
		if "System Manager" in roles:
			other_active_managers = [
				manager
				for manager, manager_roles in roles_by_user.items()
				if manager != username
				and "System Manager" in manager_roles
				and enabled_by_user.get(manager)
			]
			if not other_active_managers:
				frappe.throw(
					"You are the last active System Manager. "
					"Assign another active System Manager before deleting this account."
				)

		assert_not_last_active_tenant_admin(username, for_update=True, snapshot=snapshot)
		# Record audit before deleting User so it rolls back atomically if delete_doc fails.
		record_admin_audit(
			"Users",
			"Account Self-Deleted",
			f"User {username} deleted their own account",
			target=username,
			reference_doctype=PROFILE_DOCTYPE,
			reference_name=PROFILE_DOCTYPE,
		)
		frappe.delete_doc("User", username, ignore_permissions=True)
		frappe.db.commit()
	return {"success": True, "message": "Account deletion completed."}
