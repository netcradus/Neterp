import frappe
import base64
import binascii
import re
from typing import Any
from frappe import _

from frappe.utils import cint

from netryx.tenant_api.branding import (
    MAX_BRANDING_BYTES,
    _is_safe_asset_url,
    _validate_image_content,
)
from netryx.tenant_api.guards import require_super_admin

_BRAND_DATA_URL_RE = re.compile(
    r"\Adata:(image/(?:png|jpeg|webp|x-icon|vnd\.microsoft\.icon));base64,([A-Za-z0-9+/=]+)\Z",
)
_BRAND_MIME_TO_EXT = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "image/x-icon": ".ico",
    "image/vnd.microsoft.icon": ".ico",
}
_MAX_BRANDING_B64_LEN = ((MAX_BRANDING_BYTES + 2) // 3) * 4


def _brand_kind(field: str) -> str:
    return "favicon" if field == "favicon" else "logo"


def _decode_and_sanitize_brand_image(value: str, field: str) -> tuple[bytes, str]:
    kind = _brand_kind(field)
    match = _BRAND_DATA_URL_RE.match(value)
    if not match:
        frappe.throw(_("Invalid logo or favicon image format."), frappe.ValidationError)

    mime_type, encoded = match.groups()
    compact = "".join(encoded.split())
    if not compact:
        frappe.throw(_("Invalid image data."), frappe.ValidationError)
    if len(compact) > _MAX_BRANDING_B64_LEN:
        frappe.throw(_("Brand images must be 2 MB or smaller."), frappe.ValidationError)

    try:
        content = base64.b64decode(compact, validate=True)
    except (binascii.Error, ValueError):
        frappe.throw(_("Invalid image data."), frappe.ValidationError)

    if not content:
        frappe.throw(_("Uploaded image is empty."), frappe.ValidationError)
    if len(content) > MAX_BRANDING_BYTES:
        frappe.throw(_("Brand images must be 2 MB or smaller."), frappe.ValidationError)

    ext = _BRAND_MIME_TO_EXT[mime_type]
    sanitized = _validate_image_content(content, ext, mime_type, kind)
    return sanitized, ext.lstrip(".")


def _save_tenant_brand_image(value, tenant, field):
    if not value:
        return ""
    if not isinstance(value, str):
        frappe.throw(_("Invalid logo or favicon image format."), frappe.ValidationError)

    kind = _brand_kind(field)
    clean_value = value.strip()
    if clean_value.startswith("/files/"):
        if not _is_safe_asset_url(clean_value, kind=kind):
            frappe.throw(_("Invalid logo or favicon file path."), frappe.ValidationError)
        return clean_value

    sanitized, extension = _decode_and_sanitize_brand_image(clean_value, field)

    # Persist ONLY the freshly Pillow-re-encoded bytes, never the raw payload.
    file_doc = frappe.utils.file_manager.save_file(
        f"{tenant.name}-{field}.{extension}",
        sanitized,
        "Netryx Tenant",
        tenant.name,
        is_private=0,
    )

    return file_doc.file_url


def _response(data=None, message="Success"):
    return {
        "success": True,
        "message": message,
        "data": data
    }


@frappe.whitelist(methods=["GET"])
def list_plans():
    require_super_admin()

    plans = frappe.get_all(
        "Netryx Plan",
        fields=[
            "name",
            "plan_name",
            "plan_code",
            "description",
            "subscription_plan",
            "user_limit",
            "storage_limit_gb",
            "sector_limit",
            "allow_chat",
            "allow_custom_branding",
            "enabled"
        ],
        order_by="creation desc"
    )

    return _response(plans, "Plans loaded successfully.")

def _validate_sector_rows(sectors):
    if not isinstance(sectors, list):
        frappe.throw(_("Sectors must be a list."))

    validated = []

    for sector in sectors:
        if not isinstance(sector, dict):
            frappe.throw(_("Each sector must be an object."))

        unsupported = set(sector) - {"sector_name", "enabled"}
        if unsupported:
            frappe.throw(
                _("Unsupported sector fields: {0}").format(
                    ", ".join(sorted(unsupported))
                )
            )

        sector_name = sector.get("sector_name")

        if not isinstance(sector_name, str) or not sector_name.strip():
            frappe.throw(_("Sector name is required."))

        enabled = sector.get("enabled", 1)

        valid_enabled = (
            isinstance(enabled, bool)
            or (type(enabled) is int and enabled in (0, 1))
            or (isinstance(enabled, str) and enabled in ("0", "1"))
        )

        if not valid_enabled:
            frappe.throw(_("Sector enabled value must be 0 or 1."))

        validated.append({
            "sector_name": sector_name.strip(),
            "enabled": int(enabled)
        })

    return validated


def _get_tenant_data(tenant):
    return {
        "name": tenant.name,
        "tenant_name": tenant.tenant_name,
        "subdomain": tenant.subdomain,
        "customer": tenant.customer,
        "administrator": tenant.administrator,
        "admin_name": tenant.admin_name,
        "admin_email": tenant.admin_email,
        "plan": tenant.plan,
        "subscription": tenant.subscription,
        "user_limit": tenant.user_limit,
        "active_users": tenant.active_users,
        "storage_limit_gb": tenant.storage_limit_gb,
        "used_storage_gb": tenant.used_storage_gb,
        "expiry_date": tenant.expiry_date,
        "status": tenant.status,
        "company_logo": tenant.company_logo,
        "favicon": tenant.favicon,
        "sectors": [
            {
                "sector_name": row.sector_name,
                "enabled": row.enabled
            }
            for row in tenant.sectors
        ]
    }


@frappe.whitelist(methods=["POST"])
def create_tenant(payload: Any):
    require_super_admin()

    if isinstance(payload, str):
        payload = frappe.parse_json(payload)

    if not isinstance(payload, dict):
        frappe.throw(_("Tenant data must be a JSON object."))

    allowed_fields = {
        "tenant_name",
        "subdomain",
        "customer",
        "administrator",
        "admin_name",
        "admin_email",
        "plan",
        "subscription",
        "user_limit",
        "active_users",
        "storage_limit_gb",
        "used_storage_gb",
        "expiry_date",
        "status",
        "sectors",
        "company_logo",
        "favicon"
    }

    unknown_fields = set(payload) - allowed_fields
    if unknown_fields:
        frappe.throw(
            _("Unsupported fields: {0}").format(", ".join(sorted(unknown_fields)))
        )

    data = dict(payload)
    sectors = data.pop("sectors", [])

    sectors = _validate_sector_rows(sectors)

    tenant = frappe.get_doc({
        "doctype": "Netryx Tenant",
        **data
    })

    for sector in sectors:
        tenant.append("sectors", sector)

    tenant.insert()

    for field in ("company_logo", "favicon"):
        if field in payload:
            tenant.set(
                field,
                _save_tenant_brand_image(payload[field], tenant, field)
            )

    if "company_logo" in payload or "favicon" in payload:
        tenant.save()

    return _response(
        _get_tenant_data(tenant),
        _("Tenant created successfully.")
    )


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _parse_bounded_int(value: object, default: int, label: str, minimum: int, maximum: int) -> int:
    if value in (None, ""):
        return default
    if isinstance(value, (bool, float)):
        frappe.throw(_("{0} must be a whole number.").format(label), frappe.ValidationError)
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return default
        try:
            parsed = int(stripped)
        except ValueError:
            frappe.throw(_("{0} must be a whole number.").format(label), frappe.ValidationError)
    elif isinstance(value, int):
        parsed = value
    else:
        frappe.throw(_("{0} must be a whole number.").format(label), frappe.ValidationError)
    return max(minimum, min(parsed, maximum))


@frappe.whitelist(methods=["GET"])
def list_tenants(status: str | None = None, search: str | None = None, limit_start: int = 0, limit_page_length: int = 20):
    require_super_admin()

    filters = {}

    if status is not None and status != "":
        if not isinstance(status, str):
            frappe.throw(_("Status filter must be plain text."), frappe.ValidationError)
        clean_status = status.strip()
        if clean_status:
            allowed_statuses = {"Pending", "Active", "Suspended", "Expired"}
            if clean_status not in allowed_statuses:
                frappe.throw(_("Invalid tenant status."), frappe.ValidationError)
            filters["status"] = clean_status

    clean_search = ""
    if search is not None:
        if not isinstance(search, str):
            frappe.throw(_("Search filter must be plain text."), frappe.ValidationError)
        clean_search = search.strip()[:100]

    limit_start = _parse_bounded_int(limit_start, 0, "limit_start", 0, 1_000_000)
    limit_page_length = _parse_bounded_int(limit_page_length, 20, "limit_page_length", 1, 100)

    fields = [
        "name",
        "tenant_name",
        "subdomain",
        "plan",
        "admin_name",
        "admin_email",
        "user_limit",
        "active_users",
        "storage_limit_gb",
        "used_storage_gb",
        "expiry_date",
        "status",
        "creation"
    ]

    or_filters = None
    if clean_search:
        pattern = f"%{_escape_like(clean_search)}%"
        or_filters = [
            {"tenant_name": ["like", pattern]},
            {"subdomain": ["like", pattern]},
        ]

    records = frappe.get_all(
        "Netryx Tenant",
        filters=filters,
        or_filters=or_filters,
        fields=fields,
        order_by="creation desc",
        start=limit_start,
        page_length=limit_page_length
    )

    tenant_names = [record["name"] for record in records if record.get("name")]
    sectors_by_parent: dict[str, list[dict]] = {}
    if tenant_names and frappe.db.table_exists("Netryx Tenant Sector"):
        sector_rows = frappe.get_all(
            "Netryx Tenant Sector",
            filters={"parenttype": "Netryx Tenant", "parent": ["in", tenant_names]},
            fields=["parent", "sector_name", "enabled"],
            order_by="idx asc",
        )
        for row in sector_rows:
            sectors_by_parent.setdefault(row.parent, []).append({
                "sector_name": row.sector_name,
                "enabled": row.enabled,
            })

    for record in records:
        record["sectors"] = sectors_by_parent.get(record["name"], [])

    return _response(records, _("Tenants retrieved successfully."))


@frappe.whitelist(methods=["GET"])
def get_tenant(name: str):
    require_super_admin()

    if not name:
        frappe.throw(_("Tenant ID is required."))

    tenant = frappe.get_doc("Netryx Tenant", name)

    return _response(
        _get_tenant_data(tenant),
        _("Tenant details retrieved successfully.")
    )


@frappe.whitelist(methods=["POST"])
def update_tenant(name: str, payload: Any):
    require_super_admin()

    if not name:
        frappe.throw(_("Tenant ID is required."))

    if isinstance(payload, str):
        payload = frappe.parse_json(payload)

    if not isinstance(payload, dict):
        frappe.throw(_("Tenant data must be a JSON object."))

    allowed_fields = {
        "tenant_name",
        "subdomain",
        "customer",
        "administrator",
        "admin_name",
        "admin_email",
        "plan",
        "subscription",
        "user_limit",
        "active_users",
        "storage_limit_gb",
        "used_storage_gb",
        "expiry_date",
        "sectors",
        "company_logo",
        "favicon"
    }

    unknown_fields = set(payload) - allowed_fields
    if unknown_fields:
        frappe.throw(
            _("Unsupported fields: {0}").format(", ".join(sorted(unknown_fields)))
        )

    tenant = frappe.get_doc("Netryx Tenant", name)

    sectors = payload.get("sectors")
    for field, value in payload.items():
        if field not in ("sectors", "company_logo", "favicon"):
            tenant.set(field, value)

    for field in ("company_logo", "favicon"):
        if field in payload:
            tenant.set(
                field,
                _save_tenant_brand_image(payload[field], tenant, field)
            )

    if sectors is not None:
        sectors = _validate_sector_rows(sectors)

        tenant.set("sectors", [])

        for sector in sectors:
            tenant.append("sectors", sector)

    tenant.save()

    return _response(
        _get_tenant_data(tenant),
        _("Tenant updated successfully.")
    )


@frappe.whitelist(methods=["POST"])
def change_tenant_status(name: str, status: str):
    require_super_admin()

    allowed_statuses = {"Pending", "Active", "Suspended", "Expired"}

    if status not in allowed_statuses:
        frappe.throw(_("Invalid tenant status."))

    tenant = frappe.get_doc("Netryx Tenant", name)
    tenant.status = status
    tenant.save()

    return _response(
        _get_tenant_data(tenant),
        _("Tenant status changed successfully.")
    )


@frappe.whitelist(methods=["POST"])
def activate_tenant(name: str):
    return change_tenant_status(name, "Active")


@frappe.whitelist(methods=["POST"])
def suspend_tenant(name: str):
    return change_tenant_status(name, "Suspended")


def _get_current_tenant():
    user = frappe.session.user

    if not user or user == "Guest":
        frappe.throw(_("Login required."), frappe.PermissionError)

    tenants = frappe.get_all(
        "Netryx Tenant",
        filters={"administrator": user},
        fields=["name", "status"],
        limit_page_length=2
    )

    if len(tenants) != 1:
        frappe.throw(
            _("Your account must be linked to exactly one tenant."),
            frappe.PermissionError
        )

    if tenants[0].status != "Active":
        frappe.throw(
            _("Your tenant account is not active."),
            frappe.PermissionError
        )

    return frappe.get_doc("Netryx Tenant", tenants[0].name)


@frappe.whitelist(methods=["GET"])
def get_my_tenant():
    tenant = _get_current_tenant()

    return _response({
        "name": tenant.name,
        "tenant_name": tenant.tenant_name,
        "subdomain": tenant.subdomain,
        "admin_name": tenant.admin_name,
        "admin_email": tenant.admin_email,
        "plan": tenant.plan,
        "expiry_date": tenant.expiry_date,
        "status": tenant.status,
        "sectors": [
            {
                "sector_name": row.sector_name,
                "enabled": row.enabled
            }
            for row in tenant.sectors
        ]
    }, _("Your tenant details retrieved successfully."))


@frappe.whitelist(methods=["POST"])
def delete_tenant(name: str):
    """Delete a tenant record from the central Netryx site."""
    require_super_admin()

    if not name:
        frappe.throw(_("Tenant ID is required."))

    if not frappe.db.exists("Netryx Tenant", name):
        frappe.throw(_("Tenant not found."))

    frappe.delete_doc(
        "Netryx Tenant",
        name,
        ignore_permissions=False
    )

    return _response(
        {"name": name},
        _("Tenant record deleted successfully.")
    )


PLATFORM_SETTINGS_FIELDS = (
    "platform_name", "display_name", "legal_name", "email", "phone",
    "website", "address", "description", "primary_color", "secondary_color",
    "theme", "login_branding", "white_label", "currency", "timezone",
    "date_format", "time_format", "email_alerts", "system_alerts",
    "security_alerts", "maintenance_mode", "session_timeout",
    "password_expiry"
)


def _save_platform_brand_image(value: str, field: str, current: str) -> str:
    if not value:
        return ""
    if not isinstance(value, str):
        frappe.throw(_("Invalid logo or favicon image format."), frappe.ValidationError)

    kind = _brand_kind(field)
    clean_value = value.strip()
    if clean_value.startswith("/files/"):
        if clean_value != current or not _is_safe_asset_url(clean_value, kind=kind):
            frappe.throw(_("Invalid logo or favicon file path."), frappe.ValidationError)
        return clean_value

    sanitized, extension = _decode_and_sanitize_brand_image(clean_value, field)

    # Persist ONLY the freshly Pillow-re-encoded bytes, never the raw payload.
    file_doc = frappe.utils.file_manager.save_file(
        f"netryx-platform-{field}.{extension}",
        sanitized,
        "Netryx Platform Settings",
        "Netryx Platform Settings",
        is_private=0,
    )
    return file_doc.file_url


@frappe.whitelist(methods=["GET"])
def get_platform_settings():
    require_super_admin()

    doc = frappe.get_single("Netryx Platform Settings")
    fields = list(PLATFORM_SETTINGS_FIELDS) + ["logo", "favicon"]

    return _response(
        {field: doc.get(field) for field in fields},
        _("Platform settings loaded successfully.")
    )


@frappe.whitelist(methods=["POST"])
def save_platform_settings(settings: dict | str):
    require_super_admin()

    if isinstance(settings, str):
        settings = frappe.parse_json(settings)

    if not isinstance(settings, dict):
        frappe.throw(_("Invalid platform settings data."))

    doc = frappe.get_single("Netryx Platform Settings")

    for field in PLATFORM_SETTINGS_FIELDS:
        if field in settings:
            value = settings[field]
            if field in ("email_alerts", "system_alerts", "security_alerts"):
                value = cint(value)
            doc.set(field, value)

    for field in ("logo", "favicon"):
        if field in settings:
            doc.set(
                field,
                _save_platform_brand_image(
                    settings[field],
                    field,
                    doc.get(field) or ""
                )
            )

    if not doc.platform_name:
        frappe.throw(_("Platform name is required."))

    doc.save(ignore_permissions=True)

    return _response(
        {field: doc.get(field) for field in list(PLATFORM_SETTINGS_FIELDS) + ["logo", "favicon"]},
        _("Platform settings saved successfully.")
    )

@frappe.whitelist(methods=["POST"])
def create_plan(payload: Any) -> dict:
    require_super_admin()

    if isinstance(payload, str):
        payload = frappe.parse_json(payload)

    allowed = {
        "plan_name",
        "plan_code",
        "description",
        "subscription_plan",
        "user_limit",
        "storage_limit_gb",
        "sector_limit",
        "allow_chat",
        "allow_custom_branding",
        "enabled"
    }

    if not isinstance(payload, dict):
        frappe.throw(_("Plan data must be an object."))

    unknown = set(payload) - allowed
    if unknown:
        frappe.throw(
            _("Unsupported fields: {0}").format(
                ", ".join(sorted(unknown))
            )
        )

    required = [
        "plan_name",
        "plan_code",
        "user_limit",
        "storage_limit_gb",
        "sector_limit"
    ]

    for field in required:
        if payload.get(field) in (None, ""):
            frappe.throw(
                _("{0} is required.").format(
                    field.replace("_", " ").title()
                )
            )

    doc = frappe.get_doc({
        "doctype": "Netryx Plan",
        **payload
    })

    doc.insert()

    return _response(doc.as_dict(), _("Plan created successfully."))


@frappe.whitelist(methods=["POST"])
def update_plan(name: str, payload: Any) -> dict:
    require_super_admin()

    if not name:
        frappe.throw(_("Plan ID is required."))

    if isinstance(payload, str):
        payload = frappe.parse_json(payload)

    allowed = {
        "plan_code",
        "description",
        "subscription_plan",
        "user_limit",
        "storage_limit_gb",
        "sector_limit",
        "allow_chat",
        "allow_custom_branding",
        "enabled"
    }

    if not isinstance(payload, dict):
        frappe.throw(_("Plan data must be an object."))

    unknown = set(payload) - allowed
    if unknown:
        frappe.throw(
            _("Unsupported fields: {0}").format(
                ", ".join(sorted(unknown))
            )
        )

    doc = frappe.get_doc("Netryx Plan", name)

    for field, value in payload.items():
        doc.set(field, value)

    doc.save()

    return _response(doc.as_dict(), _("Plan updated successfully."))


@frappe.whitelist(methods=["POST"])
def delete_plan(name: str) -> dict:
    require_super_admin()

    if not name:
        frappe.throw(_("Plan ID is required."))

    assigned = frappe.db.count(
        "Netryx Tenant",
        {"plan": name}
    )

    if assigned:
        frappe.throw(
            _("This plan is assigned to a tenant and cannot be deleted.")
        )

    frappe.delete_doc("Netryx Plan", name)

    return _response(
        {"name": name},
        _("Plan deleted successfully.")
    )


# ==========================================================
# NETRYX SUPPORT REQUESTS - ACTIVE API IMPLEMENTATION
# ==========================================================

@frappe.whitelist(methods=["GET"])
def list_support_requests() -> list[dict]:
    require_super_admin()

    if not frappe.db.exists("DocType", "Netryx Support Request"):
        return []

    requests = frappe.get_all(
        "Netryx Support Request",
        fields=[
            "name", "tenant", "subject", "description",
            "priority", "status", "requester_email",
            "admin_reply", "creation", "modified"
        ],
        order_by="creation desc"
    )

    for request in requests:
        request["tenant_name"] = (
            frappe.db.get_value(
                "Netryx Tenant",
                request["tenant"],
                "tenant_name"
            ) if request.get("tenant") else ""
        )

    return requests


@frappe.whitelist(methods=["POST"])
def update_support_request(
    name: str,
    status: str | None = None,
    admin_reply: str | None = None,
) -> dict:
    require_super_admin()

    if not frappe.db.exists("DocType", "Netryx Support Request"):
        frappe.throw(_("Netryx Support Request DocType is not installed."))

    if not frappe.db.exists("Netryx Support Request", name):
        frappe.throw(_("Support request not found."))

    allowed_statuses = ["Open", "In Progress", "Resolved", "Closed"]

    doc = frappe.get_doc("Netryx Support Request", name)

    if status is not None:
        if status not in allowed_statuses:
            frappe.throw(_("Invalid support request status."))
        doc.status = status

    if admin_reply is not None:
        doc.admin_reply = admin_reply

    doc.save(ignore_permissions=True)

    return {
        "success": True,
        "name": doc.name,
        "status": doc.status
    }
