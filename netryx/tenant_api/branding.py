"""Tenant Branding & Appearance APIs with validated file uploads."""

import io
import os
import posixpath
import re
from urllib.parse import unquote

import frappe
from frappe import _
from PIL import Image, UnidentifiedImageError

from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.auth import get_branding_snapshot
from netryx.tenant_api.guards import PROFILE_DOCTYPE, require_active_entitlement, require_tenant_admin

HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
ALLOWED_LOGO_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_FAVICON_EXTS = {".png", ".ico"}
ALLOWED_LOGO_MIMES = {"image/png", "image/jpeg", "image/webp"}
ALLOWED_FAVICON_MIMES = {"image/png", "image/x-icon", "image/vnd.microsoft.icon"}
EXPECTED_FORMATS_BY_EXT = {
	".png": {"PNG"},
	".jpg": {"JPEG"},
	".jpeg": {"JPEG"},
	".webp": {"WEBP"},
	".ico": {"ICO"},
}
EXPECTED_MIMES_BY_EXT = {
	".png": {"image/png"},
	".jpg": {"image/jpeg"},
	".jpeg": {"image/jpeg"},
	".webp": {"image/webp"},
	".ico": {"image/x-icon", "image/vnd.microsoft.icon"},
}
MAX_BRANDING_BYTES = 2 * 1024 * 1024
MAX_IMAGE_PIXELS = 4096 * 4096
_ACTIVE_CONTENT_MARKERS = (b"<svg", b"<?xml", b"<!doctype", b"<html", b"<script", b"javascript:")


def _is_safe_asset_url(url: str, *, kind: str | None = None) -> bool:
	if not url:
		return True
	if any(ch in url for ch in ("\x00", "\\", "?", "#")):
		return False
	if "\r" in url or "\n" in url:
		return False
	decoded = url
	for _ in range(3):
		nxt = unquote(decoded)
		if nxt == decoded:
			break
		decoded = nxt
	if any(ch in decoded for ch in ("\x00", "\\", "?", "#")):
		return False
	if ".." in decoded.split("/") or "//" in decoded:
		return False
	if not (decoded.startswith("/files/") or decoded.startswith("/assets/")):
		return False
	normalized = posixpath.normpath(decoded)
	if normalized != decoded:
		return False
	if not (normalized.startswith("/files/") or normalized.startswith("/assets/")):
		return False
	ext = os.path.splitext(normalized)[1].lower()
	if kind == "logo":
		allowed_exts = ALLOWED_LOGO_EXTS
	elif kind == "favicon":
		allowed_exts = ALLOWED_FAVICON_EXTS
	else:
		allowed_exts = ALLOWED_LOGO_EXTS | ALLOWED_FAVICON_EXTS
	return ext in allowed_exts


def _is_safe_upload_filename(raw_filename: str) -> bool:
	if not raw_filename or "\x00" in raw_filename or "/" in raw_filename or "\\" in raw_filename:
		return False
	if "\r" in raw_filename or "\n" in raw_filename:
		return False
	decoded = raw_filename
	for _ in range(3):
		nxt = unquote(decoded)
		if nxt == decoded:
			break
		decoded = nxt
	if any(ch in decoded for ch in ("\x00", "/", "\\", "\r", "\n")):
		return False
	base = os.path.basename(decoded)
	if not base or base in (".", ".."):
		return False
	if ".." in decoded.split("/") or ".." in decoded.split("\\"):
		return False
	return True


def _matches_image_signature(content: bytes, ext: str) -> bool:
	if ext == ".png":
		return content.startswith(b"\x89PNG\r\n\x1a\n")
	if ext in (".jpg", ".jpeg"):
		return content.startswith(b"\xff\xd8\xff")
	if ext == ".webp":
		return len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"
	if ext == ".ico":
		return len(content) >= 4 and content[:4] == b"\x00\x00\x01\x00"
	return False


def _validate_image_content(content: bytes, ext: str, mimetype: str | None, kind: str) -> bytes:
	"""Validate an uploaded image and return freshly re-encoded clean raster bytes."""
	if not _matches_image_signature(content, ext):
		frappe.throw(
			_("Uploaded file content does not match the expected {0} image format.").format(ext),
			frappe.ValidationError,
		)

	# Scan the full payload (not just the first 512 bytes) to reject embedded markup/polyglots.
	lowered = content.lower()
	if any(marker in lowered for marker in _ACTIVE_CONTENT_MARKERS):
		frappe.throw(_("Uploaded image contains unsupported active/markup content."), frappe.ValidationError)

	clean_mime = (mimetype or "").split(";", 1)[0].strip().lower()
	allowed_kind_mimes = ALLOWED_LOGO_MIMES if kind == "logo" else ALLOWED_FAVICON_MIMES
	expected_ext_mimes = EXPECTED_MIMES_BY_EXT.get(ext, set())
	expected_mimes = allowed_kind_mimes & expected_ext_mimes
	# application/octet-stream is permitted only because magic-byte, active-content,
	# full Pillow decode/format checks, and clean re-encoding all execute for every upload.
	if clean_mime and clean_mime != "application/octet-stream" and clean_mime not in expected_mimes:
		frappe.throw(
			_("Unsupported image MIME type ({0}) for {1}. Allowed: {2}").format(
				clean_mime, ext, ", ".join(sorted(expected_mimes))
			),
			frappe.ValidationError,
		)

	expected_formats = EXPECTED_FORMATS_BY_EXT.get(ext, set())
	try:
		with Image.open(io.BytesIO(content)) as img:
			fmt = (img.format or "").upper()
			if fmt not in expected_formats:
				frappe.throw(
					_("Uploaded image format ({0}) does not match extension {1}.").format(fmt or "unknown", ext),
					frappe.ValidationError,
				)
			if img.width <= 0 or img.height <= 0 or (img.width * img.height) > MAX_IMAGE_PIXELS:
				frappe.throw(_("Uploaded image dimensions are invalid or too large."), frappe.ValidationError)
			img.verify()

		# Reopen and fully decode after verify() (which invalidates the image handle),
		# then copy raw pixels into a brand-new image to strip metadata and trailing payloads.
		with Image.open(io.BytesIO(content)) as img_decode:
			if (img_decode.format or "").upper() != fmt:
				frappe.throw(_("Uploaded image format mismatch."), frappe.ValidationError)
			if img_decode.width <= 0 or img_decode.height <= 0 or (img_decode.width * img_decode.height) > MAX_IMAGE_PIXELS:
				frappe.throw(_("Uploaded image dimensions are invalid or too large."), frappe.ValidationError)
			img_decode.load()

			if fmt == "JPEG":
				target_mode = "RGB" if img_decode.mode not in ("RGB", "L") else img_decode.mode
			elif fmt == "ICO":
				target_mode = "RGBA"
			else:
				target_mode = img_decode.mode if img_decode.mode in ("RGB", "RGBA", "L", "LA") else "RGBA"

			converted = img_decode.convert(target_mode) if img_decode.mode != target_mode else img_decode
			clean_img = Image.new(target_mode, converted.size)
			clean_img.paste(converted)

			out = io.BytesIO()
			if fmt == "ICO":
				ico_w = min(max(clean_img.width, 1), 256)
				ico_h = min(max(clean_img.height, 1), 256)
				if (ico_w, ico_h) != clean_img.size:
					clean_img = clean_img.resize((ico_w, ico_h))
				clean_img.save(out, format="ICO", sizes=[(ico_w, ico_h)])
			else:
				clean_img.save(out, format=fmt)
			sanitized = out.getvalue()
	except frappe.ValidationError:
		raise
	except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
		frappe.throw(_("Uploaded file is not a valid or complete image."), frappe.ValidationError)

	if not sanitized or len(sanitized) > MAX_BRANDING_BYTES:
		frappe.throw(_("Processed branding image is invalid or exceeds 2 MB."), frappe.ValidationError)
	return sanitized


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
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="update branding settings")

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
		if not _is_safe_asset_url(clean_logo, kind="logo"):
			frappe.throw(_("Invalid logo file path."))
		doc.logo = clean_logo

	if favicon is not None:
		clean_fav = favicon.strip()
		if not _is_safe_asset_url(clean_fav, kind="favicon"):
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
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="upload branding assets")

	if not frappe.db.exists("DocType", PROFILE_DOCTYPE):
		frappe.throw(_("Tenant Profile DocType is not migrated yet. Run bench migrate."))

	kind = (kind or "logo").strip().lower()
	if kind not in ("logo", "favicon"):
		frappe.throw(_("Asset kind must be 'logo' or 'favicon'."))

	files = frappe.request.files
	if not files or "file" not in files:
		frappe.throw(_("Please select an image file to upload."))

	uploaded = files["file"]
	raw_filename = (uploaded.filename or "").strip()
	if not _is_safe_upload_filename(raw_filename):
		frappe.throw(_("Invalid image filename."), frappe.ValidationError)
	filename = os.path.basename(raw_filename)
	ext = os.path.splitext(filename)[1].lower()
	allowed_exts = ALLOWED_LOGO_EXTS if kind == "logo" else ALLOWED_FAVICON_EXTS

	if not filename or ext not in allowed_exts:
		frappe.throw(
			_("Unsupported file format ({0}). Allowed: {1}").format(ext or "unknown", ", ".join(sorted(allowed_exts)))
		)

	content = uploaded.stream.read(MAX_BRANDING_BYTES + 1)
	if not content:
		frappe.throw(_("Uploaded file is empty."))
	if len(content) > MAX_BRANDING_BYTES:
		frappe.throw(_("Branding image must be 2 MB or smaller."))

	mimetype = getattr(uploaded, "mimetype", None) or getattr(uploaded, "content_type", None)
	sanitized_content = _validate_image_content(content, ext, mimetype, kind)

	# Logos and favicons are intentionally public (is_private=0) because /login and
	# browser <link rel="icon"> tags fetch them prior to session authentication.
	# Persist ONLY the freshly Pillow-re-encoded bytes, never the raw upload payload.
	file_doc = frappe.get_doc({
		"doctype": "File",
		"file_name": filename,
		"attached_to_doctype": PROFILE_DOCTYPE,
		"attached_to_name": PROFILE_DOCTYPE,
		"attached_to_field": kind,
		"is_private": 0,
		"content": sanitized_content,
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
