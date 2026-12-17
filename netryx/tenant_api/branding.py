"""Tenant Branding & Appearance APIs with validated file uploads."""

import os
import re

import frappe
from frappe import _

from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.auth import get_branding_snapshot
from netryx.tenant_api.guards import PROFILE_DOCTYPE, require_tenant_admin

HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
ALLOWED_LOGO_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_FAVICON_EXTS = {".png", ".ico"}
MAX_BRANDING_BYTES = 2 * 1024 * 1024


def _is_safe_asset_url(url: str) -> bool:
	if not url:
		return True
	return url.startswith("/files/") or url.startswith("/assets/")


@frappe.whitelist(methods=["GET"])
def get_branding() -> dict:
	"""Return current tenant branding settings."""
	require_tenant_admin()
	return get_branding_snapshot()


@frappe.whitelist(methods=["POST"])
def save_branding(
	business_name: str | None = None,
	logo: str | None = None,
	favicon: str | None = None,
	primary_color: str | None = None,
	secondary_color: str | None = None,
) -> dict:
	"""Update tenant organization name, theme colors, and logo/favicon paths."""
	require_tenant_admin()

	if not frappe.db.exists("DocType", PROFILE_DOCTYPE):
		frappe.throw(_("Tenant Profile DocType is not migrated yet. Run bench migrate."))

	doc = frappe.get_single(PROFILE_DOCTYPE)

	if business_name is not None:
		clean_name = business_name.strip()
		if not clean_name:
			frappe.throw(_("Organization name is required."))
		doc.business_name = clean_name
	elif not doc.business_name:
		doc.business_name = "Netryx Workspace"

	if logo is not None:
		clean_logo = logo.strip()
		if not _is_safe_asset_url(clean_logo):
			frappe.throw(_("Invalid logo file path."))
		doc.logo = clean_logo

	if favicon is not None:
		clean_fav = favicon.strip()
		if not _is_safe_asset_url(clean_fav):
			frappe.throw(_("Invalid favicon file path."))
		doc.favicon = clean_fav

	if primary_color is not None:
		clean_pri = primary_color.strip()
		if not HEX_COLOR_RE.match(clean_pri):
			frappe.throw(_("Primary color must be a valid hex code like #FD7004."))
		doc.primary_color = clean_pri

	if secondary_color is not None:
		clean_sec = secondary_color.strip()
		if not HEX_COLOR_RE.match(clean_sec):
			frappe.throw(_("Secondary color must be a valid hex code like #171717."))
		doc.secondary_color = clean_sec

	doc.save(ignore_permissions=True)
	record_admin_audit(
		"Branding",
		"Branding Updated",
		f"Updated workspace branding for '{doc.business_name}'",
	)
	frappe.db.commit()

	return get_branding_snapshot()


@frappe.whitelist(methods=["POST"])
def upload_branding_asset(kind: str = "logo") -> dict:
	"""Upload and attach a validated logo or favicon image to Netryx Tenant Profile."""
	require_tenant_admin()

	if not frappe.db.exists("DocType", PROFILE_DOCTYPE):
		frappe.throw(_("Tenant Profile DocType is not migrated yet. Run bench migrate."))

	kind = (kind or "logo").strip().lower()
	if kind not in ("logo", "favicon"):
		frappe.throw(_("Asset kind must be 'logo' or 'favicon'."))

	files = frappe.request.files
	if not files or "file" not in files:
		frappe.throw(_("Please select an image file to upload."))

	uploaded = files["file"]
	filename = (uploaded.filename or "").strip()
	ext = os.path.splitext(filename)[1].lower()
	allowed_exts = ALLOWED_LOGO_EXTS if kind == "logo" else ALLOWED_FAVICON_EXTS

	if ext not in allowed_exts:
		frappe.throw(
			_("Unsupported file format ({0}). Allowed: {1}").format(ext or "unknown", ", ".join(sorted(allowed_exts)))
		)

	content = uploaded.stream.read()
	if not content:
		frappe.throw(_("Uploaded file is empty."))
	if len(content) > MAX_BRANDING_BYTES:
		frappe.throw(_("Branding image must be 2 MB or smaller."))

	file_doc = frappe.get_doc({
		"doctype": "File",
		"file_name": filename,
		"attached_to_doctype": PROFILE_DOCTYPE,
		"attached_to_name": PROFILE_DOCTYPE,
		"attached_to_field": kind,
		"is_private": 0,
		"content": content,
	})
	file_doc.save(ignore_permissions=True)

	profile_doc = frappe.get_single(PROFILE_DOCTYPE)
	if not profile_doc.business_name:
		profile_doc.business_name = "Netryx Workspace"
	profile_doc.set(kind, file_doc.file_url)
	profile_doc.save(ignore_permissions=True)
	record_admin_audit(
		"Branding",
		"Branding Asset Uploaded",
		f"Uploaded {kind} asset ({filename})",
	)
	frappe.db.commit()

	return {
		"file_url": file_doc.file_url,
		"branding": get_branding_snapshot(),
	}
