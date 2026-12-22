"""Immutable MariaDB-backed audit trail for Tenant Admin operations."""

import json

import frappe
from frappe import _

from netryx.tenant_api.guards import PROFILE_DOCTYPE

AUDIT_SUBJECT_PREFIX = "netryx_audit:"


def record_admin_audit(
	category: str,
	action: str,
	details: str,
	target: str | None = None,
	reference_doctype: str | None = None,
	reference_name: str | None = None,
) -> bool:
	"""Persist an immutable audit entry in MariaDB Comment table for Tenant Admin actions.

	Returns ``True`` when persisted and ``False`` when writing failed. Failures are
	logged via ``frappe.log_error`` so audit defects are never silent while keeping
	caller transaction rollback semantics safe.
	"""
	if not frappe.db.table_exists("Comment"):
		return False

	ref_dt = reference_doctype or (PROFILE_DOCTYPE if frappe.db.exists("DocType", PROFILE_DOCTYPE) else "User")
	ref_name = reference_name or (PROFILE_DOCTYPE if ref_dt == PROFILE_DOCTYPE else frappe.session.user)
	if not frappe.db.exists(ref_dt, ref_name):
		ref_dt = "User"
		ref_name = frappe.session.user

	payload = {
		"category": category,
		"action": action,
		"details": details,
		"target": target or "",
		"actor": frappe.session.user,
	}

	prev_flag = frappe.flags.get("netryx_audit_write")
	frappe.flags.netryx_audit_write = True
	try:
		frappe.get_doc({
			"doctype": "Comment",
			"comment_type": "Info",
			"reference_doctype": ref_dt,
			"reference_name": ref_name,
			"subject": f"{AUDIT_SUBJECT_PREFIX}{category}",
			"comment_email": frappe.session.user,
			"content": json.dumps(payload),
		}).insert(ignore_permissions=True)
		return True
	except Exception:
		frappe.log_error(
			frappe.get_traceback(),
			f"Netryx Admin Audit Write Failed ({category}: {action})",
		)
		return False
	finally:
		frappe.flags.netryx_audit_write = prev_flag


def parse_audit_comment(row) -> dict:
	"""Parse a Comment audit record into normalized activity log format."""
	category = (getattr(row, "subject", "") or "").replace(AUDIT_SUBJECT_PREFIX, "") or "Activity"
	action = "Admin Action"
	details = ""
	actor = getattr(row, "comment_email", None) or getattr(row, "owner", None) or "System"
	try:
		parsed = json.loads(getattr(row, "content", "") or "{}")
		if isinstance(parsed, dict):
			category = parsed.get("category") or category
			action = parsed.get("action") or action
			details = parsed.get("details") or ""
			actor = parsed.get("actor") or actor
	except Exception:
		details = str(getattr(row, "content", "") or "")

	return {
		"id": f"audit-{row.name}",
		"timestamp": str(row.creation),
		"category": category,
		"actor": actor,
		"action": action,
		"details": details,
		"status": "Recorded",
	}


def protect_audit_comment(doc, method=None) -> None:
	"""Prevent non-system users from editing or deleting Netryx Admin Audit entries."""
	if not (getattr(doc, "subject", "") or "").startswith(AUDIT_SUBJECT_PREFIX):
		return
	if frappe.flags.get("netryx_audit_write") or frappe.session.user == "Administrator" or frappe.flags.in_test:
		return
	if method == "on_trash" or not doc.is_new():
		frappe.throw(_("Audit log records are immutable and cannot be modified or deleted."), frappe.PermissionError)
