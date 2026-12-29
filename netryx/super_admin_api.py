import frappe
import base64
import re
from typing import Any
from frappe import _

from frappe.utils import cint

def _check_tenant_admin():
    user = frappe.session.user

    if not user or user == "Guest":
        frappe.throw(_("Login required."), frappe.PermissionError)

    if "System Manager" not in frappe.get_roles(user):
        frappe.throw(
            _("System Manager permission is required."),
            frappe.PermissionError
        )



def _save_tenant_brand_image(value, tenant, field):
    if not value:
        return ""

    # Keep an existing Frappe file URL unchanged.
    if isinstance(value, str) and value.startswith("/files/"):
        return value

    match = re.match(
        r"^data:(image/(?:png|jpeg|x-icon|vnd.microsoft.icon));base64,(.+)$",
        value,
        re.DOTALL
    )
    if not match:
        frappe.throw(_("Invalid logo or favicon image format."))

    mime_type, encoded = match.groups()

    try:
        content = base64.b64decode(encoded, validate=True)
    except Exception:
        frappe.throw(_("Invalid image data."))

    if len(content) > 4 * 1024 * 1024:
        frappe.throw(_("Brand images must be smaller than 4 MB."))

    extension = {
        "image/png": "png",
        "image/jpeg": "jpg",
        "image/x-icon": "ico",
        "image/vnd.microsoft.icon": "ico"
    }[mime_type]

    file_doc = frappe.utils.file_manager.save_file(
        f"{tenant.name}-{field}.{extension}",
        content,
        "Netryx Tenant",
        tenant.name,
        is_private=0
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
    _check_tenant_admin()

    plans = frappe.get_all(
        "Netryx Plan",
        fields=[
            "name",
            "plan_name",
            "plan_code",
            "description",
            "user_limit",
            "storage_limit_gb",
            "sector_limit",
            "allow_chat",
            "allow_custom_branding",
            "enabled",
            "custom_pricing",
            "monthly_price",
            "quarterly_price",
            "half_yearly_price",
            "yearly_price"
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
        "start_date": tenant.start_date,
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
    _check_tenant_admin()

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
        "start_date",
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


@frappe.whitelist(methods=["GET"])
def list_tenants(status: str | None = None, search: str | None = None, limit_start: int = 0, limit_page_length: int = 20):
    _check_tenant_admin()

    filters = {}

    if status:
        filters["status"] = status

    limit_start = max(cint(limit_start), 0)
    limit_page_length = min(max(cint(limit_page_length), 1), 100)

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

    records = frappe.get_all(
        "Netryx Tenant",
        filters=filters,
        or_filters=[
            {"tenant_name": ["like", f"%{search}%"]},
            {"subdomain": ["like", f"%{search}%"]}
        ] if search else None,
        fields=fields,
        order_by="creation desc",
        start=limit_start,
        page_length=limit_page_length
    )

    for record in records:
        tenant = frappe.get_doc("Netryx Tenant", record["name"])
        record["sectors"] = [
            {
                "sector_name": row.sector_name,
                "enabled": row.enabled
            }
            for row in tenant.sectors
        ]

    return _response(records, _("Tenants retrieved successfully."))


@frappe.whitelist(methods=["GET"])
def get_tenant(name: str):
    _check_tenant_admin()

    if not name:
        frappe.throw(_("Tenant ID is required."))

    tenant = frappe.get_doc("Netryx Tenant", name)

    return _response(
        _get_tenant_data(tenant),
        _("Tenant details retrieved successfully.")
    )


@frappe.whitelist(methods=["POST"])
def update_tenant(name: str, payload: Any):
    _check_tenant_admin()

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
        "start_date",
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
    _check_tenant_admin()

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
    _check_tenant_admin()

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

    if value == current and value.startswith("/files/"):
        return value

    match = re.match(
        r"^data:(image/(?:png|jpeg|x-icon|vnd.microsoft.icon));base64,(.+)$",
        value,
        re.DOTALL
    )
    if not match:
        frappe.throw(_("Invalid logo or favicon image format."))

    mime_type, encoded = match.groups()

    try:
        content = base64.b64decode(encoded, validate=True)
    except Exception:
        frappe.throw(_("Invalid image data."))

    if len(content) > 4 * 1024 * 1024:
        frappe.throw(_("Brand images must be smaller than 4 MB."))

    extension = {
        "image/png": "png",
        "image/jpeg": "jpg",
        "image/x-icon": "ico",
        "image/vnd.microsoft.icon": "ico"
    }[mime_type]

    file_doc = frappe.utils.file_manager.save_file(
        f"netryx-platform-{field}.{extension}",
        content,
        "Netryx Platform Settings",
        "Netryx Platform Settings",
        is_private=0
    )
    return file_doc.file_url


@frappe.whitelist(methods=["GET"])
def get_platform_settings():
    _check_tenant_admin()

    doc = frappe.get_single("Netryx Platform Settings")
    fields = list(PLATFORM_SETTINGS_FIELDS) + ["logo", "favicon"]

    return _response(
        {field: doc.get(field) for field in fields},
        _("Platform settings loaded successfully.")
    )


@frappe.whitelist(methods=["POST"])
def save_platform_settings(settings: dict | str):
    _check_tenant_admin()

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
def create_plan(payload):
    _check_tenant_admin()

    if isinstance(payload, str):
        payload = frappe.parse_json(payload)

    allowed = {
        "plan_name",
        "plan_code",
        "description",
        "user_limit",
        "storage_limit_gb",
        "sector_limit",
        "allow_chat",
        "allow_custom_branding",
        "enabled",
        "custom_pricing",
        "monthly_price",
        "quarterly_price",
        "half_yearly_price",
        "yearly_price"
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
def update_plan(name, payload):
    _check_tenant_admin()

    if not name:
        frappe.throw(_("Plan ID is required."))

    if isinstance(payload, str):
        payload = frappe.parse_json(payload)

    allowed = {
        "plan_code",
        "description",
        "user_limit",
        "storage_limit_gb",
        "sector_limit",
        "allow_chat",
        "allow_custom_branding",
        "enabled",
        "custom_pricing",
        "monthly_price",
        "quarterly_price",
        "half_yearly_price",
        "yearly_price"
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
def delete_plan(name):
    _check_tenant_admin()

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


@frappe.whitelist()
def list_support_requests():
    _check_tenant_admin()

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
        request["tenant_name"] = frappe.db.get_value(
            "Netryx Tenant", request.tenant, "tenant_name"
        ) if request.tenant else ""

    return requests


@frappe.whitelist()
def update_support_request(name, status=None, admin_reply=None):
    _check_tenant_admin()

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



# ==========================================================
# NETRYX SUPPORT REQUESTS - ACTIVE API IMPLEMENTATION
# ==========================================================

@frappe.whitelist()
def list_support_requests():
    _check_tenant_admin()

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


@frappe.whitelist()
def update_support_request(name, status=None, admin_reply=None):
    _check_tenant_admin()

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



# ==========================================================
# NETRYX SUPPORT REQUESTS - ACTIVE API IMPLEMENTATION
# ==========================================================

@frappe.whitelist()
def list_support_requests():
    _check_tenant_admin()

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


@frappe.whitelist()
def update_support_request(name, status=None, admin_reply=None):
    _check_tenant_admin()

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
