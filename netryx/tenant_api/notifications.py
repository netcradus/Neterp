"""Tenant Notifications & Alert Preferences APIs."""

import json

import frappe
from frappe import _
from frappe.defaults import get_defaults_for, set_default

from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.guards import (
	get_entitlement_snapshot,
	get_storage_usage_gb,
	list_tenant_user_names,
	require_active_entitlement,
	require_tenant_member,
)

TENANT_ALERT_PREFS_KEY = "netryx_tenant_alert_prefs"

DEFAULT_TENANT_ALERT_PREFS = {
	"quota_warning_pct": 80,
	"notify_pending_approvals": True,
	"notify_subscription_alerts": True,
	"daily_digest_enabled": True,
}


def _load_tenant_alert_prefs() -> dict:
	raw = get_defaults_for("__default").get(TENANT_ALERT_PREFS_KEY)
	if not raw:
		return dict(DEFAULT_TENANT_ALERT_PREFS)
	try:
		parsed = json.loads(raw)
		if not isinstance(parsed, dict):
			return dict(DEFAULT_TENANT_ALERT_PREFS)
	except Exception:
		return dict(DEFAULT_TENANT_ALERT_PREFS)

	merged = dict(DEFAULT_TENANT_ALERT_PREFS)
	merged.update(parsed)
	return merged


def _get_user_notification_settings(user: str) -> dict:
	if not frappe.db.exists("DocType", "Notification Settings"):
		return {
			"enabled": 1,
			"enable_email_notifications": 1,
			"enable_email_assignment": 1,
			"enable_email_mention": 1,
			"enable_email_share": 1,
			"enable_email_event_reminders": 1,
			"enable_email_threads_on_assigned_document": 1,
		}

	row = frappe.db.get_value(
		"Notification Settings",
		user,
		[
			"enabled",
			"enable_email_notifications",
			"enable_email_assignment",
			"enable_email_mention",
			"enable_email_share",
			"enable_email_event_reminders",
			"enable_email_threads_on_assigned_document",
		],
		as_dict=True,
	)
	if not row:
		return {
			"enabled": 1,
			"enable_email_notifications": 1,
			"enable_email_assignment": 1,
			"enable_email_mention": 1,
			"enable_email_share": 1,
			"enable_email_event_reminders": 1,
			"enable_email_threads_on_assigned_document": 1,
		}

	return {k: int(row.get(k) or 0) for k in row}


def _build_system_alerts(alert_prefs: dict) -> list[dict]:
	alerts: list[dict] = []
	entitlement = get_entitlement_snapshot()
	active_users = len(list_tenant_user_names(enabled_only=True))
	user_limit = entitlement["user_limit"]
	storage_used = get_storage_usage_gb()
	storage_limit = entitlement["storage_limit_gb"]
	threshold = max(50, min(99, int(alert_prefs.get("quota_warning_pct") or 80)))

	if user_limit > 0 and ((active_users / user_limit) * 100) >= threshold:
		alerts.append({
			"id": "system-user-quota",
			"title": f"User seat utilization is at {round((active_users / user_limit) * 100)}% ({active_users}/{user_limit})",
			"type": "Warning",
			"source": "Tenant Quota",
			"timestamp": frappe.utils.now(),
		})

	if storage_limit > 0 and ((storage_used / storage_limit) * 100) >= threshold:
		alerts.append({
			"id": "system-storage-quota",
			"title": f"Storage utilization is at {round((storage_used / storage_limit) * 100)}% ({storage_used:.2f}/{storage_limit} GB)",
			"type": "Warning",
			"source": "Storage Monitor",
			"timestamp": frappe.utils.now(),
		})

	if alert_prefs.get("notify_pending_approvals", True):
		netryx_pending = (
			frappe.db.count("Netryx Approval Request", {"status": "Pending"})
			if frappe.db.table_exists("Netryx Approval Request")
			else 0
		)
		legacy_pending = (
			frappe.db.count("Workflow Action", {"status": "Open"})
			if frappe.db.table_exists("Workflow Action")
			else 0
		)
		pending = netryx_pending + legacy_pending
		if pending > 0:
			alerts.append({
				"id": "system-pending-approvals",
				"title": f"{pending} workflow approval request(s) awaiting action",
				"type": "Action",
				"source": "Workflow Queue",
				"link": "workflows/pending",
				"timestamp": frappe.utils.now(),
			})

	if alert_prefs.get("notify_subscription_alerts", True) and entitlement["status"] in ("Suspended", "Expired"):
		alerts.append({
			"id": "system-subscription-status",
			"title": f"Subscription status is {entitlement['status']}. Contact Netryx support to restore full access.",
			"type": "Alert",
			"source": "Subscription",
			"timestamp": frappe.utils.now(),
		})

	return alerts


@frappe.whitelist(methods=["GET"])
def get_notifications(unread_only: int = 0, limit: int = 30) -> dict:
	"""List logged-in tenant user's notifications, plus admin alert rules for Tenant Admin."""
	ctx = require_tenant_member()
	user = ctx["user"]
	is_admin = ctx.get("role_mode") in ("admin", "super")
	clean_limit = max(1, min(int(limit or 30), 100))

	filters: dict = {"for_user": user}
	if int(unread_only or 0):
		filters["read"] = 0

	items: list[dict] = []
	unread_count = 0
	if frappe.db.table_exists("Notification Log"):
		unread_count = frappe.db.count("Notification Log", {"for_user": user, "read": 0})
		rows = frappe.get_all(
			"Notification Log",
			filters=filters,
			fields=[
				"name",
				"title",
				"subject",
				"description",
				"type",
				"read",
				"from_user",
				"document_type",
				"document_name",
				"creation",
			],
			order_by="creation desc",
			limit_page_length=clean_limit,
		)
		from_users = sorted({r.from_user for r in rows if r.from_user})
		from_names = (
			{
				u.name: u.full_name or u.email or u.name
				for u in frappe.get_all("User", filters={"name": ["in", from_users]}, fields=["name", "full_name", "email"])
			}
			if from_users
			else {}
		)
		for r in rows:
			subj = r.title or r.subject or "Notification"
			link = ""
			if r.document_type == "Event" and r.document_name:
				link = f"calendar/{r.document_name}"
			elif r.document_type == "ChatRoom" and r.document_name:
				link = f"chat/{r.document_name}"
			elif r.document_type == "Communication" and r.document_name:
				link = f"email/{r.document_name}"
			elif r.document_type == "ToDo":
				link = f"todo/{r.document_name}" if r.document_name else "todo"
			elif "approval" in subj.lower() or "escalated" in subj.lower():
				link = "workflows/my-tasks"
			from_user = r.from_user or "System"
			items.append({
				"name": r.name,
				"title": subj,
				"description": frappe.utils.strip_html_tags(r.description or "")[:280],
				"type": r.type or "Info",
				"read": int(r.read or 0),
				"from_user": from_user,
				"from_user_name": from_names.get(from_user, from_user),
				"document_type": r.document_type or "",
				"document_name": r.document_name or "",
				"link": link,
				"creation": str(r.creation),
			})

	tenant_alert_prefs = _load_tenant_alert_prefs() if is_admin else {}
	return {
		"is_admin": is_admin,
		"notifications": items,
		"unread_count": unread_count,
		"system_alerts": _build_system_alerts(tenant_alert_prefs) if is_admin else [],
		"user_settings": _get_user_notification_settings(user),
		"tenant_alert_prefs": tenant_alert_prefs,
	}


@frappe.whitelist(methods=["POST"])
def mark_notification_read(name: str, read: int = 1) -> dict:
	"""Mark a single Notification Log belonging to the current user as read/unread."""
	ctx = require_tenant_member()
	clean_name = (name or "").strip()
	if not clean_name or not frappe.db.exists("Notification Log", clean_name):
		frappe.throw(_("Notification not found."), frappe.DoesNotExistError)

	doc = frappe.get_doc("Notification Log", clean_name)
	if doc.for_user != ctx["user"]:
		frappe.throw(_("You cannot modify another user's notification."), frappe.PermissionError)

	doc.read = 1 if int(read) else 0
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	return {"name": doc.name, "read": int(doc.read)}


@frappe.whitelist(methods=["POST"])
def mark_all_notifications_read() -> dict:
	"""Mark all unread Notification Log entries for the current user as read."""
	ctx = require_tenant_member()
	if not frappe.db.table_exists("Notification Log"):
		return {"updated": 0}

	unread = frappe.get_all(
		"Notification Log",
		filters={"for_user": ctx["user"], "read": 0},
		pluck="name",
	)
	for name in unread:
		frappe.db.set_value("Notification Log", name, "read", 1, update_modified=False)
	frappe.db.commit()
	return {"updated": len(unread)}


@frappe.whitelist(methods=["POST"])
def save_notification_preferences(
	enabled: int = 1,
	enable_email_notifications: int = 1,
	enable_email_assignment: int = 1,
	enable_email_mention: int = 1,
	enable_email_share: int = 1,
	enable_email_event_reminders: int = 1,
	enable_email_threads_on_assigned_document: int = 1,
	quota_warning_pct: int = 80,
	notify_pending_approvals: int = 1,
	notify_subscription_alerts: int = 1,
	daily_digest_enabled: int = 1,
) -> dict:
	"""Update current user's Notification Settings (and tenant-wide thresholds for Tenant Admin)."""
	ctx = require_tenant_member()
	require_active_entitlement(ctx, action="update notification preferences")
	user = ctx["user"]
	is_admin = ctx.get("role_mode") in ("admin", "super")

	if frappe.db.exists("DocType", "Notification Settings"):
		if frappe.db.exists("Notification Settings", user):
			settings_doc = frappe.get_doc("Notification Settings", user)
		else:
			settings_doc = frappe.get_doc({"doctype": "Notification Settings", "name": user})
			settings_doc.flags.name_set = True

		settings_doc.enabled = 1 if int(enabled) else 0
		settings_doc.enable_email_notifications = 1 if int(enable_email_notifications) else 0
		settings_doc.enable_email_assignment = 1 if int(enable_email_assignment) else 0
		settings_doc.enable_email_mention = 1 if int(enable_email_mention) else 0
		settings_doc.enable_email_share = 1 if int(enable_email_share) else 0
		settings_doc.enable_email_event_reminders = 1 if int(enable_email_event_reminders) else 0
		settings_doc.enable_email_threads_on_assigned_document = (
			1 if int(enable_email_threads_on_assigned_document) else 0
		)
		settings_doc.save(ignore_permissions=True)

	tenant_prefs: dict = {}
	if is_admin:
		clean_threshold = max(50, min(99, int(quota_warning_pct or 80)))
		tenant_prefs = {
			"quota_warning_pct": clean_threshold,
			"notify_pending_approvals": bool(int(notify_pending_approvals)),
			"notify_subscription_alerts": bool(int(notify_subscription_alerts)),
			"daily_digest_enabled": bool(int(daily_digest_enabled)),
		}
		set_default(TENANT_ALERT_PREFS_KEY, json.dumps(tenant_prefs, sort_keys=True), parent="__default")
		record_admin_audit(
			"Notifications",
			"Notification Preferences Saved",
			f"Updated notification settings (quota threshold {clean_threshold}%)",
			target=user,
		)
	frappe.db.commit()

	return {
		"user_settings": _get_user_notification_settings(user),
		"tenant_alert_prefs": tenant_prefs,
	}
