import math
import re
import shutil

import frappe
from frappe import _
from frappe.utils import cint, flt, get_site_path

from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.guards import require_super_admin

_STRICT_NON_NEG_INT_RE = re.compile(r"\A[0-9]+\Z")
_STRICT_NON_NEG_NUM_RE = re.compile(r"\A[0-9]+(?:\.[0-9]+)?\Z")


def _parse_non_negative_int(value: object, label: str) -> int:
    if isinstance(value, bool) or value is None:
        frappe.throw(_("{0} must be a non-negative whole number.").format(label), frappe.ValidationError)
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str):
        clean = value.strip()
        if not _STRICT_NON_NEG_INT_RE.match(clean):
            frappe.throw(_("{0} must be a non-negative whole number.").format(label), frappe.ValidationError)
        parsed = int(clean)
    else:
        frappe.throw(_("{0} must be a non-negative whole number.").format(label), frappe.ValidationError)

    if parsed < 0:
        frappe.throw(_("Platform limits cannot be negative."), frappe.ValidationError)
    return parsed


def _parse_finite_non_negative_float(value: object, label: str) -> float:
    if isinstance(value, bool) or value is None:
        frappe.throw(_("{0} must be a finite non-negative number.").format(label), frappe.ValidationError)
    if isinstance(value, (int, float)):
        try:
            parsed = float(value)
        except (OverflowError, ValueError):
            frappe.throw(_("{0} must be a finite non-negative number.").format(label), frappe.ValidationError)
    elif isinstance(value, str):
        clean = value.strip()
        if not _STRICT_NON_NEG_NUM_RE.match(clean):
            frappe.throw(_("{0} must be a finite non-negative number.").format(label), frappe.ValidationError)
        try:
            parsed = float(clean)
        except (OverflowError, ValueError):
            frappe.throw(_("{0} must be a finite non-negative number.").format(label), frappe.ValidationError)
    else:
        frappe.throw(_("{0} must be a finite non-negative number.").format(label), frappe.ValidationError)

    if not math.isfinite(parsed):
        frappe.throw(_("{0} must be a finite non-negative number.").format(label), frappe.ValidationError)
    if parsed < 0:
        frappe.throw(_("Platform limits cannot be negative."), frappe.ValidationError)
    return parsed


def _get_tenants():
    return frappe.get_all(
        "Netryx Tenant",
        fields=[
            "name", "tenant_name", "status", "active_users",
            "user_limit", "used_storage_gb", "storage_limit_gb"
        ],
        order_by="creation desc",
    )


@frappe.whitelist(methods=["GET"])
def get_usage_overview() -> dict:
    require_super_admin()

    tenants = _get_tenants()
    disk = shutil.disk_usage(get_site_path())

    allocated_users = sum(cint(t.user_limit) for t in tenants)
    active_users = sum(cint(t.active_users) for t in tenants)
    storage_used = sum(flt(t.used_storage_gb) for t in tenants)
    allocated_storage = sum(flt(t.storage_limit_gb) for t in tenants)

    configured_user_limit = frappe.db.get_default("netryx_platform_max_users")
    configured_storage_limit = frappe.db.get_default("netryx_platform_max_storage_gb")

    return {
        "tenants": tenants,
        "active_users": active_users,
        "tenant_storage_used_gb": storage_used,
        "allocated_user_limit": allocated_users,
        "allocated_storage_gb": allocated_storage,
        "max_user_limit": cint(configured_user_limit) if configured_user_limit else allocated_users,
        "max_storage_gb": flt(configured_storage_limit) if configured_storage_limit else round(disk.total / (1024 ** 3), 2),
        "server_disk_total_gb": round(disk.total / (1024 ** 3), 2),
        "server_disk_free_gb": round(disk.free / (1024 ** 3), 2),
    }


@frappe.whitelist(methods=["POST"])
def save_platform_limits(
    max_user_limit: int | str,
    max_storage_gb: float | int | str,
) -> dict:
    require_super_admin()

    parsed_user_limit = _parse_non_negative_int(max_user_limit, "Maximum user limit")
    parsed_storage_gb = _parse_finite_non_negative_float(max_storage_gb, "Maximum storage limit")

    disk = shutil.disk_usage(get_site_path())
    physical_capacity_gb = disk.total / (1024 ** 3)

    if parsed_storage_gb > physical_capacity_gb:
        frappe.throw(
            _("Maximum storage cannot exceed this server's disk capacity ({0} GB).").format(
                round(physical_capacity_gb, 2)
            ),
            frappe.ValidationError,
        )

    frappe.db.set_default("netryx_platform_max_users", str(parsed_user_limit))
    frappe.db.set_default("netryx_platform_max_storage_gb", str(parsed_storage_gb))

    record_admin_audit(
        "Usage",
        "Platform Limits Updated",
        f"Updated platform limits (max_user_limit={parsed_user_limit}, max_storage_gb={parsed_storage_gb})",
        target="Platform Limits",
    )

    return {"success": True, "message": _("Platform limits saved.")}
