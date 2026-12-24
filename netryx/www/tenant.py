import json
import os

import frappe

from netryx.tenant_api.auth import build_session_context


def _resolve_vite_assets() -> tuple[str, list[str]]:
	"""Read Vite manifest.json from netryx/public/tenant-admin/.vite/manifest.json."""
	dist_root = frappe.get_app_path("netryx", "public", "tenant-admin")
	manifest_path = os.path.join(dist_root, ".vite", "manifest.json")
	asset_prefix = "/assets/netryx/tenant-admin/"

	if not os.path.isfile(manifest_path):
		return "", []

	with open(manifest_path, encoding="utf-8") as fh:
		manifest = json.load(fh)

	entry = manifest.get("index.html") or next(iter(manifest.values()), {})
	js_file = asset_prefix + entry["file"] if entry.get("file") else ""
	css_files = [asset_prefix + css for css in entry.get("css", [])]
	return js_file, css_files


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/tenant"
		raise frappe.Redirect

	boot_context = build_session_context()

	# Enforce strict separation: Super Admin uses /netryx, Tenant Admin uses /tenant.
	if boot_context["role_mode"] == "super":
		frappe.local.flags.redirect_location = "/netryx"
		raise frappe.Redirect

	entry_js, entry_css = _resolve_vite_assets()
	branding = boot_context.get("branding") or {}

	context.entry_js = entry_js
	context.entry_css = entry_css
	context.page_title = f"{branding.get('business_name') or 'Netryx'} — Tenant Admin"
	context.favicon = branding.get("favicon") or "/assets/netryx/images/netryx-icon-512.png"
	context.netryx_boot_json = (
		json.dumps(boot_context)
		.replace("<", "\\u003c")
		.replace(">", "\\u003e")
		.replace("&", "\\u0026")
	)
	context.no_cache = 1
