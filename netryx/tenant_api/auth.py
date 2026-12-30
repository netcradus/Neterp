"""Session context, branding bootstrap, and role-based routing helpers."""

import frappe
from frappe.sessions import get_csrf_token
from werkzeug.exceptions import HTTPException
from werkzeug.utils import redirect as werkzeug_redirect

from netryx.tenant_api.guards import (
	PROFILE_DOCTYPE,
	PROTECTED_USERS,
	ROLE_SUPER_ADMIN,
	TENANT_ADMIN_ROLES,
	PasswordChangeRequiredError,
	get_allowed_pages_for_user,
	get_effective_doctype_permissions,
	get_entitlement_snapshot,
	get_user_assigned_modules,
	is_password_change_required,
	is_sales_role,
	require_authenticated_tenant_user,
)

_PASSWORD_CHANGE_ALLOWED_METHODS = frozenset({
	"login",
	"logout",
	"netryx.tenant_api.auth.get_session_context",
	"netryx.api.complete_first_login_password_change",
})
_PASSWORD_CHANGE_ALLOWED_PATHS = frozenset({
	"/tenant",
	"/tenant/",
	"/login",
	"/login/",
	"/favicon.ico",
	"/robots.txt",
})
_PASSWORD_CHANGE_ALLOWED_PREFIXES = ("/assets/", "/files/")


class _PasswordChangeRedirect(HTTPException):
	"""HTTP 302 redirect raised from auth_hooks without triggering a 500 error."""

	def get_response(self, environ=None):
		return werkzeug_redirect("/tenant", code=302)


def enforce_password_change_gate() -> None:
	"""Block dashboard and protected API access while a mandatory password change is pending."""
	session = getattr(frappe, "session", None)
	user = getattr(session, "user", None)
	if not user or user in PROTECTED_USERS:
		return

	if not is_password_change_required(user):
		return

	# Never lock out Super Admin accounts (matches resolve_role_mode precedence).
	roles = set(frappe.get_roles(user))
	if ROLE_SUPER_ADMIN in roles or ("System Manager" in roles and not roles.intersection(TENANT_ADMIN_ROLES)):
		return

	request = getattr(getattr(frappe, "local", None), "request", None)
	if request is None:
		return

	path = request.path or "/"
	cmd = (getattr(frappe, "form_dict", None) or {}).get("cmd")

	if path in _PASSWORD_CHANGE_ALLOWED_PATHS or path.startswith(_PASSWORD_CHANGE_ALLOWED_PREFIXES):
		return

	if path.startswith("/api/method/"):
		method_name = path[len("/api/method/"):].strip("/")
		if method_name in _PASSWORD_CHANGE_ALLOWED_METHODS:
			return
		frappe.throw(
			"You must set a new password before accessing this resource.",
			PasswordChangeRequiredError,
		)

	if cmd:
		if str(cmd).strip() in _PASSWORD_CHANGE_ALLOWED_METHODS:
			return
		frappe.throw(
			"You must set a new password before accessing this resource.",
			PasswordChangeRequiredError,
		)

	if path.startswith("/api/") or path.startswith("/private/files/") or path.startswith("/backups"):
		frappe.throw(
			"You must set a new password before accessing this resource.",
			PasswordChangeRequiredError,
		)

	if request.method in ("GET", "HEAD"):
		raise _PasswordChangeRedirect()

	frappe.throw(
		"You must set a new password before accessing this resource.",
		PasswordChangeRequiredError,
	)


def get_branding_snapshot() -> dict:
	"""Return safe branding and tenant identity fields from Netryx Tenant Profile."""
	defaults = {
		"business_name": "Netryx Workspace",
		"legal_name": "",
		"industry": "Enterprise",
		"logo": "",
		"favicon": "",
		"primary_color": "#FD7004",
		"secondary_color": "#171717",
	}

	if frappe.db.exists("DocType", PROFILE_DOCTYPE):
		profile = frappe.db.get_singles_dict(PROFILE_DOCTYPE)
		return {
			"business_name": profile.get("business_name") or defaults["business_name"],
			"legal_name": profile.get("legal_name") or "",
			"industry": profile.get("industry") or defaults["industry"],
			"logo": profile.get("logo") or "",
			"favicon": profile.get("favicon") or "",
			"primary_color": profile.get("primary_color") or defaults["primary_color"],
			"secondary_color": profile.get("secondary_color") or defaults["secondary_color"],
		}

	if frappe.db.exists("DocType", "Company"):
		default_company = frappe.db.get_single_value("Global Defaults", "default_company")
		if default_company:
			defaults["business_name"] = default_company

	return defaults


def build_session_context() -> dict:
	"""Build authoritative server-derived session context for /netryx and /tenant."""
	ctx = require_authenticated_tenant_user(allow_password_change_pending=True)
	account = ctx["account"]
	role_mode = ctx["role_mode"]
	must_change_password = bool(ctx.get("must_change_password"))
	branding = get_branding_snapshot()

	full_name = (
		account.get("full_name")
		or " ".join(filter(None, [account.get("first_name"), account.get("last_name")]))
		or ctx["user"]
	)

	csrf_token = ""
	if getattr(frappe.local, "session", None) and getattr(frappe.local.session, "data", None):
		csrf_token = get_csrf_token() or ""

	if must_change_password:
		return {
			"user": ctx["user"],
			"full_name": full_name,
			"email": account.get("email") or ctx["user"],
			"user_image": account.get("user_image") or "",
			"role_mode": role_mode,
			"role_label": ctx["role_label"],
			"roles": ctx["roles"],
			"can_switch_role": False,
			"home_route": "/tenant",
			"csrf_token": csrf_token,
			"must_change_password": True,
			"assigned_modules": [],
			"allowed_pages": [],
			"is_sales_role": False,
			"available_erp_doctypes": {
				"quotation": False,
				"sales_order": False,
				"purchase_order": False,
				"finance": False,
			},
			"tenant": {
				"site": frappe.local.site,
				"name": branding["business_name"],
				"sector": branding["industry"],
				"plan": "",
				"status": "",
			},
			"branding": branding,
			"unread_notifications": 0,
			"logout_endpoint": "/api/method/logout",
		}

	entitlement = get_entitlement_snapshot()
	assigned_modules = get_user_assigned_modules(ctx["user"], ctx=ctx, entitlement=entitlement)
	allowed_pages = get_allowed_pages_for_user(assigned_modules, role_mode)
	sales_flag = is_sales_role(ctx.get("roles"))
	sales_permissions = (
		get_effective_doctype_permissions("Netryx Customer", ctx=ctx)
		if (role_mode in ("admin", "super") or sales_flag or "Sales" in assigned_modules)
		else {"read": 0, "write": 0, "create": 0, "delete": 0, "export": 0, "print": 0, "report": 0, "if_owner": 0}
	)
	available_erp_doctypes = {
		"quotation": bool(frappe.db.exists("DocType", "Quotation")),
		"sales_order": bool(frappe.db.exists("DocType", "Sales Order")),
		"purchase_order": bool(frappe.db.exists("DocType", "Purchase Order")),
		"finance": False,
	}

	return {
		"user": ctx["user"],
		"full_name": full_name,
		"email": account.get("email") or ctx["user"],
		"user_image": account.get("user_image") or "",
		"role_mode": role_mode,
		"role_label": ctx["role_label"],
		"roles": ctx["roles"],
		"can_switch_role": role_mode == "super",
		"home_route": "/netryx" if role_mode == "super" else "/tenant",
		"csrf_token": csrf_token,
		"must_change_password": False,
		"assigned_modules": assigned_modules,
		"allowed_pages": allowed_pages,
		"is_sales_role": sales_flag,
		"sales_permissions": sales_permissions,
		"available_erp_doctypes": available_erp_doctypes,
		"tenant": {
			"site": frappe.local.site,
			"name": branding["business_name"],
			"sector": branding["industry"],
			"plan": entitlement["plan"],
			"status": entitlement["status"],
		},
		"branding": branding,
		"unread_notifications": (
			frappe.db.count("Notification Log", {"for_user": ctx["user"], "read": 0})
			if frappe.db.table_exists("Notification Log")
			else 0
		),
		"logout_endpoint": "/api/method/logout",
	}


@frappe.whitelist(methods=["GET"])
def get_session_context() -> dict:
	"""Return the current authenticated user's session and role context."""
	return build_session_context()
