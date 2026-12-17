import os
import frappe

from frappe import _
from frappe.utils import get_datetime
from frappe.utils.backups import new_backup, get_backup_path
from netryx.super_admin_api import _check_tenant_admin


@frappe.whitelist()
def get_backup_overview():
    _check_tenant_admin()

    folder = get_backup_path()
    os.makedirs(folder, exist_ok=True)
    backups = []

    for filename in sorted(os.listdir(folder), reverse=True):
        path = os.path.join(folder, filename)
        if not os.path.isfile(path):
            continue

        stat = os.stat(path)
        backups.append({
            "filename": filename,
            "size_bytes": stat.st_size,
            "created": get_datetime(stat.st_mtime).isoformat(),
        })

    return {
        "backups": backups,
        "backup_count": len(backups),
        "latest_backup": backups[0] if backups else None,
        "backup_storage_used": sum(x["size_bytes"] for x in backups),
    }


@frappe.whitelist()
def create_backup(include_files=1, include_config=1, compress=1):
    _check_tenant_admin()

    include_files = frappe.utils.cint(include_files)
    include_config = frappe.utils.cint(include_config)
    compress = frappe.utils.cint(compress)

    if include_files not in (0, 1) or include_config not in (0, 1):
        frappe.throw(_("Invalid backup selection."))

    try:
        backup = new_backup(
            ignore_files=not bool(include_files),
            ignore_conf=not bool(include_config),
            force=True,
            compress=bool(compress),
        )

        components = {
            "database": backup.backup_path_db,
            "files": backup.backup_path_files if include_files else None,
            "private_files": backup.backup_path_private_files if include_files else None,
            "configuration": backup.backup_path_conf if include_config else None,
        }

        created = []
        for component, path in components.items():
            if not path:
                continue
            if not os.path.isfile(path):
                frappe.throw(
                    _("The {0} backup file was not created.").format(component)
                )
            created.append({
                "component": component,
                "filename": os.path.basename(path),
                "size_bytes": os.path.getsize(path),
            })

        return {
            "success": True,
            "message": _("Backup completed successfully."),
            "components": created,
        }

    except Exception:
        frappe.log_error(
            frappe.get_traceback(),
            "Netryx Backup Creation Failed",
        )
        frappe.throw(_("Backup failed. Check the Frappe Error Log."))


@frappe.whitelist()
def download_backup(filename):
    _check_tenant_admin()

    if not filename or os.path.basename(filename) != filename:
        frappe.throw(_("Invalid backup filename."))

    folder = os.path.realpath(get_backup_path())
    path = os.path.realpath(os.path.join(folder, filename))

    if os.path.commonpath([folder, path]) != folder:
        frappe.throw(_("Invalid backup path."))

    if not os.path.isfile(path):
        frappe.throw(_("Backup file not found."))

    with open(path, "rb") as file:
        frappe.local.response.filename = filename
        frappe.local.response.filecontent = file.read()
        frappe.local.response.type = "download"
