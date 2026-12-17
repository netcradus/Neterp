import json

import frappe

from netryx.tenant_api.auth import build_session_context


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/netryx"
		raise frappe.Redirect

	boot_context = build_session_context()

	# Tenant Admin and Tenant Staff are strictly routed to the /tenant React dashboard
	# and never served the Super Admin page.
	if boot_context["role_mode"] != "super":
		frappe.local.flags.redirect_location = "/tenant"
		raise frappe.Redirect

	context.netryx_boot_json = (
		json.dumps(boot_context)
		.replace("<", "\\u003c")
		.replace(">", "\\u003e")
		.replace("&", "\\u0026")
	)
	context.no_cache = 1
