"""Module-gated read/export endpoints for core workspace DocTypes and Sales overview.

No new DocTypes or duplicate permission tables are created; every endpoint enforces
both ``require_module_access()`` (Netryx User Module Access + entitlement) and live
Frappe ``DocPerm`` / ``Custom DocPerm`` role flags.
"""

from __future__ import annotations

import csv
import datetime as dt
import html
import io
import json
import re

import frappe
from frappe import _
from frappe.utils import flt, now_datetime

from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.guards import (
	ROLE_TENANT_ADMIN,
	TENANT_ADMIN_ROLES,
	get_effective_doctype_permissions,
	list_tenant_user_names,
	require_active_entitlement,
	require_doctype_permission,
	require_module_access,
	require_tenant_admin,
	require_tenant_member,
)

TODO_APPROVAL_KEY = "netryx_todo_require_approval"
_APPROVAL_PRIORITY_MAP = {
	"High": "High",
	"Medium": "Normal",
	"Low": "Low",
}

_WORKSPACE_MODULE_MAP = {
	"todo": "To Do",
	"calendar": "Calendar",
	"files": "Files",
}
_TODO_STATUSES = ("Open", "Closed", "Cancelled")
_TODO_PRIORITIES = ("High", "Medium", "Low")
_EVENT_TYPES = ("Private", "Public")
_EVENT_CATEGORIES = ("Event", "Meeting", "Call", "Other")
_EVENT_STATUSES = ("Open", "Completed", "Closed", "Cancelled")
_UNSAFE_URL_SCHEMES = ("javascript:", "data:", "vbscript:", "file:")
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(raw: object) -> str:
	text = _HTML_TAG_RE.sub("\n", str(raw or ""))
	return html.unescape(text)


def _split_todo_description(raw: object) -> tuple[str, str]:
	"""Derive plain-text (subject, body) safely from Frappe ToDo.description."""
	lines = [line.strip() for line in _strip_html(raw).splitlines() if line.strip()]
	if not lines:
		return "", ""
	subject = lines[0][:200]
	body = "\n".join(lines[1:])
	return subject, body


def _compose_todo_description(subject: str, description: str | None) -> str:
	clean_subject = (subject or "").strip()[:200]
	clean_body = (description or "").strip()[:4000]
	if not clean_subject:
		frappe.throw(_("Task subject is required."), frappe.ValidationError)
	return f"{clean_subject}\n{clean_body}" if clean_body else clean_subject


def _validate_todo_date(value: object) -> str | None:
	if value in (None, ""):
		return None
	if not isinstance(value, str):
		frappe.throw(_("Due date must be in YYYY-MM-DD format."), frappe.ValidationError)
	clean = value.strip()
	if not clean:
		return None
	try:
		dt.date.fromisoformat(clean)
	except ValueError:
		frappe.throw(_("Due date must be a valid YYYY-MM-DD date."), frappe.ValidationError)
	return clean


def _can_access_todo_record(doc: object, ctx: dict, *, perms: dict | None = None) -> bool:
	user = ctx["user"]
	role_mode = ctx.get("role_mode")
	if role_mode == "super":
		return True
	owner = getattr(doc, "owner", None) if not isinstance(doc, dict) else doc.get("owner")
	allocated_to = getattr(doc, "allocated_to", None) if not isinstance(doc, dict) else doc.get("allocated_to")
	can_access_tenant = role_mode == "admin" or (perms is not None and not perms.get("if_owner"))
	if can_access_tenant:
		tenant_users = set(list_tenant_user_names(enabled_only=False))
		tenant_users.add(user)
		return (owner in tenant_users) or (allocated_to in tenant_users)
	return (owner == user) or (allocated_to == user)


def _parse_bool_flag(value: object) -> bool:
	if isinstance(value, bool):
		return value
	if isinstance(value, int):
		return value != 0
	return str(value or "").strip().lower() in ("1", "true", "yes", "on")


def _parse_event_datetime(value: object, label: str, *, required: bool = False) -> dt.datetime | None:
	if value in (None, ""):
		if required:
			frappe.throw(_("{0} is required.").format(label), frappe.ValidationError)
		return None
	if isinstance(value, dt.datetime):
		return value.replace(tzinfo=None)
	if not isinstance(value, str):
		frappe.throw(_("{0} must be a valid date/time.").format(label), frappe.ValidationError)
	clean = value.strip()
	if not clean:
		if required:
			frappe.throw(_("{0} is required.").format(label), frappe.ValidationError)
		return None
	normalized = clean.replace("T", " ")
	for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
		try:
			return dt.datetime.strptime(normalized, fmt)
		except ValueError:
			continue
	frappe.throw(_("{0} must be a valid date/time (YYYY-MM-DD HH:MM).").format(label), frappe.ValidationError)


def _validate_event_location(value: object) -> str:
	clean = str(value or "").strip()[:300]
	if not clean:
		return ""
	lowered = clean.lower()
	if any(lowered.startswith(scheme) for scheme in _UNSAFE_URL_SCHEMES):
		frappe.throw(_("Invalid or unsafe meeting link scheme."), frappe.ValidationError)
	return clean


def _is_safe_http_url(value: str) -> bool:
	lowered = (value or "").strip().lower()
	return lowered.startswith("https://") or lowered.startswith("http://")


def _parse_event_participants(raw: object, allowed_users: set[str]) -> list[str]:
	if raw in (None, ""):
		return []
	if isinstance(raw, str):
		stripped = raw.strip()
		if not stripped:
			return []
		try:
			parsed = json.loads(stripped)
		except ValueError:
			parsed = [item.strip() for item in stripped.split(",")]
	elif isinstance(raw, (list, tuple, set)):
		parsed = list(raw)
	else:
		frappe.throw(_("Participants must be a list of tenant users."), frappe.ValidationError)

	result: list[str] = []
	for item in parsed:
		if isinstance(item, dict):
			candidate = str(item.get("user") or item.get("reference_docname") or "").strip()
		else:
			candidate = str(item or "").strip()
		if not candidate:
			continue
		if candidate not in allowed_users:
			frappe.throw(
				_("Participant '{0}' is not an active user in this tenant.").format(candidate),
				frappe.PermissionError,
			)
		if candidate not in result:
			result.append(candidate)
	return result


def _get_event_participants_detailed_map(event_names: list[str]) -> dict[str, list[dict]]:
	"""Return {event_name: [{user, email, attending}]} supporting User link or email fallback."""
	if not event_names or not frappe.db.table_exists("Event Participants"):
		return {}
	rows = frappe.get_all(
		"Event Participants",
		filters={"parent": ["in", event_names]},
		fields=["parent", "reference_doctype", "reference_docname", "email", "attending"],
		order_by="idx asc",
	)
	emails_needing_lookup = sorted({
		str(r.get("email") or "").strip()
		for r in rows
		if not (r.get("reference_doctype") == "User" and r.get("reference_docname")) and r.get("email")
	})
	email_to_user: dict[str, str] = {}
	if emails_needing_lookup:
		for u in frappe.get_all(
			"User",
			filters={"email": ["in", emails_needing_lookup]},
			fields=["name", "email"],
		):
			if u.email:
				email_to_user[str(u.email).strip().lower()] = u.name

	mapping: dict[str, list[dict]] = {}
	seen: dict[str, set[str]] = {}
	for row in rows:
		parent = row.get("parent")
		if not parent:
			continue
		ref_dt = row.get("reference_doctype") or ""
		ref_name = str(row.get("reference_docname") or "").strip()
		raw_email = str(row.get("email") or "").strip()
		uid = ref_name if (ref_dt == "User" and ref_name) else email_to_user.get(raw_email.lower(), "")
		if not uid:
			continue
		bucket = seen.setdefault(parent, set())
		if uid in bucket:
			continue
		bucket.add(uid)
		mapping.setdefault(parent, []).append({
			"user": uid,
			"email": raw_email or uid,
			"attending": str(row.get("attending") or "").strip(),
		})
	return mapping


def _get_event_participants_map(event_names: list[str]) -> dict[str, list[str]]:
	detailed = _get_event_participants_detailed_map(event_names)
	return {ev: [p["user"] for p in items] for ev, items in detailed.items()}


def _event_is_visible(
	event_row: dict,
	participants: list[str],
	ctx: dict,
	tenant_users: set[str],
) -> bool:
	role_mode = ctx.get("role_mode")
	if role_mode == "super":
		return True
	owner = event_row.get("owner") or ""
	participant_set = set(participants)
	in_tenant = (owner in tenant_users) or bool(participant_set.intersection(tenant_users))
	if not in_tenant:
		return False
	if role_mode == "admin":
		return True
	user = ctx["user"]
	return (event_row.get("event_type") == "Public") or (owner == user) or (user in participant_set)


def _can_modify_event(
	event_row: dict | object,
	participants: list[str],
	ctx: dict,
	tenant_users: set[str],
) -> bool:
	role_mode = ctx.get("role_mode")
	if role_mode == "super":
		return True
	owner = getattr(event_row, "owner", None) if not isinstance(event_row, dict) else event_row.get("owner")
	owner = owner or ""
	participant_set = set(participants)
	if role_mode == "admin":
		return (owner in tenant_users) or bool(participant_set.intersection(tenant_users))
	return owner == ctx["user"]


def _serialize_event_row(
	r: dict,
	participants: list[str] | list[dict],
	user_names: dict[str, str],
	ctx: dict,
	tenant_users: set[str],
	perms: dict[str, int],
) -> dict:
	owner = r.get("owner") or ""
	location = str(r.get("location") or r.get("google_meet_link") or "").strip()
	normalized_parts: list[dict] = []
	part_user_ids: list[str] = []
	my_attending = ""
	for p in participants or []:
		if isinstance(p, dict):
			uid = p.get("user") or ""
			email = p.get("email") or uid
			attending = str(p.get("attending") or "").strip()
		else:
			uid = str(p or "")
			email = uid
			attending = ""
		if not uid:
			continue
		part_user_ids.append(uid)
		normalized_parts.append({
			"user": uid,
			"full_name": user_names.get(uid, uid),
			"email": email,
			"attending": attending,
		})
		if uid == ctx["user"]:
			my_attending = attending

	can_modify = _can_modify_event(r, part_user_ids, ctx, tenant_users)
	is_participant = ctx["user"] in set(part_user_ids)
	return {
		"name": r.get("name") or "",
		"subject": str(r.get("subject") or r.get("name") or "").strip(),
		"description": _strip_html(r.get("description")).strip(),
		"event_category": r.get("event_category") or "Event",
		"event_type": r.get("event_type") or "Public",
		"starts_on": str(r["starts_on"]) if r.get("starts_on") else "",
		"ends_on": str(r["ends_on"]) if r.get("ends_on") else "",
		"all_day": int(r.get("all_day") or 0),
		"status": r.get("status") or "Open",
		"location": location,
		"is_meeting_link": _is_safe_http_url(location),
		"send_reminder": int(r.get("send_reminder") or 0),
		"owner": owner,
		"owner_name": user_names.get(owner, owner),
		"participants": normalized_parts,
		"is_participant": is_participant,
		"my_attending": my_attending,
		"can_edit": bool(can_modify and perms.get("write")),
		"can_delete": bool(can_modify and perms.get("delete")),
		"modified": str(r["modified"]) if r.get("modified") else "",
		"creation": str(r["creation"]) if r.get("creation") else "",
	}


def _serialize_todo_row(
	r: dict,
	user_names: dict[str, str],
	approval_map: dict[str, dict] | None = None,
	task_map: dict[str, str] | None = None,
	*,
	can_act_role: bool = False,
) -> dict:
	subject, body = _split_todo_description(r.get("description"))
	allocated = r.get("allocated_to") or ""
	owner = r.get("owner") or ""
	assigned_by = r.get("assigned_by") or owner
	ap = (approval_map or {}).get(r.get("name") or "") or {}
	raw_ap_status = ap.get("status") or ""
	if raw_ap_status == "Pending":
		approval_status = "Pending Approval"
	elif raw_ap_status in ("Approved", "Rejected"):
		approval_status = raw_ap_status
	else:
		approval_status = "Not Required"
	req_name = ap.get("name") or ""
	ap_task = (task_map or {}).get(req_name, "") if (req_name and raw_ap_status == "Pending") else ""
	submitted_on = str(ap.get("requested_on") or ap.get("creation") or "") if req_name else ""
	return {
		"name": r.get("name") or "",
		"subject": subject or r.get("name") or "",
		"description": body,
		"status": r.get("status") or "Open",
		"priority": r.get("priority") or "Medium",
		"date": str(r["date"]) if r.get("date") else "",
		"allocated_to": allocated,
		"allocated_to_name": user_names.get(allocated, allocated),
		"owner": owner,
		"owner_name": user_names.get(owner, owner),
		"assigned_by": assigned_by,
		"assigned_by_full_name": r.get("assigned_by_full_name") or user_names.get(assigned_by, assigned_by),
		"reference_type": r.get("reference_type") or "",
		"reference_name": r.get("reference_name") or "",
		"approval_status": approval_status,
		"approval_request": req_name,
		"approval_task": ap_task,
		"can_decide": bool(can_act_role and ap_task),
		"submitted_on": submitted_on,
		"rejection_reason": ap.get("final_comment") or "" if raw_ap_status == "Rejected" else "",
		"modified": str(r["modified"]) if r.get("modified") else "",
		"creation": str(r["creation"]) if r.get("creation") else "",
	}


def _is_todo_approval_required() -> bool:
	db = getattr(frappe, "db", None)
	if db is None or not callable(getattr(db, "sql", None)):
		return False
	rows = db.sql(
		"SELECT defvalue FROM `tabDefaultValue` WHERE parent = '__default' AND defkey = %s LIMIT 1",
		(TODO_APPROVAL_KEY,),
	)
	if not rows or not isinstance(rows, (list, tuple)):
		return False
	first = rows[0]
	val = first.get("defvalue") if isinstance(first, dict) else (first[0] if isinstance(first, (list, tuple)) and first else None)
	return str(val or "").strip() == "1"


def _get_todo_approval_map(todo_names: list[str]) -> dict[str, dict]:
	if not todo_names or not frappe.db.table_exists("Netryx Approval Request"):
		return {}
	rows = frappe.get_all(
		"Netryx Approval Request",
		filters={"reference_doctype": "ToDo", "reference_name": ["in", todo_names]},
		fields=["name", "reference_name", "status", "final_comment", "requested_on", "creation"],
		order_by="creation desc",
	)
	mapping: dict[str, dict] = {}
	for row in rows:
		ref = row.get("reference_name")
		if ref and ref not in mapping:
			mapping[ref] = row
	return mapping


def _get_open_approval_task_map(request_names: list[str], actor: str) -> dict[str, str]:
	if not request_names or not actor or not frappe.db.table_exists("Netryx Approval Task"):
		return {}
	rows = frappe.get_all(
		"Netryx Approval Task",
		filters={
			"approval_request": ["in", request_names],
			"assigned_to": actor,
			"status": "Open",
		},
		fields=["name", "approval_request"],
	)
	return {r["approval_request"]: r["name"] for r in rows if r.get("approval_request") and r.get("name")}


def _publish_todo_realtime(users: list[str], todo_name: str, action: str) -> None:
	pub = getattr(frappe, "publish_realtime", None)
	if not callable(pub):
		return
	for target in {u for u in users if u}:
		try:
			pub(
				"netryx_todo_updated",
				{"todo": todo_name, "action": action},
				user=target,
				after_commit=True,
			)
		except Exception:
			pass


def _notify_todo_assignee(
	target: str,
	subject: str,
	todo_name: str,
	actor: str,
	action: str,
	*,
	due_date: str | None = None,
	priority: str = "Medium",
	description: str = "",
) -> None:
	_publish_todo_realtime([target, actor], todo_name, action)
	if not target or target == actor:
		return
	db = getattr(frappe, "db", None)
	if db is None or not callable(getattr(db, "table_exists", None)) or not db.table_exists("Notification Log"):
		return
	actor_name = db.get_value("User", actor, "full_name") or actor
	label_map = {
		"Assigned": "Task Assigned",
		"Updated": "Task Updated",
		"Reassigned": "Task Reassigned",
		"Cancelled": "Task Cancelled",
	}
	prefix = label_map.get(action, f"Task {action}")
	meta_bits = []
	if due_date:
		meta_bits.append(f"Due {due_date}")
	if priority:
		meta_bits.append(priority)
	meta_suffix = f" ({' | '.join(meta_bits)})" if meta_bits and action != "Cancelled" else ""
	notif_subject = f"{prefix}: {subject}{meta_suffix}"[:140]
	desc_parts = [f"Task: {subject}", f"From: {actor_name}"]
	if priority:
		desc_parts.append(f"Priority: {priority}")
	if due_date:
		desc_parts.append(f"Due: {due_date}")
	if description:
		desc_parts.append(f"Details: {description[:140]}")
	notif_desc = " | ".join(desc_parts)

	if db.exists(
		"Notification Log",
		{
			"for_user": target,
			"document_type": "ToDo",
			"document_name": todo_name,
			"subject": notif_subject,
			"read": 0,
		},
	):
		return
	try:
		frappe.get_doc({
			"doctype": "Notification Log",
			"for_user": target,
			"from_user": actor,
			"type": "Alert",
			"subject": notif_subject,
			"description": notif_desc,
			"document_type": "ToDo",
			"document_name": todo_name,
		}).insert(ignore_permissions=True)
	except Exception:
		frappe.log_error("Netryx todo notification failed")


def get_dashboard_todos_summary(ctx: dict) -> dict:
	"""Return authorized Open, Due Today, Overdue, and Recently Assigned tasks for Dashboard."""
	empty = {
		"available": False,
		"can_open_todo": False,
		"open_tasks": [],
		"due_today_tasks": [],
		"overdue_tasks": [],
		"recent_assigned_tasks": [],
	}
	if not frappe.db.table_exists("ToDo"):
		return empty
	is_admin = ctx.get("role_mode") in ("admin", "super")
	perms = get_effective_doctype_permissions("ToDo", ctx=ctx)
	if not perms.get("read"):
		return {**empty, "available": True}
	from netryx.tenant_api.guards import get_user_assigned_modules

	assigned = set(get_user_assigned_modules(ctx["user"], ctx=ctx)) if not is_admin else {"To Do"}
	if not (is_admin or "To Do" in assigned):
		return {**empty, "available": True}

	can_scope_tenant = is_admin or not perms.get("if_owner")
	tenant_users = set(list_tenant_user_names(enabled_only=False))
	tenant_users.add(ctx["user"])

	raw_rows = frappe.get_all(
		"ToDo",
		fields=[
			"name",
			"description",
			"status",
			"priority",
			"date",
			"allocated_to",
			"owner",
			"assigned_by",
			"assigned_by_full_name",
			"reference_type",
			"reference_name",
			"creation",
			"modified",
		],
		order_by="modified desc",
		limit_page_length=200,
	)
	visible = []
	for r in raw_rows:
		owner = r.get("owner") or ""
		allocated = r.get("allocated_to") or ""
		if ctx.get("role_mode") == "super":
			allowed = True
		elif can_scope_tenant:
			allowed = (owner in tenant_users) or (allocated in tenant_users)
		else:
			allowed = (owner == ctx["user"]) or (allocated == ctx["user"])
		if allowed:
			visible.append(r)

	user_ids = sorted({
		u
		for r in visible
		for u in (r.get("allocated_to"), r.get("owner"), r.get("assigned_by"))
		if u
	})
	user_names = (
		{
			u.name: u.full_name or u.email or u.name
			for u in frappe.get_all("User", filters={"name": ["in", user_ids]}, fields=["name", "full_name", "email"])
		}
		if user_ids
		else {}
	)
	approval_map = _get_todo_approval_map([r["name"] for r in visible if r.get("name")])
	serialized = [
		_serialize_todo_row(r, user_names, approval_map, can_act_role=is_admin)
		for r in visible
	]

	today_iso = dt.date.today().isoformat()
	open_tasks = [
		t for t in serialized
		if t.get("status") == "Open" and t.get("approval_status") not in ("Pending Approval", "Rejected")
	]
	due_today_tasks = [t for t in open_tasks if t.get("date") == today_iso]
	overdue_tasks = [t for t in open_tasks if t.get("date") and t.get("date") < today_iso]
	recent_assigned = sorted(
		[t for t in serialized if is_admin or t.get("allocated_to") == ctx["user"]],
		key=lambda t: t.get("creation") or "",
		reverse=True,
	)[:6]

	return {
		"available": True,
		"can_open_todo": True,
		"open_tasks": open_tasks[:8],
		"due_today_tasks": due_today_tasks[:8],
		"overdue_tasks": overdue_tasks[:8],
		"recent_assigned_tasks": recent_assigned,
	}


def _get_latest_todo_approval(todo_name: str) -> dict | None:
	return _get_todo_approval_map([todo_name]).get(todo_name)


def _create_todo_approval_request(todo_doc, subject: str, ctx: dict) -> dict:
	"""Submit a newly created Staff ToDo into the existing Workflow & Approvals engine."""
	from netryx.workflow_engine.constants import (
		ACTION_APPROVE,
		ACTION_REJECT,
		LOG_DOCTYPE,
		REQUEST_DOCTYPE,
		REQUEST_PENDING,
		TASK_DOCTYPE,
		TASK_OPEN,
	)
	from netryx.workflow_engine.engine import log_event, notify

	tenant_users = list_tenant_user_names(enabled_only=True)
	approvers: list[str] = []
	if tenant_users:
		approvers = frappe.get_all(
			"Has Role",
			filters={
				"parenttype": "User",
				"parent": ["in", tenant_users],
				"role": ["in", list(TENANT_ADMIN_ROLES)],
			},
			pluck="parent",
		)
	approvers = sorted({u for u in approvers if u and u != ctx["user"]})
	if not approvers:
		approvers = ["Administrator"]

	stage_cfg = [
		{
			"number": 1,
			"stage_name": "Tenant Admin Approval",
			"approver_role": ROLE_TENANT_ADMIN,
			"approver_user": "",
			"min_approvals": 1,
			"sla_hours": 0,
			"allowed_actions": f"{ACTION_APPROVE}\n{ACTION_REJECT}",
			"escalation_role": "",
			"escalation_user": "",
		}
	]
	due_dt = f"{todo_doc.date} 23:59:59" if todo_doc.date else None
	req = frappe.get_doc({
		"doctype": REQUEST_DOCTYPE,
		"workflow_name": "Staff Task Approval",
		"trigger_event": "Task Creation",
		"reference_doctype": "ToDo",
		"reference_name": todo_doc.name,
		"document_title": subject[:140],
		"status": REQUEST_PENDING,
		"requested_by": ctx["user"],
		"requested_on": now_datetime(),
		"priority": _APPROVAL_PRIORITY_MAP.get(todo_doc.priority or "Medium", "Normal"),
		"current_stage": 1,
		"current_stage_name": "Tenant Admin Approval",
		"total_stages": 1,
		"stage_required_approvals": 1,
		"due_on": due_dt,
		"allow_self_approval": 0,
		"auto_proceed": 1,
		"stages_json": json.dumps(stage_cfg),
	}).insert(ignore_permissions=True)

	for approver in approvers:
		frappe.get_doc({
			"doctype": TASK_DOCTYPE,
			"approval_request": req.name,
			"reference_doctype": "ToDo",
			"reference_name": todo_doc.name,
			"workflow_name": req.workflow_name,
			"stage_number": 1,
			"stage_name": "Tenant Admin Approval",
			"assigned_to": approver,
			"assigned_role": ROLE_TENANT_ADMIN,
			"status": TASK_OPEN,
			"allowed_actions": f"{ACTION_APPROVE}\n{ACTION_REJECT}",
			"due_on": due_dt,
		}).insert(ignore_permissions=True)

	if frappe.db.table_exists(LOG_DOCTYPE):
		log_event("Requested", request=req, new_status=REQUEST_PENDING, comments=f"Task created by {ctx['user']}")
	notify(approvers, f"Task approval needed: {subject[:100]}", req)
	return {"name": req.name, "status": req.status}


@frappe.whitelist(methods=["GET"])
def get_todo_approval_setting() -> dict:
	"""Return whether Staff To Do creation requires Tenant Admin approval."""
	require_tenant_member()
	return {"require_approval": _is_todo_approval_required()}


@frappe.whitelist(methods=["POST"])
def set_todo_approval_setting(require_approval: int | bool | str) -> dict:
	"""Enable or disable mandatory Tenant Admin approval for Staff To Do creation."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="update task approval settings")
	flag = str(require_approval).strip().lower() in ("1", "true", "yes", "on")
	from frappe import defaults as frappe_defaults

	frappe_defaults.set_default(TODO_APPROVAL_KEY, "1" if flag else "0", parent="__default", parenttype="__default")
	record_admin_audit(
		"Workflows",
		"Task Approval Setting Updated",
		f"Set Staff To Do approval required = {flag}",
		target=TODO_APPROVAL_KEY,
	)
	frappe.db.commit()
	return {"require_approval": flag}


def _safe_csv_cell(val: object) -> str:
	text = "" if val is None else str(val)
	if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
		return f"'{text}"
	return text


@frappe.whitelist(methods=["GET"])
def get_workspace_items(
	module: str,
	limit: int = 50,
	status: str | None = None,
	priority: str | None = None,
	approval_status: str | None = None,
	search: str | None = None,
	start_date: str | None = None,
	end_date: str | None = None,
	event_type: str | None = None,
) -> dict:
	"""Return real, user-scoped records for To Do, Calendar, or Files modules."""
	key = (module or "").strip().lower()
	if key not in _WORKSPACE_MODULE_MAP:
		frappe.throw(_("Invalid workspace module: {0}").format(module), frappe.ValidationError)

	required_module = (
		("Calendar", "Event") if key == "calendar" else _WORKSPACE_MODULE_MAP[key]
	)
	ctx = require_module_access(required_module)
	user = ctx["user"]
	is_admin = ctx["role_mode"] in ("admin", "super")
	clean_limit = max(1, min(int(limit or 50), 100))

	if key == "todo":
		if not frappe.db.table_exists("ToDo"):
			return {"module": key, "available": False, "rows": [], "total": 0, "permissions": {}, "assignable_users": []}
		perms = require_doctype_permission("ToDo", "read", ctx=ctx)
		can_scope_tenant = is_admin or not perms.get("if_owner")

		filters: dict = {}
		if status and status.strip():
			clean_status = status.strip()
			if clean_status not in _TODO_STATUSES:
				frappe.throw(_("Invalid status filter."), frappe.ValidationError)
			filters["status"] = clean_status
		if priority and priority.strip():
			clean_priority = priority.strip()
			if clean_priority not in _TODO_PRIORITIES:
				frappe.throw(_("Invalid priority filter."), frappe.ValidationError)
			filters["priority"] = clean_priority

		# Enforce strict tenant & user isolation regardless of Frappe's default 'All' ToDo rule.
		raw_rows = frappe.get_all(
			"ToDo",
			filters=filters or None,
			fields=[
				"name",
				"description",
				"status",
				"priority",
				"date",
				"allocated_to",
				"owner",
				"assigned_by",
				"assigned_by_full_name",
				"reference_type",
				"reference_name",
				"creation",
				"modified",
			],
			order_by="modified desc",
			limit_page_length=max(clean_limit * 4, 200),
		)
		tenant_users = set(list_tenant_user_names(enabled_only=False))
		tenant_users.add(user)
		visible_raw = []
		clean_search = (search or "").strip().lower()
		for r in raw_rows:
			owner = r.get("owner") or ""
			allocated = r.get("allocated_to") or ""
			if ctx["role_mode"] == "super":
				allowed = True
			elif can_scope_tenant:
				allowed = (owner in tenant_users) or (allocated in tenant_users)
			else:
				allowed = (owner == user) or (allocated == user)
			if not allowed:
				continue
			if clean_search:
				subj, body = _split_todo_description(r.get("description"))
				haystack = f"{r.get('name', '')} {subj} {body} {allocated} {owner}".lower()
				if clean_search not in haystack:
					continue
			visible_raw.append(r)

		all_visible_names = [r["name"] for r in visible_raw if r.get("name")]
		approval_map = _get_todo_approval_map(all_visible_names)

		# Compute accurate counts across all visible records before approval_status filter.
		counts = {"all": len(visible_raw), "open": 0, "pending_approval": 0, "approved": 0, "rejected": 0, "completed": 0}
		for r in visible_raw:
			ap_st = (approval_map.get(r["name"]) or {}).get("status") or ""
			if ap_st == "Pending":
				counts["pending_approval"] += 1
			elif ap_st == "Rejected":
				counts["rejected"] += 1
			else:
				if ap_st == "Approved":
					counts["approved"] += 1
				if r.get("status") == "Open":
					counts["open"] += 1
				elif r.get("status") == "Closed":
					counts["completed"] += 1

		clean_ap_filter = (approval_status or "").strip()
		if clean_ap_filter:
			filtered_raw = []
			for r in visible_raw:
				ap_st = (approval_map.get(r["name"]) or {}).get("status") or ""
				label = "Pending Approval" if ap_st == "Pending" else (ap_st if ap_st in ("Approved", "Rejected") else "Not Required")
				if label == clean_ap_filter:
					filtered_raw.append(r)
			visible_raw = filtered_raw

		visible_raw = visible_raw[:clean_limit]
		user_ids = sorted({
			u
			for r in visible_raw
			for u in (r.get("allocated_to"), r.get("owner"), r.get("assigned_by"))
			if u
		})
		user_names = (
			{
				row.name: row.full_name or row.email or row.name
				for row in frappe.get_all(
					"User",
					filters={"name": ["in", user_ids]},
					fields=["name", "full_name", "email"],
				)
			}
			if user_ids
			else {}
		)
		pending_req_names = [
			approval_map[r["name"]]["name"]
			for r in visible_raw
			if r.get("name") in approval_map and approval_map[r["name"]].get("status") == "Pending"
		]
		task_map = _get_open_approval_task_map(pending_req_names, user) if is_admin else {}
		rows = [
			_serialize_todo_row(r, user_names, approval_map, task_map, can_act_role=is_admin)
			for r in visible_raw
		]

		if can_scope_tenant:
			active_ids = list_tenant_user_names(enabled_only=True)
			if user not in active_ids:
				active_ids.append(user)
			assignable_rows = frappe.get_all(
				"User",
				filters={"name": ["in", active_ids], "enabled": 1},
				fields=["name", "full_name", "email"],
				order_by="full_name asc",
			)
			assignable_users = [
				{"name": u.name, "full_name": u.full_name or u.email or u.name, "email": u.email or u.name}
				for u in assignable_rows
			]
		else:
			assignable_users = [
				{
					"name": user,
					"full_name": (ctx.get("account") or {}).get("full_name") or user,
					"email": (ctx.get("account") or {}).get("email") or user,
				}
			]

		return {
			"module": key,
			"available": True,
			"rows": rows,
			"total": len(rows),
			"counts": counts,
			"is_admin": is_admin,
			"can_assign_others": bool(can_scope_tenant),
			"permissions": perms,
			"assignable_users": assignable_users,
			"require_approval": _is_todo_approval_required(),
		}

	if key == "calendar":
		if not frappe.db.table_exists("Event"):
			return {"module": key, "available": False, "rows": [], "total": 0, "permissions": {}, "assignable_users": []}
		perms = require_doctype_permission("Event", "read", ctx=ctx)

		filters: dict = {}
		if status and status.strip():
			clean_status = status.strip()
			if clean_status not in _EVENT_STATUSES:
				frappe.throw(_("Invalid event status filter."), frappe.ValidationError)
			filters["status"] = clean_status
		if event_type and event_type.strip():
			clean_type = event_type.strip()
			if clean_type not in _EVENT_TYPES:
				frappe.throw(_("Invalid event type filter."), frappe.ValidationError)
			filters["event_type"] = clean_type

		range_start = _parse_event_datetime(start_date, "Start date", required=False)
		range_end = _parse_event_datetime(end_date, "End date", required=False)
		if range_end and range_end.hour == 0 and range_end.minute == 0 and range_end.second == 0 and end_date and len(str(end_date).strip()) == 10:
			range_end = range_end.replace(hour=23, minute=59, second=59)

		raw_rows = frappe.get_all(
			"Event",
			filters=filters or None,
			fields=[
				"name",
				"subject",
				"description",
				"event_category",
				"event_type",
				"starts_on",
				"ends_on",
				"all_day",
				"status",
				"location",
				"google_meet_link",
				"send_reminder",
				"owner",
				"creation",
				"modified",
			],
			order_by="starts_on asc",
			limit_page_length=max(clean_limit * 4, 200),
		)
		tenant_users = set(list_tenant_user_names(enabled_only=False))
		tenant_users.add(user)
		detailed_part_map = _get_event_participants_detailed_map([r["name"] for r in raw_rows if r.get("name")])
		part_map = {ev: [p["user"] for p in items] for ev, items in detailed_part_map.items()}
		clean_search = (search or "").strip().lower()

		visible_raw = []
		for r in raw_rows:
			participants = part_map.get(r.get("name") or "", [])
			if not _event_is_visible(r, participants, ctx, tenant_users):
				continue
			ev_start = _parse_event_datetime(r.get("starts_on"), "Event start", required=False)
			ev_end = _parse_event_datetime(r.get("ends_on"), "Event end", required=False) or ev_start
			if range_start and ev_end and ev_end < range_start:
				continue
			if range_end and ev_start and ev_start > range_end:
				continue
			if clean_search:
				loc = str(r.get("location") or r.get("google_meet_link") or "")
				haystack = f"{r.get('name', '')} {r.get('subject', '')} {_strip_html(r.get('description'))} {loc} {r.get('owner', '')} {' '.join(participants)}".lower()
				if clean_search not in haystack:
					continue
			visible_raw.append(r)

		visible_raw = visible_raw[:clean_limit]
		user_ids = sorted({
			uid
			for r in visible_raw
			for uid in ([r.get("owner")] + part_map.get(r.get("name") or "", []))
			if uid
		})
		user_names = (
			{
				u.name: u.full_name or u.email or u.name
				for u in frappe.get_all(
					"User",
					filters={"name": ["in", user_ids]},
					fields=["name", "full_name", "email"],
				)
			}
			if user_ids
			else {}
		)
		rows = [
			_serialize_event_row(r, detailed_part_map.get(r.get("name") or "", []), user_names, ctx, tenant_users, perms)
			for r in visible_raw
		]

		active_ids = list_tenant_user_names(enabled_only=True)
		if user not in active_ids:
			active_ids.append(user)
		assignable_rows = frappe.get_all(
			"User",
			filters={"name": ["in", active_ids], "enabled": 1},
			fields=["name", "full_name", "email"],
			order_by="full_name asc",
		)
		assignable_users = [
			{"name": u.name, "full_name": u.full_name or u.email or u.name, "email": u.email or u.name}
			for u in assignable_rows
		]

		return {
			"module": key,
			"available": True,
			"rows": rows,
			"total": len(rows),
			"is_admin": is_admin,
			"permissions": perms,
			"assignable_users": assignable_users,
		}

	# Files module: never expose another user's private files to Staff.
	if not frappe.db.table_exists("File"):
		return {"module": key, "available": False, "rows": [], "total": 0}
	or_filters = None if is_admin else [
		["File", "is_private", "=", 0],
		["File", "owner", "=", user],
	]
	rows = frappe.get_all(
		"File",
		filters={"is_folder": 0},
		or_filters=or_filters,
		fields=["name", "file_name", "file_url", "file_size", "is_private", "attached_to_doctype", "owner", "creation"],
		order_by="creation desc",
		limit_page_length=clean_limit,
	)
	for r in rows:
		r["creation"] = str(r["creation"]) if r.get("creation") else ""
		r["file_size"] = int(r.get("file_size") or 0)
	return {"module": key, "available": True, "rows": rows, "total": len(rows)}


@frappe.whitelist(methods=["GET"])
def get_sales_overview(search: str | None = None, limit: int = 25) -> dict:
	"""Return real Sales Department data gated by BOTH module access AND live DocPerm."""
	ctx = require_module_access("Sales", allow_sales_role=True)
	perms = require_doctype_permission("Netryx Customer", "read", ctx=ctx)

	clean_limit = max(1, min(int(limit or 25), 100))
	clean_search = (search or "").strip()[:100]
	is_staff = ctx.get("role_mode") == "staff"
	owner_filter = {"owner": ctx["user"]} if (is_staff and perms.get("if_owner")) else {}

	customers_available = bool(frappe.db.exists("DocType", "Netryx Customer"))
	customers: list[dict] = []
	total_customers = 0
	active_customers = 0
	if customers_available:
		total_customers = frappe.db.count("Netryx Customer", owner_filter or None)
		active_customers = frappe.db.count("Netryx Customer", {**owner_filter, "status": "Active"})
		or_filters = None
		if clean_search:
			escaped = clean_search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
			pat = f"%{escaped}%"
			or_filters = [
				["Netryx Customer", "customer_code", "like", pat],
				["Netryx Customer", "customer_name", "like", pat],
				["Netryx Customer", "email", "like", pat],
			]
		customers = frappe.get_all(
			"Netryx Customer",
			filters=owner_filter or None,
			or_filters=or_filters,
			fields=[
				"name",
				"customer_code",
				"customer_name",
				"status",
				"email",
				"phone",
				"credit_limit",
				"payment_terms_days",
				"tax_id",
				"billing_address",
				"shipping_address",
				"notes",
				"owner",
				"modified",
			],
			order_by="modified desc",
			limit_page_length=clean_limit,
		)
		for row in customers:
			row["credit_limit"] = flt(row.get("credit_limit"))
			row["modified"] = str(row.get("modified") or "")

	quotation_available = bool(frappe.db.exists("DocType", "Quotation"))
	quotation_perms = get_effective_doctype_permissions("Quotation", ctx=ctx) if quotation_available else {}
	quotations: list[dict] = []
	quotation_msg = ""
	if not quotation_available:
		quotation_msg = "Quotation DocType is not installed on this site."
	elif not quotation_perms.get("read"):
		quotation_msg = "Read permission on Quotation is not enabled for your role."
	else:
		quotations = frappe.get_list(
			"Quotation",
			fields=["name", "party_name", "transaction_date", "status", "currency", "grand_total"],
			order_by="modified desc",
			limit_page_length=clean_limit,
		)
		for q in quotations:
			q["transaction_date"] = str(q.get("transaction_date") or "")
			q["grand_total"] = flt(q.get("grand_total"))

	sales_order_available = bool(frappe.db.exists("DocType", "Sales Order"))
	so_perms = get_effective_doctype_permissions("Sales Order", ctx=ctx) if sales_order_available else {}
	sales_orders: list[dict] = []
	so_msg = ""
	if not sales_order_available:
		so_msg = "Sales Order DocType is not installed on this site."
	elif not so_perms.get("read"):
		so_msg = "Read permission on Sales Order is not enabled for your role."
	else:
		sales_orders = frappe.get_list(
			"Sales Order",
			fields=["name", "customer", "customer_name", "transaction_date", "status", "currency", "grand_total"],
			order_by="modified desc",
			limit_page_length=clean_limit,
		)
		for s in sales_orders:
			s["transaction_date"] = str(s.get("transaction_date") or "")
			s["grand_total"] = flt(s.get("grand_total"))

	show_report = bool(perms.get("report"))
	return {
		"permissions": perms,
		"can_edit": bool(perms.get("write") or perms.get("create")),
		"kpis": {
			"total_customers": total_customers if show_report else None,
			"active_customers": active_customers if show_report else None,
			"quotations_count": (
				len(quotations) if (quotation_available and quotation_perms.get("read") and show_report) else None
			),
			"sales_orders_count": (
				len(sales_orders) if (sales_order_available and so_perms.get("read") and show_report) else None
			),
		},
		"customers": {
			"available": customers_available,
			"rows": customers,
		},
		"quotations": {
			"available": quotation_available and bool(quotation_perms.get("read")),
			"installed": quotation_available,
			"rows": quotations,
			"message": quotation_msg,
		},
		"sales_orders": {
			"available": sales_order_available and bool(so_perms.get("read")),
			"installed": sales_order_available,
			"rows": sales_orders,
			"message": so_msg,
		},
	}


@frappe.whitelist(methods=["GET"])
def export_sales_customers_csv(search: str | None = None) -> dict:
	"""Export Sales Customer list as formula-safe CSV (requires Read + Export permissions)."""
	ctx = require_module_access("Sales", allow_sales_role=True)
	perms = require_doctype_permission("Netryx Customer", "read", ctx=ctx)
	require_doctype_permission("Netryx Customer", "export", ctx=ctx)

	is_staff = ctx.get("role_mode") == "staff"
	owner_filter = {"owner": ctx["user"]} if (is_staff and perms.get("if_owner")) else {}
	or_filters = None
	clean_search = (search or "").strip()[:100]
	if clean_search:
		escaped = clean_search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
		pat = f"%{escaped}%"
		or_filters = [
			["Netryx Customer", "customer_code", "like", pat],
			["Netryx Customer", "customer_name", "like", pat],
			["Netryx Customer", "email", "like", pat],
		]

	rows = frappe.get_all(
		"Netryx Customer",
		filters=owner_filter or None,
		or_filters=or_filters,
		fields=[
			"customer_code",
			"customer_name",
			"status",
			"email",
			"phone",
			"credit_limit",
			"payment_terms_days",
			"tax_id",
		],
		order_by="modified desc",
		limit_page_length=2000,
	)
	headers = ["Customer Code", "Customer Name", "Status", "Email", "Phone", "Credit Limit", "Payment Terms (Days)", "Tax ID"]
	buf = io.StringIO()
	writer = csv.writer(buf)
	writer.writerow(headers)
	for r in rows:
		writer.writerow([
			_safe_csv_cell(r.get("customer_code")),
			_safe_csv_cell(r.get("customer_name")),
			_safe_csv_cell(r.get("status")),
			_safe_csv_cell(r.get("email")),
			_safe_csv_cell(r.get("phone")),
			_safe_csv_cell(flt(r.get("credit_limit"))),
			_safe_csv_cell(r.get("payment_terms_days")),
			_safe_csv_cell(r.get("tax_id")),
		])
	return {"filename": "sales-customers.csv", "csv": buf.getvalue(), "count": len(rows)}


@frappe.whitelist(methods=["POST"])
def save_todo(
	subject: str,
	description: str | None = None,
	date: str | None = None,
	priority: str = "Medium",
	status: str = "Open",
	allocated_to: str | None = None,
	name: str | None = None,
	request_approval: int | bool | str = 0,
) -> dict:
	"""Create or update a Frappe ToDo record with module, role-perm, and tenant isolation."""
	ctx = require_module_access("To Do")
	require_active_entitlement(ctx, action="manage To Do tasks")
	user = ctx["user"]
	is_admin = ctx["role_mode"] in ("admin", "super")

	clean_priority = (priority or "Medium").strip()
	if clean_priority not in _TODO_PRIORITIES:
		frappe.throw(_("Priority must be High, Medium, or Low."), frappe.ValidationError)
	clean_status = (status or "Open").strip()
	if clean_status not in _TODO_STATUSES:
		frappe.throw(_("Status must be Open, Closed, or Cancelled."), frappe.ValidationError)
	clean_date = _validate_todo_date(date)
	full_description = _compose_todo_description(subject, description)

	clean_name = (name or "").strip() if isinstance(name, str) else ""
	perms = require_doctype_permission("ToDo", "write" if clean_name else "create", ctx=ctx)
	can_assign_others = is_admin or not perms.get("if_owner")

	target_assignee = (allocated_to or user).strip()
	if can_assign_others:
		allowed_users = set(list_tenant_user_names(enabled_only=True))
		allowed_users.add(user)
		if target_assignee not in allowed_users:
			frappe.throw(_("Selected assignee is not an active user in this tenant."), frappe.PermissionError)
	else:
		if target_assignee != user:
			frappe.throw(_("Your role only allows assigning To Do tasks to yourself."), frappe.PermissionError)

	requested_by_user = _parse_bool_flag(request_approval)
	if clean_name:
		if not frappe.db.exists("ToDo", clean_name):
			frappe.throw(_("Task not found."), frappe.DoesNotExistError)
		doc = frappe.get_doc("ToDo", clean_name)
		if not _can_access_todo_record(doc, ctx, perms=perms):
			frappe.throw(_("You do not have permission to modify this task."), frappe.PermissionError)
		prev_subject, prev_body = _split_todo_description(doc.description)
		prev_priority = doc.priority or "Medium"
		prev_date = str(doc.date) if doc.date else None
		prev_assignee = doc.allocated_to or ""
		prev_status = doc.status or "Open"
		latest_ap = _get_latest_todo_approval(doc.name)
		submit_new_approval = False
		if latest_ap and latest_ap.get("status") in ("Pending", "Rejected"):
			clean_status = doc.status
		elif (not is_admin) and requested_by_user and (not latest_ap or latest_ap.get("status") != "Approved"):
			clean_status = "Cancelled"
			submit_new_approval = True
		doc.description = full_description
		doc.priority = clean_priority
		doc.status = clean_status
		doc.date = clean_date
		doc.allocated_to = target_assignee
		doc.save(ignore_permissions=True)
		new_subj, new_body = _split_todo_description(full_description)
		if submit_new_approval:
			_create_todo_approval_request(doc, new_subj or doc.name, ctx)
		elif prev_status != "Cancelled" and clean_status == "Cancelled":
			_notify_todo_assignee(
				target_assignee, new_subj or doc.name, doc.name, user, "Cancelled",
				due_date=clean_date, priority=clean_priority, description=new_body,
			)
		elif prev_assignee != target_assignee:
			_publish_todo_realtime([prev_assignee], doc.name, "Reassigned")
			_notify_todo_assignee(
				target_assignee, new_subj or doc.name, doc.name, user, "Reassigned",
				due_date=clean_date, priority=clean_priority, description=new_body,
			)
		elif (
			prev_subject != new_subj
			or prev_body != new_body
			or prev_date != clean_date
			or prev_priority != clean_priority
		):
			_notify_todo_assignee(
				target_assignee, new_subj or doc.name, doc.name, user, "Updated",
				due_date=clean_date, priority=clean_priority, description=new_body,
			)
	else:
		needs_approval = (not is_admin) and (_is_todo_approval_required() or requested_by_user)
		doc = frappe.get_doc({
			"doctype": "ToDo",
			"description": full_description,
			"priority": clean_priority,
			# Pending tasks stay inactive (Cancelled) until Tenant Admin approves them.
			"status": "Cancelled" if needs_approval else clean_status,
			"date": clean_date,
			"allocated_to": target_assignee,
			"assigned_by": user,
		})
		doc.insert(ignore_permissions=True)
		clean_subj, clean_body = _split_todo_description(full_description)
		if needs_approval:
			_create_todo_approval_request(doc, clean_subj or doc.name, ctx)
		elif target_assignee != user:
			_notify_todo_assignee(
				target_assignee, clean_subj or doc.name, doc.name, user, "Assigned",
				due_date=clean_date, priority=clean_priority, description=clean_body,
			)

	frappe.db.commit()
	u_ids = [u for u in (doc.allocated_to, doc.owner, doc.assigned_by) if u]
	u_names = (
		{
			row.name: row.full_name or row.email or row.name
			for row in frappe.get_all("User", filters={"name": ["in", u_ids]}, fields=["name", "full_name", "email"])
		}
		if u_ids
		else {}
	)
	ap_map = _get_todo_approval_map([doc.name])
	req_ids = [ap_map[doc.name]["name"]] if (doc.name in ap_map and ap_map[doc.name].get("status") == "Pending") else []
	t_map = _get_open_approval_task_map(req_ids, user) if is_admin else {}
	return _serialize_todo_row(doc.as_dict(), u_names, ap_map, t_map, can_act_role=is_admin)


@frappe.whitelist(methods=["POST"])
def set_todo_status(name: str, status: str) -> dict:
	"""Update status (Open / Closed / Cancelled) on an authorized Frappe ToDo task."""
	ctx = require_module_access("To Do")
	require_active_entitlement(ctx, action="update To Do status")
	perms = require_doctype_permission("ToDo", "write", ctx=ctx)

	clean_name = (name or "").strip() if isinstance(name, str) else ""
	if not clean_name or not frappe.db.exists("ToDo", clean_name):
		frappe.throw(_("Task not found."), frappe.DoesNotExistError)
	clean_status = (status or "").strip()
	if clean_status not in _TODO_STATUSES:
		frappe.throw(_("Status must be Open, Closed, or Cancelled."), frappe.ValidationError)

	doc = frappe.get_doc("ToDo", clean_name)
	if not _can_access_todo_record(doc, ctx, perms=perms):
		frappe.throw(_("You do not have permission to modify this task."), frappe.PermissionError)

	latest_ap = _get_latest_todo_approval(doc.name)
	if latest_ap and latest_ap.get("status") == "Pending":
		frappe.throw(_("This task is pending Tenant Admin approval and cannot be activated or completed yet."), frappe.ValidationError)
	if latest_ap and latest_ap.get("status") == "Rejected":
		frappe.throw(_("This task was rejected and cannot be marked active or completed."), frappe.ValidationError)

	prev_status = doc.status
	doc.status = clean_status
	doc.save(ignore_permissions=True)
	if prev_status != "Cancelled" and clean_status == "Cancelled" and doc.allocated_to:
		subj, body = _split_todo_description(doc.description)
		_notify_todo_assignee(
			doc.allocated_to, subj or doc.name, doc.name, ctx["user"], "Cancelled",
			due_date=str(doc.date) if doc.date else None, priority=doc.priority or "Medium", description=body,
		)
	else:
		_publish_todo_realtime([doc.allocated_to, doc.owner], doc.name, "StatusChanged")
	frappe.db.commit()
	return {"name": doc.name, "status": doc.status}


def _format_event_when(starts_on: object, ends_on: object = None, all_day: int = 0) -> str:
	start_dt = _parse_event_datetime(starts_on, "Start", required=False)
	if not start_dt:
		return ""
	if all_day:
		return f"{start_dt.strftime('%Y-%m-%d')} (All day)"
	end_dt = _parse_event_datetime(ends_on, "End", required=False)
	if end_dt and end_dt.date() == start_dt.date():
		return f"{start_dt.strftime('%Y-%m-%d %H:%M')}–{end_dt.strftime('%H:%M')}"
	if end_dt:
		return f"{start_dt.strftime('%Y-%m-%d %H:%M')} → {end_dt.strftime('%Y-%m-%d %H:%M')}"
	return start_dt.strftime("%Y-%m-%d %H:%M")


def _publish_event_realtime(users: list[str], event_name: str, action: str) -> None:
	pub = getattr(frappe, "publish_realtime", None)
	if not callable(pub):
		return
	for target in {u for u in users if u}:
		try:
			pub(
				"netryx_event_updated",
				{"event": event_name, "action": action},
				user=target,
				after_commit=True,
			)
		except Exception:
			pass


def _notify_event_participants(
	users: list[str],
	subject: str,
	event_name: str,
	actor: str,
	action: str,
	*,
	starts_on: object = None,
	ends_on: object = None,
	all_day: int = 0,
	location: str = "",
) -> None:
	_publish_event_realtime(users, event_name, action)
	if not users or not frappe.db.table_exists("Notification Log"):
		return
	actor_name = frappe.db.get_value("User", actor, "full_name") or actor
	when_str = _format_event_when(starts_on, ends_on, all_day)
	label_map = {
		"Invited": "Event Invited",
		"Updated": "Event Updated",
		"Cancelled": "Event Cancelled",
	}
	prefix = label_map.get(action, f"Event {action}")
	notif_subject = f"{prefix}: {subject}" + (f" ({when_str})" if when_str else "")
	notif_subject = notif_subject[:140]
	desc_parts = [f"Event: {subject}", f"Organizer: {actor_name}"]
	if when_str:
		desc_parts.append(f"When: {when_str}")
	if location:
		desc_parts.append(f"Location: {location}")
	description = " | ".join(desc_parts)

	for target in {u for u in users if u}:
		if target == actor:
			continue
		# Prevent duplicate unread notifications for the same event + action + subject.
		if frappe.db.exists(
			"Notification Log",
			{
				"for_user": target,
				"document_type": "Event",
				"document_name": event_name,
				"subject": notif_subject,
				"read": 0,
			},
		):
			continue
		try:
			frappe.get_doc({
				"doctype": "Notification Log",
				"for_user": target,
				"from_user": actor,
				"type": "Alert",
				"subject": notif_subject,
				"description": description,
				"document_type": "Event",
				"document_name": event_name,
			}).insert(ignore_permissions=True)
		except Exception:
			frappe.log_error("Netryx event notification failed")


def _get_user_email_map(user_ids: list[str]) -> dict[str, str]:
	clean = sorted({u for u in user_ids if u})
	if not clean:
		return {}
	return {
		u.name: (u.email or u.name)
		for u in frappe.get_all("User", filters={"name": ["in", clean]}, fields=["name", "email"])
	}


def get_dashboard_events_summary(ctx: dict) -> dict:
	"""Return authorized Today, Upcoming, Pending Invitation, and Recent events for Dashboard."""
	if not frappe.db.table_exists("Event"):
		return {
			"available": False,
			"can_open_calendar": False,
			"today_events": [],
			"upcoming_events": [],
			"pending_invitations": [],
			"recent_events": [],
		}
	is_admin = ctx.get("role_mode") in ("admin", "super")
	perms = get_effective_doctype_permissions("Event", ctx=ctx)
	if not perms.get("read"):
		return {
			"available": True,
			"can_open_calendar": False,
			"today_events": [],
			"upcoming_events": [],
			"pending_invitations": [],
			"recent_events": [],
		}
	from netryx.tenant_api.guards import get_user_assigned_modules

	assigned = set(get_user_assigned_modules(ctx["user"], ctx=ctx)) if not is_admin else {"Calendar"}
	can_open_calendar = is_admin or bool(assigned.intersection({"Calendar", "Event"}))

	raw_rows = frappe.get_all(
		"Event",
		fields=[
			"name",
			"subject",
			"description",
			"event_category",
			"event_type",
			"starts_on",
			"ends_on",
			"all_day",
			"status",
			"location",
			"google_meet_link",
			"send_reminder",
			"owner",
			"creation",
			"modified",
		],
		order_by="starts_on asc",
		limit_page_length=200,
	)
	tenant_users = set(list_tenant_user_names(enabled_only=False))
	tenant_users.add(ctx["user"])
	detailed_map = _get_event_participants_detailed_map([r["name"] for r in raw_rows if r.get("name")])

	visible_rows = []
	for r in raw_rows:
		part_items = detailed_map.get(r.get("name") or "", [])
		part_ids = [p["user"] for p in part_items]
		if _event_is_visible(r, part_ids, ctx, tenant_users):
			visible_rows.append((r, part_items))

	user_ids = sorted({
		uid
		for r, parts in visible_rows
		for uid in ([r.get("owner")] + [p["user"] for p in parts])
		if uid
	})
	user_names = (
		{
			u.name: u.full_name or u.email or u.name
			for u in frappe.get_all("User", filters={"name": ["in", user_ids]}, fields=["name", "full_name", "email"])
		}
		if user_ids
		else {}
	)
	serialized = [
		_serialize_event_row(r, parts, user_names, ctx, tenant_users, perms)
		for r, parts in visible_rows
	]

	today = dt.date.today()
	today_start = dt.datetime.combine(today, dt.time.min)
	today_end = dt.datetime.combine(today, dt.time.max)

	today_events: list[dict] = []
	upcoming_events: list[dict] = []
	pending_invitations: list[dict] = []
	for ev in serialized:
		ev_start = _parse_event_datetime(ev.get("starts_on"), "Event start", required=False)
		ev_end = _parse_event_datetime(ev.get("ends_on"), "Event end", required=False) or ev_start
		if ev.get("status") != "Cancelled" and ev_start and ev_end:
			if ev_start <= today_end and ev_end >= today_start:
				today_events.append(ev)
			elif ev_start > today_end:
				upcoming_events.append(ev)
		if (
			ev.get("status") == "Open"
			and ev.get("is_participant")
			and ev.get("owner") != ctx["user"]
			and not ev.get("my_attending")
		):
			pending_invitations.append(ev)

	recent_events = sorted(serialized, key=lambda e: e.get("creation") or "", reverse=True)[:6]
	return {
		"available": True,
		"can_open_calendar": can_open_calendar,
		"today_events": today_events[:8],
		"upcoming_events": upcoming_events[:8],
		"pending_invitations": pending_invitations[:8],
		"recent_events": recent_events,
	}


@frappe.whitelist(methods=["POST"])
def respond_to_event_invitation(name: str, attending: str) -> dict:
	"""Allow an invited tenant participant to accept, decline, or mark Maybe on an event."""
	ctx = require_module_access(("Calendar", "Event"))
	require_active_entitlement(ctx, action="respond to event invitation")
	clean_name = (name or "").strip() if isinstance(name, str) else ""
	if not clean_name or not frappe.db.exists("Event", clean_name):
		frappe.throw(_("Event not found."), frappe.DoesNotExistError)
	clean_attending = (attending or "").strip()
	if clean_attending not in ("Yes", "No", "Maybe"):
		frappe.throw(_("Response must be Yes, No, or Maybe."), frappe.ValidationError)

	doc = frappe.get_doc("Event", clean_name)
	tenant_users_all = set(list_tenant_user_names(enabled_only=False))
	tenant_users_all.add(ctx["user"])
	detailed = _get_event_participants_detailed_map([doc.name]).get(doc.name, [])
	if not _event_is_visible(doc.as_dict(), [p["user"] for p in detailed], ctx, tenant_users_all):
		frappe.throw(_("You do not have permission to access this event."), frappe.PermissionError)

	matched = None
	user_email = str((ctx.get("account") or {}).get("email") or ctx["user"]).strip().lower()
	for row in doc.get("event_participants") or []:
		ref_match = row.reference_doctype == "User" and row.reference_docname == ctx["user"]
		email_match = bool(row.email) and str(row.email).strip().lower() == user_email
		if ref_match or email_match:
			matched = row
			break
	if not matched:
		frappe.throw(_("You are not listed as a participant on this event."), frappe.PermissionError)

	matched.attending = clean_attending
	doc.save(ignore_permissions=True)
	_publish_event_realtime([doc.owner, ctx["user"]], doc.name, "Responded")
	frappe.db.commit()
	return {"name": doc.name, "attending": clean_attending}


@frappe.whitelist(methods=["POST"])
def save_event(
	subject: str,
	starts_on: str,
	ends_on: str | None = None,
	event_type: str = "Public",
	event_category: str = "Event",
	description: str | None = None,
	location: str | None = None,
	all_day: int | bool | str = 0,
	send_reminder: int | bool | str = 1,
	status: str = "Open",
	participants: str | list | None = None,
	name: str | None = None,
) -> dict:
	"""Create or update a Frappe Event record with live DocPerm and tenant isolation."""
	ctx = require_module_access(("Calendar", "Event"))
	require_active_entitlement(ctx, action="manage calendar events")
	user = ctx["user"]

	clean_name = (name or "").strip() if isinstance(name, str) else ""
	perms = require_doctype_permission("Event", "write" if clean_name else "create", ctx=ctx)

	clean_subject = (subject or "").strip()[:200]
	if not clean_subject:
		frappe.throw(_("Event subject is required."), frappe.ValidationError)

	clean_type = (event_type or "Public").strip()
	if clean_type not in _EVENT_TYPES:
		frappe.throw(_("Event type must be Public or Private."), frappe.ValidationError)

	clean_category = (event_category or "Event").strip()
	if clean_category not in _EVENT_CATEGORIES:
		frappe.throw(_("Invalid event category."), frappe.ValidationError)

	clean_status = (status or "Open").strip()
	if clean_status not in _EVENT_STATUSES:
		frappe.throw(_("Event status must be Open, Completed, Closed, or Cancelled."), frappe.ValidationError)

	is_all_day = _parse_bool_flag(all_day)
	reminder_flag = 1 if _parse_bool_flag(send_reminder) else 0
	clean_location = _validate_event_location(location)
	clean_description = (description or "").strip()[:4000]

	start_dt = _parse_event_datetime(starts_on, "Start date and time", required=True)
	end_dt = _parse_event_datetime(ends_on, "End date and time", required=False)
	if is_all_day and start_dt:
		start_dt = start_dt.replace(hour=0, minute=0, second=0, microsecond=0)
		end_dt = (end_dt or start_dt).replace(hour=23, minute=59, second=59, microsecond=0)
	if end_dt and start_dt and end_dt < start_dt:
		frappe.throw(_("End date and time cannot be before start date and time."), frappe.ValidationError)

	active_tenant_users = set(list_tenant_user_names(enabled_only=True))
	active_tenant_users.add(user)
	participant_users = _parse_event_participants(participants, active_tenant_users)

	tenant_users_all = set(list_tenant_user_names(enabled_only=False))
	tenant_users_all.add(user)
	email_map = _get_user_email_map(participant_users)
	previous_participants: list[str] = []

	if clean_name:
		if not frappe.db.exists("Event", clean_name):
			frappe.throw(_("Event not found."), frappe.DoesNotExistError)
		doc = frappe.get_doc("Event", clean_name)
		existing_part_users = [
			p["user"]
			for p in _get_event_participants_detailed_map([doc.name]).get(doc.name, [])
		]
		previous_participants = list(existing_part_users)
		if not _can_modify_event(doc, existing_part_users, ctx, tenant_users_all):
			frappe.throw(_("You do not have permission to modify this event."), frappe.PermissionError)

		prev_status = doc.status or "Open"
		prev_start = _parse_event_datetime(doc.starts_on, "Start", required=False)
		prev_end = _parse_event_datetime(doc.ends_on, "End", required=False)
		details_changed = (
			(doc.subject or "").strip() != clean_subject
			or (doc.event_type or "Public") != clean_type
			or prev_start != start_dt
			or prev_end != end_dt
			or int(doc.all_day or 0) != (1 if is_all_day else 0)
			or (doc.location or "").strip() != clean_location
			or _strip_html(doc.description).strip() != clean_description
			or prev_status != clean_status
		)

		prev_attending = {
			(row.reference_docname or row.email): row.attending
			for row in (doc.get("event_participants") or [])
		}
		doc.subject = clean_subject
		doc.event_type = clean_type
		doc.event_category = clean_category
		doc.starts_on = start_dt
		doc.ends_on = end_dt
		doc.all_day = 1 if is_all_day else 0
		doc.status = clean_status
		doc.location = clean_location
		doc.google_meet_link = clean_location if clean_location.lower().startswith("https://") else ""
		doc.description = clean_description
		doc.send_reminder = reminder_flag
		doc.set("event_participants", [])
		for uid in participant_users:
			doc.append("event_participants", {
				"reference_doctype": "User",
				"reference_docname": uid,
				"email": email_map.get(uid, uid),
				"attending": prev_attending.get(uid) or "",
			})
		doc.save(ignore_permissions=True)

		newly_added = [u for u in participant_users if u not in previous_participants]
		kept_participants = [u for u in participant_users if u in previous_participants]
		if prev_status != "Cancelled" and clean_status == "Cancelled":
			notify_targets = list({*participant_users, doc.owner})
			_notify_event_participants(
				notify_targets, clean_subject, doc.name, user, "Cancelled",
				starts_on=start_dt, ends_on=end_dt, all_day=(1 if is_all_day else 0), location=clean_location,
			)
		else:
			if newly_added:
				_notify_event_participants(
					newly_added, clean_subject, doc.name, user, "Invited",
					starts_on=start_dt, ends_on=end_dt, all_day=(1 if is_all_day else 0), location=clean_location,
				)
			if details_changed and kept_participants:
				_notify_event_participants(
					kept_participants, clean_subject, doc.name, user, "Updated",
					starts_on=start_dt, ends_on=end_dt, all_day=(1 if is_all_day else 0), location=clean_location,
				)
	else:
		doc = frappe.get_doc({
			"doctype": "Event",
			"subject": clean_subject,
			"event_type": clean_type,
			"event_category": clean_category,
			"starts_on": start_dt,
			"ends_on": end_dt,
			"all_day": 1 if is_all_day else 0,
			"status": clean_status,
			"location": clean_location,
			"google_meet_link": clean_location if clean_location.lower().startswith("https://") else "",
			"description": clean_description,
			"send_reminder": reminder_flag,
			"event_participants": [
				{
					"reference_doctype": "User",
					"reference_docname": uid,
					"email": email_map.get(uid, uid),
				}
				for uid in participant_users
			],
		})
		doc.insert(ignore_permissions=True)
		_notify_event_participants(
			participant_users, clean_subject, doc.name, user, "Invited",
			starts_on=start_dt, ends_on=end_dt, all_day=(1 if is_all_day else 0), location=clean_location,
		)

	frappe.db.commit()
	u_ids = sorted({u for u in ([doc.owner] + participant_users) if u})
	u_names = (
		{
			u.name: u.full_name or u.email or u.name
			for u in frappe.get_all("User", filters={"name": ["in", u_ids]}, fields=["name", "full_name", "email"])
		}
		if u_ids
		else {}
	)
	detailed_saved = _get_event_participants_detailed_map([doc.name]).get(doc.name, [])
	return _serialize_event_row(doc.as_dict(), detailed_saved or participant_users, u_names, ctx, tenant_users_all, perms)


@frappe.whitelist(methods=["POST"])
def delete_event(name: str) -> dict:
	"""Delete an authorized Frappe Event record with live DocPerm and tenant isolation."""
	ctx = require_module_access(("Calendar", "Event"))
	require_active_entitlement(ctx, action="delete calendar events")
	require_doctype_permission("Event", "delete", ctx=ctx)

	clean_name = (name or "").strip() if isinstance(name, str) else ""
	if not clean_name or not frappe.db.exists("Event", clean_name):
		frappe.throw(_("Event not found."), frappe.DoesNotExistError)

	doc = frappe.get_doc("Event", clean_name)
	existing_part_users = [
		row.reference_docname
		for row in (doc.get("event_participants") or [])
		if row.reference_doctype == "User" and row.reference_docname
	]
	tenant_users_all = set(list_tenant_user_names(enabled_only=False))
	tenant_users_all.add(ctx["user"])
	if not _can_modify_event(doc, existing_part_users, ctx, tenant_users_all):
		frappe.throw(_("You do not have permission to delete this event."), frappe.PermissionError)

	frappe.delete_doc("Event", clean_name, ignore_permissions=True)
	_publish_event_realtime([*existing_part_users, doc.owner], clean_name, "Deleted")
	frappe.db.commit()
	return {"deleted": clean_name}
