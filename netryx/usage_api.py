import frappe
import shutil

from frappe import _
from frappe.utils import flt, cint, get_site_path
from netryx.super_admin_api import _check_tenant_admin


def _get_tenants():
    return frappe.get_all(
        "Netryx Tenant",
        fields=[
            "name", "tenant_name", "status", "active_users",
            "user_limit", "used_storage_gb", "storage_limit_gb"
        ],
        order_by="creation desc",
    )


@frappe.whitelist()
def get_usage_overview():
    _check_tenant_admin()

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


@frappe.whitelist()
def save_platform_limits(max_user_limit, max_storage_gb):
    _check_tenant_admin()

    max_user_limit = cint(max_user_limit)
    max_storage_gb = flt(max_storage_gb)

    if max_user_limit < 0 or max_storage_gb < 0:
        frappe.throw(_("Platform limits cannot be negative."))

    disk = shutil.disk_usage(get_site_path())
    physical_capacity_gb = disk.total / (1024 ** 3)

    if max_storage_gb > physical_capacity_gb:
        frappe.throw(
            _("Maximum storage cannot exceed this server's disk capacity ({0} GB).").format(
                round(physical_capacity_gb, 2)
            )
        )

    frappe.db.set_default("netryx_platform_max_users", str(max_user_limit))
    frappe.db.set_default("netryx_platform_max_storage_gb", str(max_storage_gb))

    return {"success": True, "message": _("Platform limits saved.") }
