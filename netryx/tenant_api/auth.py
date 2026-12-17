"""Session context, branding bootstrap, and role-based routing helpers."""

import frappe
from frappe.sessions import get_csrf_token

from netryx.tenant_api.guards import (
	PROFILE_DOCTYPE,
	get_entitlement_snapshot,
	require_authenticated_tenant_user,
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
	ctx = require_authenticated_tenant_user()
	account = ctx["account"]
	role_mode = ctx["role_mode"]
	branding = get_branding_snapshot()
	entitlement = get_entitlement_snapshot()

	full_name = (
		account.get("full_name")
		or " ".join(filter(None, [account.get("first_name"), account.get("last_name")]))
		or ctx["user"]
	)

	csrf_token = ""
	if getattr(frappe.local, "session", None) and getattr(frappe.local.session, "data", None):
		csrf_token = get_csrf_token() or ""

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
