import os
import re
from datetime import datetime, timezone

import frappe
from frappe import _
from frappe.utils.backups import get_backup_path, new_backup
from werkzeug.utils import send_file
from werkzeug.wrappers import Response

from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.guards import require_super_admin

# Strictly matches Frappe 16.68.0 BackupGenerator.set_backup_file_name() outputs for
# database (.sql / .sql.gz, optional partial / mariadb / enc) and public/private file
# archives (.tar / .tgz, optional enc). Sensitive config backups
# (*-site_config_backup[-enc].json containing DB credentials/keys) are denied by default.
_SAFE_BACKUP_FILENAME_RE = re.compile(
    r"\A\d{8}_\d{6}-[A-Za-z0-9][A-Za-z0-9._-]*-(?:"
    r"(?:partial-)?database(?:-mariadb)?(?:-enc)?\.sql(?:\.gz)?"
    r"|(?:private-)?files(?:-enc)?\.(?:tar|tgz)"
    r")\Z"
)


def _parse_binary_flag(value: object, label: str) -> int:
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, int) and value in (0, 1):
        return value
    if isinstance(value, str) and value.strip() in ("0", "1"):
        return int(value.strip())
    frappe.throw(_("Invalid {0} selection.").format(label), frappe.ValidationError)


def _is_allowed_backup_filename(filename: str) -> bool:
    if not isinstance(filename, str) or not filename:
        return False
    if os.path.basename(filename) != filename or ".." in filename:
        return False
    lowered = filename.lower()
    if lowered.endswith(".json") or "site_config" in lowered:
        return False
    return bool(_SAFE_BACKUP_FILENAME_RE.match(filename))


def _resolve_safe_backup_path(filename: str) -> str:
    if not _is_allowed_backup_filename(filename):
        frappe.throw(
            _("Backup file is invalid or not permitted for download."),
            frappe.PermissionError,
        )

    folder = os.path.realpath(get_backup_path())
    candidate = os.path.join(folder, filename)
    # Explicitly reject symlinks before following realpath.
    if os.path.islink(candidate):
        frappe.throw(_("Invalid backup path."), frappe.PermissionError)

    resolved = os.path.realpath(candidate)
    if os.path.commonpath([folder, resolved]) != folder:
        frappe.throw(_("Invalid backup path."), frappe.PermissionError)

    if not os.path.isfile(resolved):
        frappe.throw(_("Backup file not found."), frappe.DoesNotExistError)

    return resolved


@frappe.whitelist(methods=["GET"])
def get_backup_overview() -> dict:
    require_super_admin()

    folder = os.path.realpath(get_backup_path())
    os.makedirs(folder, exist_ok=True)
    backups = []

    for filename in sorted(os.listdir(folder), reverse=True):
        candidate = os.path.join(folder, filename)
        if os.path.islink(candidate) or not os.path.isfile(candidate):
            continue
        if not _is_allowed_backup_filename(filename):
            continue

        stat = os.stat(candidate)
        backups.append({
            "filename": filename,
            "size_bytes": stat.st_size,
            "created": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
            "downloadable": True,
        })

    return {
        "backups": backups,
        "backup_count": len(backups),
        "latest_backup": backups[0] if backups else None,
        "backup_storage_used": sum(x["size_bytes"] for x in backups),
    }


@frappe.whitelist(methods=["POST"])
def create_backup(
    include_files: int | str = 1,
    include_config: int | str = 1,
    compress: int | str = 1,
) -> dict:
    require_super_admin()

    include_files = _parse_binary_flag(include_files, "include_files")
    include_config = _parse_binary_flag(include_config, "include_config")
    compress = _parse_binary_flag(compress, "compress")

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

        record_admin_audit(
            "Backups",
            "Backup Created",
            f"Created backup with {len(created)} component(s) (include_files={include_files}, include_config={include_config}, compress={compress})",
            target=", ".join(item["component"] for item in created),
        )

        return {
            "success": True,
            "message": _("Backup completed successfully."),
            "components": created,
        }

    except frappe.ValidationError:
        raise
    except Exception:
        frappe.log_error(
            frappe.get_traceback(),
            "Netryx Backup Creation Failed",
        )
        frappe.throw(_("Backup failed. Check the Frappe Error Log."))


@frappe.whitelist(methods=["GET"])
def download_backup(filename: str) -> Response:
    require_super_admin()

    resolved_path = _resolve_safe_backup_path(filename)
    size_bytes = os.path.getsize(resolved_path)

    # Build the streaming response before writing the audit log so failed file
    # opens never leave behind a download audit record.
    # Stream directly from disk via Werkzeug/WSGI instead of buffering full archive in memory.
    response = send_file(
        resolved_path,
        frappe.request.environ,
        mimetype="application/octet-stream",
        as_attachment=True,
        download_name=filename,
        response_class=Response,
        use_x_sendfile=False,
    )

    writes_before = int(getattr(getattr(frappe, "db", None), "transaction_writes", 0) or 0)
    record_admin_audit(
        "Backups",
        "Backup Downloaded",
        f"Downloaded backup archive {filename} ({size_bytes} bytes)",
        target=filename,
    )
    # Frappe's sync_database() rolls back GET requests unless flags.commit is True.
    # Only request commit when zero unrelated DB writes existed before this audit insert.
    if writes_before == 0 and getattr(getattr(frappe, "local", None), "flags", None) is not None:
        frappe.local.flags.commit = True

    return response
