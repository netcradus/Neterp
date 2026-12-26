"""Tenant Settings & Organization Profile APIs."""

import frappe
from frappe import _
from frappe.utils import validate_email_address
from frappe.utils.momentjs import get_all_timezones

from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.guards import PROFILE_DOCTYPE, require_active_entitlement, require_tenant_admin

ALLOWED_DATE_FORMATS = (
	"dd-mm-yyyy",
	"dd/mm/yyyy",
	"dd.mm.yyyy",
	"mm-dd-yyyy",
	"mm/dd/yyyy",
	"yyyy-mm-dd",
)
ALLOWED_TIME_FORMATS = ("HH:mm:ss", "HH:mm")


@frappe.whitelist(methods=["GET"])
def get_settings() -> dict:
	"""Return tenant organization profile, contact, address, and localization config."""
	require_tenant_admin()

	profile = (
		frappe.db.get_singles_dict(PROFILE_DOCTYPE)
		if frappe.db.exists("DocType", PROFILE_DOCTYPE)
		else {}
	)
	sys_settings = frappe.db.get_singles_dict("System Settings")

	countries = (
		frappe.get_all("Country", pluck="name", order_by="name asc")
		if frappe.db.table_exists("Country")
		else []
	)
	languages = (
		frappe.get_all(
			"Language",
			filters={"enabled": 1},
			fields=["language_code", "language_name"],
			order_by="language_name asc",
		)
		if frappe.db.table_exists("Language")
		else []
	)

	return {
		"profile": {
			"business_name": profile.get("business_name") or "Netryx Workspace",
			"legal_name": profile.get("legal_name") or "",
			"industry": profile.get("industry") or "",
			"description": profile.get("description") or "",
			"email": profile.get("email") or "",
			"phone": profile.get("phone") or "",
			"website": profile.get("website") or "",
			"address_line1": profile.get("address_line1") or "",
			"address_line2": profile.get("address_line2") or "",
			"city": profile.get("city") or "",
			"state": profile.get("state") or "",
			"pincode": profile.get("pincode") or "",
			"country": profile.get("country") or "",
		},
		"config": {
			"time_zone": sys_settings.get("time_zone") or "UTC",
			"language": sys_settings.get("language") or "en",
			"date_format": sys_settings.get("date_format") or "dd-mm-yyyy",
			"time_format": sys_settings.get("time_format") or "HH:mm:ss",
		},
		"options": {
			"countries": countries,
			"languages": [{"code": lang.language_code, "name": lang.language_name} for lang in languages],
			"timezones": get_all_timezones(),
			"date_formats": list(ALLOWED_DATE_FORMATS),
			"time_formats": list(ALLOWED_TIME_FORMATS),
		},
	}


@frappe.whitelist(methods=["POST"])
def save_settings(profile: dict, config: dict | None = None) -> dict:
	"""Persist tenant profile, contact/address details, and localization settings."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="update tenant settings")

	if not frappe.db.exists("DocType", PROFILE_DOCTYPE):
		frappe.throw(_("Tenant Profile DocType is not migrated yet. Run bench migrate."))

	profile = profile or {}
	config = config or {}

	business_name = (profile.get("business_name") or "").strip()
	if not business_name:
		frappe.throw(_("Business name is required."))

	email = (profile.get("email") or "").strip()
	if email:
		validate_email_address(email, throw=True)

	country = (profile.get("country") or "").strip()
	if country and not frappe.db.exists("Country", country):
		frappe.throw(_("Selected country does not exist."))

	doc = frappe.get_single(PROFILE_DOCTYPE)
	for fieldname in (
		"business_name",
		"legal_name",
		"industry",
		"description",
		"email",
		"phone",
		"website",
		"address_line1",
		"address_line2",
		"city",
		"state",
		"pincode",
		"country",
	):
		val = profile.get(fieldname)
		if val is not None:
			doc.set(fieldname, str(val).strip())

	doc.save(ignore_permissions=True)

	if config:
		sys_doc = frappe.get_single("System Settings")
		if config.get("time_zone"):
			tz = str(config["time_zone"]).strip()
			if tz not in get_all_timezones():
				frappe.throw(_("Invalid time zone."))
			sys_doc.time_zone = tz
		if config.get("language"):
			lang = str(config["language"]).strip()
			if not frappe.db.exists("Language", lang):
				frappe.throw(_("Invalid language code."))
			sys_doc.language = lang
		if config.get("date_format"):
			df = str(config["date_format"]).strip()
			if df not in ALLOWED_DATE_FORMATS:
				frappe.throw(_("Invalid date format."))
			sys_doc.date_format = df
		if config.get("time_format"):
			tf = str(config["time_format"]).strip()
			if tf not in ALLOWED_TIME_FORMATS:
				frappe.throw(_("Invalid time format."))
			sys_doc.time_format = tf
		sys_doc.save(ignore_permissions=True)

	record_admin_audit(
		"Settings",
		"Settings Updated",
		f"Updated tenant settings for '{doc.business_name}'",
	)
	frappe.db.commit()
	return get_settings()
