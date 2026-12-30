"""Secure tenant-scoped Chat & Email communication APIs.

Reuses existing Frappe / Netryx DocTypes only (no duplicate communication systems):
- Chat: ChatRoom, ChatParticipant, ChatMessage, File, Notification Log
- Email: Email Account, Communication, File, Notification Log
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re

import frappe
from frappe import _
from frappe.utils import now_datetime

from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.guards import (
	get_effective_doctype_permissions,
	get_entitlement_snapshot,
	list_tenant_user_names,
	require_active_entitlement,
	require_authenticated_tenant_user,
	require_doctype_permission,
	require_module_access,
	require_tenant_admin,
)

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_ATTACHMENT_EXTS = frozenset({
	".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp",
	".txt", ".csv", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".zip",
})
_EMAIL_RE = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$")
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")


def _sanitize_filename(raw_name: str) -> str:
	base = os.path.basename(str(raw_name or "").replace("\\", "/")).strip()
	cleaned = _SAFE_FILENAME_RE.sub("_", base).strip(". ")
	if not cleaned:
		frappe.throw(_("Invalid attachment filename."), frappe.ValidationError)
	ext = os.path.splitext(cleaned)[1].lower()
	if ext not in ALLOWED_ATTACHMENT_EXTS:
		frappe.throw(
			_("Attachment type '{0}' is not permitted for security reasons.").format(ext or "unknown"),
			frappe.ValidationError,
		)
	return cleaned[:120]


def _decode_attachment(file_name: str, content_base64: str) -> tuple[str, bytes]:
	safe_name = _sanitize_filename(file_name)
	raw_b64 = str(content_base64 or "").strip()
	if "," in raw_b64 and raw_b64.lower().startswith("data:"):
		raw_b64 = raw_b64.split(",", 1)[1].strip()
	try:
		decoded = base64.b64decode(raw_b64, validate=True)
	except (binascii.Error, ValueError):
		frappe.throw(_("Invalid attachment encoding."), frappe.ValidationError)
	if not decoded:
		frappe.throw(_("Attachment file is empty."), frappe.ValidationError)
	if len(decoded) > MAX_ATTACHMENT_BYTES:
		frappe.throw(_("Attachment exceeds the 10 MB size limit."), frappe.ValidationError)
	return safe_name, decoded


def _store_private_attachment(safe_name: str, data: bytes, attached_doctype: str, attached_name: str) -> dict:
	file_doc = frappe.get_doc({
		"doctype": "File",
		"file_name": safe_name,
		"is_private": 1,
		"attached_to_doctype": attached_doctype,
		"attached_to_name": attached_name,
		"content": data,
	})
	file_doc.insert(ignore_permissions=True)
	return {
		"name": file_doc.name,
		"file_name": file_doc.file_name,
		"file_url": file_doc.file_url,
		"file_size": int(file_doc.file_size or len(data)),
	}


def _user_display_map(user_ids: list[str]) -> dict[str, dict]:
	clean = sorted({u for u in user_ids if u})
	if not clean:
		return {}
	rows = frappe.get_all(
		"User",
		filters={"name": ["in", clean]},
		fields=["name", "full_name", "email", "user_image", "enabled"],
	)
	return {
		r.name: {
			"user": r.name,
			"full_name": r.full_name or r.email or r.name,
			"email": r.email or r.name,
			"user_image": r.user_image or "",
			"enabled": int(r.enabled or 0),
		}
		for r in rows
	}


def _require_chat_access(ptype: str = "read", *, write_action: str | None = None) -> dict:
	ctx = require_module_access("Chat")
	if write_action:
		require_active_entitlement(ctx, action=write_action)
	if ctx.get("role_mode") != "admin" and ctx.get("role_mode") != "super":
		room_perms = get_effective_doctype_permissions("ChatRoom", ctx=ctx)
		msg_perms = get_effective_doctype_permissions("ChatMessage", ctx=ctx)
		if ptype == "read" and not (room_perms.get("read") and msg_perms.get("read")):
			frappe.throw(_("You do not have read permission for Chat conversations."), frappe.PermissionError)
		if ptype == "room" and not room_perms.get("create"):
			frappe.throw(_("You do not have permission to create chat conversations."), frappe.PermissionError)
		if ptype == "send" and not msg_perms.get("create"):
			frappe.throw(_("You do not have permission to send chat messages."), frappe.PermissionError)
	return ctx


def _active_room_participants(room: str) -> list[dict]:
	if not room or not frappe.db.table_exists("ChatParticipant"):
		return []
	return frappe.get_all(
		"ChatParticipant",
		filters={"room": room, "status": "Active"},
		fields=["name", "user", "role", "joined_at", "last_read_at"],
		order_by="joined_at asc, creation asc",
	)


def _assert_room_participant(room: str, user: str) -> dict:
	room_doc = frappe.db.get_value(
		"ChatRoom",
		room,
		["name", "room_title", "room_type", "status", "created_by", "last_message_at"],
		as_dict=True,
	)
	if not room_doc or room_doc.status != "Active":
		frappe.throw(_("This conversation is unavailable."), frappe.DoesNotExistError)
	part = frappe.db.get_value(
		"ChatParticipant",
		{"room": room, "user": user, "status": "Active"},
		["name", "user", "role", "last_read_at"],
		as_dict=True,
	)
	if not part:
		frappe.throw(_("You are not a participant in this conversation."), frappe.PermissionError)
	return {"room": room_doc, "participant": part}


def _publish_realtime(event: str, payload: dict, users: list[str]) -> None:
	pub = getattr(frappe, "publish_realtime", None)
	if not callable(pub):
		return
	for target in {u for u in users if u}:
		try:
			pub(event, payload, user=target, after_commit=True)
		except Exception:
			pass


def _notify_chat_recipients(
	recipients: list[str],
	sender: str,
	room_name: str,
	room_title: str,
	preview: str,
) -> None:
	_publish_realtime("netryx_chat_message", {"room": room_name, "sender": sender}, recipients)
	if not recipients or not frappe.db.table_exists("Notification Log"):
		return
	sender_name = frappe.db.get_value("User", sender, "full_name") or sender
	notif_subject = f"New chat message from {sender_name}" + (f" in {room_title}" if room_title else "")
	notif_subject = notif_subject[:140]
	for target in {u for u in recipients if u}:
		if target == sender:
			continue
		# Avoid flooding duplicate unread notifications for the same conversation.
		if frappe.db.exists(
			"Notification Log",
			{
				"for_user": target,
				"document_type": "ChatRoom",
				"document_name": room_name,
				"read": 0,
			},
		):
			continue
		try:
			frappe.get_doc({
				"doctype": "Notification Log",
				"for_user": target,
				"from_user": sender,
				"type": "Alert",
				"subject": notif_subject,
				"description": f"{sender_name}: {preview[:180]}",
				"document_type": "ChatRoom",
				"document_name": room_name,
			}).insert(ignore_permissions=True)
		except Exception:
			frappe.log_error("Netryx chat notification failed")


def _compute_room_unread(room_name: str, current_user: str, last_read_at) -> int:
	filters: dict = {"room": room_name, "sender": ["!=", current_user]}
	if last_read_at:
		filters["sent_at"] = [">", last_read_at]
	return int(frappe.db.count("ChatMessage", filters))


def _attachments_for_messages(message_names: list[str]) -> dict[str, list[dict]]:
	if not message_names or not frappe.db.table_exists("File"):
		return {}
	rows = frappe.get_all(
		"File",
		filters={"attached_to_doctype": "ChatMessage", "attached_to_name": ["in", message_names]},
		fields=["name", "file_name", "file_url", "file_size", "attached_to_name"],
		order_by="creation asc",
	)
	mapping: dict[str, list[dict]] = {}
	for r in rows:
		mapping.setdefault(r.attached_to_name, []).append({
			"name": r.name,
			"file_name": r.file_name,
			"file_url": r.file_url,
			"file_size": int(r.file_size or 0),
		})
	return mapping


# ---------------------------------------------------------------------------
# Chat Endpoints
# ---------------------------------------------------------------------------


@frappe.whitelist(methods=["GET"])
def get_communication_unread_counts() -> dict:
	"""Return lightweight unread counts for Chat, Email, and Notifications badges."""
	ctx = require_authenticated_tenant_user()
	user = ctx["user"]
	is_admin = ctx.get("role_mode") in ("admin", "super")
	ent = get_entitlement_snapshot()
	entitled = set(ent.get("modules") or [])

	chat_unread = 0
	if is_admin or "Chat" in entitled:
		if frappe.db.table_exists("ChatParticipant") and frappe.db.table_exists("ChatMessage") and frappe.db.table_exists("ChatRoom"):
			my_parts = frappe.get_all(
				"ChatParticipant",
				filters={"user": user, "status": "Active"},
				fields=["room", "last_read_at"],
			)
			if my_parts:
				active_rooms = set(
					frappe.get_all(
						"ChatRoom",
						filters={"name": ["in", [p.room for p in my_parts]], "status": "Active"},
						pluck="name",
					)
				)
				for p in my_parts:
					if p.room in active_rooms:
						chat_unread += _compute_room_unread(p.room, user, p.last_read_at)

	email_unread = 0
	if (is_admin or "Email" in entitled) and frappe.db.table_exists("Communication"):
		user_email = str((ctx.get("account") or {}).get("email") or user).strip().lower()
		rows = frappe.get_all(
			"Communication",
			filters={"communication_medium": "Email", "sent_or_received": "Received", "seen": 0},
			fields=["name", "recipients", "cc"],
			limit_page_length=200,
		)
		for r in rows:
			combined = f"{r.recipients or ''} {r.cc or ''}".lower()
			if user_email in combined:
				email_unread += 1

	notif_unread = (
		int(frappe.db.count("Notification Log", {"for_user": user, "read": 0}))
		if frappe.db.table_exists("Notification Log")
		else 0
	)
	return {
		"chat_unread": chat_unread,
		"email_unread": email_unread,
		"unread_notifications": notif_unread,
	}


@frappe.whitelist(methods=["GET"])
def list_chat_rooms() -> dict:
	"""List active Direct and Group ChatRooms the current tenant user belongs to."""
	ctx = _require_chat_access("read")
	user = ctx["user"]
	is_admin = ctx.get("role_mode") in ("admin", "super")
	perms = get_effective_doctype_permissions("ChatRoom", ctx=ctx)
	msg_perms = get_effective_doctype_permissions("ChatMessage", ctx=ctx)

	if not frappe.db.table_exists("ChatRoom") or not frappe.db.table_exists("ChatParticipant"):
		return {"available": False, "rooms": [], "total_unread": 0, "permissions": {}}

	my_parts = frappe.get_all(
		"ChatParticipant",
		filters={"user": user, "status": "Active"},
		fields=["room", "role", "last_read_at"],
	)
	if not my_parts:
		return {
			"available": True,
			"rooms": [],
			"total_unread": 0,
			"permissions": {
				"can_create_room": bool(is_admin or perms.get("create")),
				"can_send_message": bool(is_admin or msg_perms.get("create")),
			},
		}

	part_by_room = {p.room: p for p in my_parts}
	rooms = frappe.get_all(
		"ChatRoom",
		filters={"name": ["in", list(part_by_room.keys())], "status": "Active"},
		fields=["name", "room_title", "room_type", "status", "created_by", "last_message_at", "creation"],
		order_by="last_message_at desc, modified desc",
	)
	room_names = [r.name for r in rooms]
	all_parts = (
		frappe.get_all(
			"ChatParticipant",
			filters={"room": ["in", room_names], "status": "Active"},
			fields=["room", "user", "role", "last_read_at"],
		)
		if room_names
		else []
	)
	parts_map: dict[str, list[dict]] = {}
	all_user_ids: list[str] = []
	for p in all_parts:
		parts_map.setdefault(p.room, []).append(p)
		all_user_ids.append(p.user)
	u_map = _user_display_map(all_user_ids)

	result = []
	total_unread = 0
	for r in rooms:
		my_p = part_by_room.get(r.name)
		r_parts = parts_map.get(r.name, [])
		other_parts = [u_map.get(p.user, {"user": p.user, "full_name": p.user, "email": p.user}) for p in r_parts if p.user != user]
		display_title = (
			other_parts[0]["full_name"]
			if r.room_type == "Direct" and other_parts
			else (r.room_title or r.name)
		)
		last_msg = frappe.get_all(
			"ChatMessage",
			filters={"room": r.name},
			fields=["content", "sender", "sent_at"],
			order_by="sent_at desc, creation desc",
			limit_page_length=1,
		)
		preview = ""
		if last_msg:
			sender_label = "You" if last_msg[0].sender == user else (u_map.get(last_msg[0].sender, {}).get("full_name") or last_msg[0].sender)
			preview = f"{sender_label}: {str(last_msg[0].content or '')[:80]}"
		unread = _compute_room_unread(r.name, user, my_p.last_read_at if my_p else None)
		total_unread += unread
		result.append({
			"name": r.name,
			"room_title": display_title,
			"raw_title": r.room_title or "",
			"room_type": r.room_type,
			"created_by": r.created_by,
			"my_role": my_p.role if my_p else "Member",
			"last_message_at": str(r.last_message_at or r.creation or ""),
			"last_message_preview": preview,
			"unread_count": unread,
			"participants": [
				{
					**u_map.get(p.user, {"user": p.user, "full_name": p.user, "email": p.user}),
					"role": p.role,
					"last_read_at": str(p.last_read_at or ""),
				}
				for p in r_parts
			],
		})

	return {
		"available": True,
		"rooms": result,
		"total_unread": total_unread,
		"permissions": {
			"can_create_room": bool(is_admin or perms.get("create")),
			"can_send_message": bool(is_admin or msg_perms.get("create")),
		},
	}


@frappe.whitelist(methods=["POST"])
def create_direct_chat_room(target_user: str) -> dict:
	"""Start or reopen a strictly tenant-scoped 1-to-1 ChatRoom."""
	ctx = _require_chat_access("room", write_action="start direct chats")
	user = ctx["user"]
	clean_target = (target_user or "").strip()
	if not clean_target or clean_target == user:
		frappe.throw(_("Select another active tenant employee."), frappe.ValidationError)

	allowed_users = set(list_tenant_user_names(enabled_only=True))
	if clean_target not in allowed_users:
		frappe.throw(_("Selected user is not an active employee in this tenant."), frappe.PermissionError)

	pair = ":".join(sorted([user, clean_target]))
	pair_hash = hashlib.sha256(pair.encode("utf-8")).hexdigest()
	lock = frappe.cache.lock(f"netryx:direct-chat:{frappe.local.site}:{pair_hash}", timeout=30, blocking_timeout=10)
	if not lock.acquire(blocking=True):
		frappe.throw(_("This conversation is being created. Please retry."))

	try:
		my_rooms = set(frappe.get_all("ChatParticipant", filters={"user": user, "status": "Active"}, pluck="room"))
		their_rooms = set(frappe.get_all("ChatParticipant", filters={"user": clean_target, "status": "Active"}, pluck="room"))
		common = my_rooms.intersection(their_rooms)
		if common:
			existing_rooms = frappe.get_all(
				"ChatRoom",
				filters={"name": ["in", list(common)], "room_type": "Direct", "status": "Active"},
				pluck="name",
				order_by="creation asc",
			)
			for rname in existing_rooms:
				members = set(frappe.get_all("ChatParticipant", filters={"room": rname, "status": "Active"}, pluck="user"))
				if members == {user, clean_target}:
					return {"room": rname, "existing": True}

		target_name = frappe.db.get_value("User", clean_target, "full_name") or clean_target
		ts = now_datetime()
		room = frappe.get_doc({
			"doctype": "ChatRoom",
			"room_title": target_name,
			"room_type": "Direct",
			"status": "Active",
			"created_by": user,
		}).insert(ignore_permissions=True)
		for uid in (user, clean_target):
			frappe.get_doc({
				"doctype": "ChatParticipant",
				"room": room.name,
				"user": uid,
				"role": "Member",
				"status": "Active",
				"joined_at": ts,
				"last_read_at": ts if uid == user else None,
			}).insert(ignore_permissions=True)
		frappe.db.commit()
		return {"room": room.name, "existing": False}
	finally:
		try:
			lock.release()
		except Exception:
			pass


@frappe.whitelist(methods=["POST"])
def create_group_chat(title: str, members: str | list) -> dict:
	"""Create a strictly tenant-scoped Group ChatRoom."""
	ctx = _require_chat_access("room", write_action="create group chats")
	user = ctx["user"]
	clean_title = (title or "").strip()[:120]
	if len(clean_title) < 2:
		frappe.throw(_("Group name must be at least 2 characters."), frappe.ValidationError)

	parsed = json.loads(members) if isinstance(members, str) else list(members or [])
	allowed_users = set(list_tenant_user_names(enabled_only=True))
	member_set = set()
	for raw in parsed:
		uid = str(raw or "").strip()
		if not uid or uid == user:
			continue
		if uid not in allowed_users:
			frappe.throw(_("User '{0}' is not an active employee in this tenant.").format(uid), frappe.PermissionError)
		member_set.add(uid)
	if not member_set:
		frappe.throw(_("Select at least one other tenant employee for the group."), frappe.ValidationError)

	ts = now_datetime()
	room = frappe.get_doc({
		"doctype": "ChatRoom",
		"room_title": clean_title,
		"room_type": "Group",
		"status": "Active",
		"created_by": user,
		"last_message_at": ts,
	}).insert(ignore_permissions=True)
	frappe.get_doc({
		"doctype": "ChatParticipant",
		"room": room.name,
		"user": user,
		"role": "Admin",
		"status": "Active",
		"joined_at": ts,
		"last_read_at": ts,
	}).insert(ignore_permissions=True)
	for uid in sorted(member_set):
		frappe.get_doc({
			"doctype": "ChatParticipant",
			"room": room.name,
			"user": uid,
			"role": "Member",
			"status": "Active",
			"joined_at": ts,
		}).insert(ignore_permissions=True)
	_notify_chat_recipients(sorted(member_set), user, room.name, clean_title, "Added you to this group chat")
	frappe.db.commit()
	return {"room": room.name, "room_title": clean_title}


@frappe.whitelist(methods=["POST"])
def add_group_member(room: str, target_user: str) -> dict:
	"""Add an active tenant employee to an existing Group ChatRoom."""
	ctx = _require_chat_access("room", write_action="manage group chat members")
	user = ctx["user"]
	info = _assert_room_participant((room or "").strip(), user)
	if info["room"].room_type != "Group":
		frappe.throw(_("Cannot add members to a direct chat."), frappe.ValidationError)
	if ctx.get("role_mode") not in ("admin", "super") and info["participant"].role != "Admin":
		frappe.throw(_("Only group admins or Tenant Admin can add members."), frappe.PermissionError)

	clean_target = (target_user or "").strip()
	if clean_target not in set(list_tenant_user_names(enabled_only=True)):
		frappe.throw(_("Selected user is not an active employee in this tenant."), frappe.PermissionError)

	existing = frappe.db.get_value(
		"ChatParticipant",
		{"room": info["room"].name, "user": clean_target},
		["name", "status"],
		as_dict=True,
	)
	if existing:
		if existing.status != "Active":
			frappe.db.set_value("ChatParticipant", existing.name, {"status": "Active", "joined_at": now_datetime()})
	else:
		frappe.get_doc({
			"doctype": "ChatParticipant",
			"room": info["room"].name,
			"user": clean_target,
			"role": "Member",
			"status": "Active",
			"joined_at": now_datetime(),
		}).insert(ignore_permissions=True)
	_notify_chat_recipients([clean_target], user, info["room"].name, info["room"].room_title, "Added you to this group chat")
	frappe.db.commit()
	return {"room": info["room"].name, "added": clean_target}


@frappe.whitelist(methods=["POST"])
def leave_group_chat(room: str) -> dict:
	"""Allow a participant to leave a Group ChatRoom."""
	ctx = _require_chat_access("read", write_action="leave group chat")
	info = _assert_room_participant((room or "").strip(), ctx["user"])
	if info["room"].room_type != "Group":
		frappe.throw(_("Cannot leave a direct chat."), frappe.ValidationError)
	frappe.db.set_value("ChatParticipant", info["participant"].name, "status", "Left")
	frappe.db.commit()
	return {"room": info["room"].name, "left": True}


@frappe.whitelist(methods=["GET"])
def get_room_messages(room: str, limit: int = 80) -> dict:
	"""Return messages, attachments, and participant read status for an authorized room."""
	ctx = _require_chat_access("read")
	user = ctx["user"]
	info = _assert_room_participant((room or "").strip(), user)
	room_doc = info["room"]
	clean_limit = max(1, min(int(limit or 80), 200))

	msgs = frappe.get_all(
		"ChatMessage",
		filters={"room": room_doc.name},
		fields=["name", "sender", "content", "sent_at", "creation"],
		order_by="sent_at desc, creation desc",
		limit_page_length=clean_limit,
	)
	msgs.reverse()

	active_parts = _active_room_participants(room_doc.name)
	u_map = _user_display_map([m.sender for m in msgs] + [p.user for p in active_parts])
	att_map = _attachments_for_messages([m.name for m in msgs if m.name])

	other_read_times = [p.last_read_at for p in active_parts if p.user != user and p.last_read_at]
	latest_other_read = max(other_read_times) if other_read_times else None

	# Mark this room read for current user and clear its unread Notification Log rows.
	now_ts = now_datetime()
	frappe.db.set_value("ChatParticipant", info["participant"].name, "last_read_at", now_ts, update_modified=False)
	if frappe.db.table_exists("Notification Log"):
		unread_notifs = frappe.get_all(
			"Notification Log",
			filters={"for_user": user, "document_type": "ChatRoom", "document_name": room_doc.name, "read": 0},
			pluck="name",
		)
		for nname in unread_notifs:
			frappe.db.set_value("Notification Log", nname, "read", 1, update_modified=False)
	frappe.db.commit()

	serialized_msgs = []
	for m in msgs:
		is_mine = m.sender == user
		read_by_other = bool(is_mine and latest_other_read and m.sent_at and latest_other_read >= m.sent_at)
		serialized_msgs.append({
			"name": m.name,
			"sender": m.sender,
			"sender_name": u_map.get(m.sender, {}).get("full_name") or m.sender,
			"content": m.content or "",
			"sent_at": str(m.sent_at or m.creation or ""),
			"is_mine": is_mine,
			"read_by_other": read_by_other,
			"attachments": att_map.get(m.name, []),
		})

	return {
		"room": {
			"name": room_doc.name,
			"room_title": room_doc.room_title or room_doc.name,
			"room_type": room_doc.room_type,
			"created_by": room_doc.created_by,
			"my_role": info["participant"].role,
			"participants": [
				{
					**u_map.get(p.user, {"user": p.user, "full_name": p.user, "email": p.user}),
					"role": p.role,
					"last_read_at": str(p.last_read_at or ""),
				}
				for p in active_parts
			],
		},
		"messages": serialized_msgs,
	}


@frappe.whitelist(methods=["POST"])
def send_chat_message(
	room: str,
	content: str = "",
	file_name: str | None = None,
	content_base64: str | None = None,
) -> dict:
	"""Send a message (with optional validated private attachment) to an authorized ChatRoom."""
	ctx = _require_chat_access("send", write_action="send chat messages")
	user = ctx["user"]
	info = _assert_room_participant((room or "").strip(), user)
	room_doc = info["room"]

	clean_content = (content or "").strip()
	has_file = bool(file_name and content_base64)
	if not clean_content and not has_file:
		frappe.throw(_("Enter a message or attach a file."), frappe.ValidationError)
	if len(clean_content) > 4000:
		frappe.throw(_("Message cannot exceed 4000 characters."), frappe.ValidationError)

	decoded_file = _decode_attachment(file_name, content_base64) if has_file else None
	stored_text = clean_content or f"[Attachment: {decoded_file[0]}]"
	sent_at = now_datetime()

	msg = frappe.get_doc({
		"doctype": "ChatMessage",
		"room": room_doc.name,
		"sender": user,
		"content": stored_text,
		"sent_at": sent_at,
	}).insert(ignore_permissions=True)

	attachments = []
	if decoded_file:
		attachments.append(_store_private_attachment(decoded_file[0], decoded_file[1], "ChatMessage", msg.name))

	frappe.db.set_value("ChatRoom", room_doc.name, "last_message_at", sent_at)
	frappe.db.set_value("ChatParticipant", info["participant"].name, "last_read_at", sent_at, update_modified=False)

	others = [p.user for p in _active_room_participants(room_doc.name) if p.user != user]
	title_for_notif = room_doc.room_title if room_doc.room_type == "Group" else ""
	_notify_chat_recipients(others, user, room_doc.name, title_for_notif, stored_text)
	frappe.db.commit()

	sender_name = frappe.db.get_value("User", user, "full_name") or user
	return {
		"name": msg.name,
		"room": room_doc.name,
		"sender": user,
		"sender_name": sender_name,
		"content": stored_text,
		"sent_at": str(sent_at),
		"is_mine": True,
		"read_by_other": False,
		"attachments": attachments,
	}


@frappe.whitelist(methods=["GET"])
def download_chat_attachment(file_id: str) -> None:
	"""Securely stream a private ChatMessage attachment only to active room participants."""
	ctx = _require_chat_access("read")
	clean_id = (file_id or "").strip()
	if not clean_id or not frappe.db.exists("File", clean_id):
		frappe.throw(_("Attachment not found."), frappe.DoesNotExistError)
	file_doc = frappe.get_doc("File", clean_id)
	if file_doc.attached_to_doctype != "ChatMessage" or not file_doc.attached_to_name:
		frappe.throw(_("Invalid chat attachment."), frappe.PermissionError)
	room_name = frappe.db.get_value("ChatMessage", file_doc.attached_to_name, "room")
	_assert_room_participant(room_name, ctx["user"])

	frappe.local.response.filename = file_doc.file_name
	frappe.local.response.filecontent = file_doc.get_content()
	frappe.local.response.type = "download"


# ---------------------------------------------------------------------------
# Email Endpoints (Frappe Email Account + Communication + SMTP/IMAP)
# ---------------------------------------------------------------------------


def _get_primary_email_account() -> dict | None:
	if not frappe.db.table_exists("Email Account"):
		return None
	rows = frappe.get_all(
		"Email Account",
		fields=[
			"name", "email_account_name", "email_id", "service",
			"enable_outgoing", "default_outgoing", "smtp_server", "smtp_port",
			"use_tls", "use_ssl_for_outgoing",
			"enable_incoming", "default_incoming", "email_server", "incoming_port",
			"use_imap", "use_ssl", "awaiting_password", "auth_method",
		],
		order_by="default_outgoing desc, default_incoming desc, modified desc",
		limit_page_length=1,
	)
	return rows[0] if rows else None


def _split_email_list(raw: object) -> list[str]:
	if not raw:
		return []
	if isinstance(raw, (list, tuple, set)):
		parts = [str(x).strip() for x in raw]
	else:
		parts = re.split(r"[,;\n]+", str(raw))
	result = []
	for p in parts:
		addr = p.strip()
		if not addr:
			continue
		if not _EMAIL_RE.match(addr):
			frappe.throw(_("Invalid email address: {0}").format(addr), frappe.ValidationError)
		if addr.lower() not in {x.lower() for x in result}:
			result.append(addr)
	return result


@frappe.whitelist(methods=["GET"])
def get_email_status() -> dict:
	"""Return non-secret SMTP/IMAP configuration status (NEVER exposes passwords)."""
	ctx = require_module_access("Email")
	is_admin = ctx.get("role_mode") in ("admin", "super")
	perms = get_effective_doctype_permissions("Communication", ctx=ctx)
	acct = _get_primary_email_account()
	if not acct:
		return {
			"configured": False,
			"outgoing_ready": False,
			"incoming_ready": False,
			"is_admin": is_admin,
			"can_read": bool(is_admin or perms.get("read")),
			"can_send": bool(is_admin or perms.get("create")),
			"permissions": perms,
			"missing_fields": ["Email Account (SMTP server, Email ID, and credentials)"],
			"account": None,
		}
	missing = []
	outgoing_ready = bool(acct.get("enable_outgoing") and acct.get("smtp_server") and acct.get("email_id"))
	incoming_ready = bool(acct.get("enable_incoming") and acct.get("email_server") and acct.get("email_id"))
	if not outgoing_ready:
		missing.append("Outgoing SMTP server / sender email")
	if not incoming_ready:
		missing.append("Incoming IMAP server (for Inbox sync)")
	if acct.get("awaiting_password"):
		missing.append("Email account password / app password")
	return {
		"configured": bool(outgoing_ready or incoming_ready),
		"outgoing_ready": outgoing_ready,
		"incoming_ready": incoming_ready,
		"is_admin": is_admin,
		"can_read": bool(is_admin or perms.get("read")),
		"can_send": bool(is_admin or perms.get("create")),
		"permissions": perms,
		"missing_fields": missing,
		"account": {
			"name": acct.get("name"),
			"email_account_name": acct.get("email_account_name") or acct.get("name"),
			"email_id": acct.get("email_id") or "",
			"enable_outgoing": int(acct.get("enable_outgoing") or 0),
			"smtp_server": acct.get("smtp_server") or "",
			"smtp_port": str(acct.get("smtp_port") or ""),
			"use_tls": int(acct.get("use_tls") or 0),
			"use_ssl_for_outgoing": int(acct.get("use_ssl_for_outgoing") or 0),
			"enable_incoming": int(acct.get("enable_incoming") or 0),
			"email_server": acct.get("email_server") or "",
			"incoming_port": str(acct.get("incoming_port") or ""),
			"use_imap": int(acct.get("use_imap") or 0),
			"use_ssl": int(acct.get("use_ssl") or 0),
			"awaiting_password": int(acct.get("awaiting_password") or 0),
		},
	}


@frappe.whitelist(methods=["POST"])
def save_email_account_settings(
	email_id: str,
	smtp_server: str = "",
	smtp_port: int | str = 587,
	enable_outgoing: int | bool | str = 1,
	use_tls: int | bool | str = 1,
	use_ssl_for_outgoing: int | bool | str = 0,
	enable_incoming: int | bool | str = 0,
	email_server: str = "",
	incoming_port: int | str = 993,
	use_imap: int | bool | str = 1,
	use_ssl: int | bool | str = 1,
	password: str | None = None,
	account_name: str = "Netryx Tenant Mail",
) -> dict:
	"""Create or update Frappe Email Account securely (Tenant Admin only; password write-only)."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="configure email account")

	clean_email = (email_id or "").strip()
	if not _EMAIL_RE.match(clean_email):
		frappe.throw(_("Enter a valid sender email address."), frappe.ValidationError)

	clean_name = (account_name or "Netryx Tenant Mail").strip()[:80]
	out_on = 1 if str(enable_outgoing).strip().lower() in ("1", "true", "yes", "on") else 0
	in_on = 1 if str(enable_incoming).strip().lower() in ("1", "true", "yes", "on") else 0
	tls_on = 1 if str(use_tls).strip().lower() in ("1", "true", "yes", "on") else 0
	ssl_out_on = 1 if str(use_ssl_for_outgoing).strip().lower() in ("1", "true", "yes", "on") else 0
	imap_on = 1 if str(use_imap).strip().lower() in ("1", "true", "yes", "on") else 0
	ssl_in_on = 1 if str(use_ssl).strip().lower() in ("1", "true", "yes", "on") else 0

	if out_on and not (smtp_server or "").strip():
		frappe.throw(_("SMTP server hostname is required when outgoing email is enabled."), frappe.ValidationError)
	if in_on and not (email_server or "").strip():
		frappe.throw(_("IMAP server hostname is required when incoming email is enabled."), frappe.ValidationError)

	existing = _get_primary_email_account()
	if existing:
		doc = frappe.get_doc("Email Account", existing["name"])
	else:
		doc = frappe.get_doc({"doctype": "Email Account", "email_account_name": clean_name})

	doc.email_id = clean_email
	doc.enable_outgoing = out_on
	doc.default_outgoing = out_on
	doc.smtp_server = (smtp_server or "").strip()
	doc.smtp_port = str(int(smtp_port)) if str(smtp_port or "").strip() else "587"
	doc.use_tls = tls_on
	doc.use_ssl_for_outgoing = ssl_out_on
	doc.enable_incoming = in_on
	doc.default_incoming = in_on
	doc.email_server = (email_server or "").strip()
	doc.incoming_port = str(int(incoming_port)) if str(incoming_port or "").strip() else "993"
	doc.use_imap = imap_on
	doc.use_ssl = ssl_in_on
	doc.auth_method = "Basic"

	if password:
		doc.password = password
		doc.awaiting_password = 0
	elif not existing:
		doc.awaiting_password = 1

	doc.flags.ignore_validate = True
	doc.save(ignore_permissions=True) if existing else doc.insert(ignore_permissions=True)
	record_admin_audit(
		"Email",
		"Email Account Configured",
		f"Updated Email Account settings for {clean_email} (outgoing={out_on}, incoming={in_on})",
		target=doc.name,
	)
	frappe.db.commit()
	return get_email_status()


def _email_visible_to_user(comm: dict, user_email: str, is_admin: bool, tenant_emails: set[str]) -> bool:
	sender = str(comm.get("sender") or "").strip().lower()
	recips = f"{comm.get('recipients') or ''} {comm.get('cc') or ''} {comm.get('bcc') or ''}".lower()
	if is_admin:
		return (sender in tenant_emails) or any(e in recips for e in tenant_emails)
	return (sender == user_email) or (user_email in recips)


@frappe.whitelist(methods=["GET"])
def list_emails(folder: str = "inbox", search: str = "", limit: int = 50) -> dict:
	"""List authorized Communication Email records for Inbox or Sent folders."""
	ctx = require_module_access("Email")
	require_doctype_permission("Communication", "read", ctx=ctx)
	is_admin = ctx.get("role_mode") in ("admin", "super")
	if not frappe.db.table_exists("Communication"):
		return {"available": False, "rows": [], "total": 0}

	clean_folder = (folder or "inbox").strip().lower()
	if clean_folder not in ("inbox", "sent"):
		frappe.throw(_("Invalid email folder."), frappe.ValidationError)
	sent_dir = "Received" if clean_folder == "inbox" else "Sent"
	clean_limit = max(1, min(int(limit or 50), 100))

	rows = frappe.get_all(
		"Communication",
		filters={"communication_medium": "Email", "sent_or_received": sent_dir},
		fields=[
			"name", "subject", "sender", "sender_full_name", "recipients", "cc", "bcc",
			"sent_or_received", "communication_date", "status", "seen", "has_attachment", "creation",
		],
		order_by="communication_date desc, creation desc",
		limit_page_length=max(clean_limit * 4, 200),
	)
	user_email = str((ctx.get("account") or {}).get("email") or ctx["user"]).strip().lower()
	tenant_emails = {
		str(e).strip().lower()
		for e in frappe.get_all(
			"User",
			filters={"name": ["in", list_tenant_user_names(enabled_only=False) + [ctx["user"]]]},
			pluck="email",
		)
		if e
	}
	tenant_emails.add(user_email)

	clean_search = (search or "").strip().lower()
	visible = []
	for r in rows:
		if not _email_visible_to_user(r, user_email, is_admin, tenant_emails):
			continue
		if clean_search:
			hay = f"{r.subject or ''} {r.sender or ''} {r.recipients or ''} {r.cc or ''}".lower()
			if clean_search not in hay:
				continue
		is_sender = str(r.sender or "").strip().lower() == user_email
		visible.append({
			"name": r.name,
			"subject": r.subject or "(No subject)",
			"sender": r.sender or "",
			"sender_full_name": r.sender_full_name or r.sender or "",
			"recipients": r.recipients or "",
			"cc": r.cc or "",
			"bcc": (r.bcc or "") if (is_admin or is_sender) else "",
			"sent_or_received": r.sent_or_received,
			"communication_date": str(r.communication_date or r.creation or ""),
			"status": r.status or "Open",
			"seen": int(r.seen or 0),
			"has_attachment": int(r.has_attachment or 0),
		})
	return {"available": True, "folder": clean_folder, "rows": visible[:clean_limit], "total": len(visible)}


@frappe.whitelist(methods=["GET"])
def get_email_detail(name: str) -> dict:
	"""Return a single authorized Communication Email record with attachments."""
	ctx = require_module_access("Email")
	require_doctype_permission("Communication", "read", ctx=ctx)
	is_admin = ctx.get("role_mode") in ("admin", "super")
	clean_name = (name or "").strip()
	if not clean_name or not frappe.db.exists("Communication", clean_name):
		frappe.throw(_("Email not found."), frappe.DoesNotExistError)

	doc = frappe.get_doc("Communication", clean_name)
	if doc.communication_medium != "Email":
		frappe.throw(_("Record is not an email."), frappe.ValidationError)

	user_email = str((ctx.get("account") or {}).get("email") or ctx["user"]).strip().lower()
	tenant_emails = {
		str(e).strip().lower()
		for e in frappe.get_all(
			"User",
			filters={"name": ["in", list_tenant_user_names(enabled_only=False) + [ctx["user"]]]},
			pluck="email",
		)
		if e
	}
	tenant_emails.add(user_email)
	if not _email_visible_to_user(doc.as_dict(), user_email, is_admin, tenant_emails):
		frappe.throw(_("You do not have permission to view this email."), frappe.PermissionError)

	if doc.sent_or_received == "Received" and not doc.seen:
		frappe.db.set_value("Communication", doc.name, "seen", 1, update_modified=False)
		frappe.db.commit()

	attachments = (
		frappe.get_all(
			"File",
			filters={"attached_to_doctype": "Communication", "attached_to_name": doc.name},
			fields=["name", "file_name", "file_url", "file_size"],
		)
		if frappe.db.table_exists("File")
		else []
	)
	is_sender = str(doc.sender or "").strip().lower() == user_email
	return {
		"name": doc.name,
		"subject": doc.subject or "(No subject)",
		"sender": doc.sender or "",
		"sender_full_name": doc.sender_full_name or doc.sender or "",
		"recipients": doc.recipients or "",
		"cc": doc.cc or "",
		"bcc": (doc.bcc or "") if (is_admin or is_sender) else "",
		"content": doc.content or "",
		"sent_or_received": doc.sent_or_received,
		"communication_date": str(doc.communication_date or doc.creation or ""),
		"in_reply_to": doc.in_reply_to or "",
		"status": doc.status or "Open",
		"attachments": [
			{"name": f.name, "file_name": f.file_name, "file_url": f.file_url, "file_size": int(f.file_size or 0)}
			for f in attachments
		],
	}


@frappe.whitelist(methods=["POST"])
def send_email(
	recipients: str | list,
	subject: str,
	content: str,
	cc: str | list | None = None,
	bcc: str | list | None = None,
	in_reply_to: str | None = None,
	attachments: str | list | None = None,
) -> dict:
	"""Send a real business email via Frappe SMTP. Never fakes delivery when SMTP is unconfigured."""
	ctx = require_module_access("Email")
	require_active_entitlement(ctx, action="send emails")
	require_doctype_permission("Communication", "create", ctx=ctx)

	status = get_email_status()
	if not status["outgoing_ready"]:
		frappe.throw(
			_("Outgoing SMTP Email Account is not configured yet. Configure SMTP server, email ID, and credentials before sending."),
			frappe.ValidationError,
		)

	to_list = _split_email_list(recipients)
	cc_list = _split_email_list(cc)
	bcc_list = _split_email_list(bcc)
	if not to_list:
		frappe.throw(_("At least one recipient email address is required."), frappe.ValidationError)

	clean_subject = (subject or "").strip()[:240]
	if not clean_subject:
		frappe.throw(_("Email subject is required."), frappe.ValidationError)
	clean_body = (content or "").strip()
	if not clean_body:
		frappe.throw(_("Email body cannot be empty."), frappe.ValidationError)

	parsed_atts = json.loads(attachments) if isinstance(attachments, str) and attachments.strip() else (attachments or [])
	decoded_atts = [
		_decode_attachment(item.get("file_name", ""), item.get("content_base64", ""))
		for item in (parsed_atts if isinstance(parsed_atts, list) else [])
		if isinstance(item, dict) and item.get("file_name") and item.get("content_base64")
	]

	user_email = str((ctx.get("account") or {}).get("email") or ctx["user"]).strip()
	sender_full_name = (ctx.get("account") or {}).get("full_name") or user_email

	comm = frappe.get_doc({
		"doctype": "Communication",
		"communication_type": "Communication",
		"communication_medium": "Email",
		"sent_or_received": "Sent",
		"subject": clean_subject,
		"content": clean_body,
		"sender": status["account"]["email_id"] or user_email,
		"sender_full_name": sender_full_name,
		"recipients": ", ".join(to_list),
		"cc": ", ".join(cc_list),
		"bcc": ", ".join(bcc_list),
		"communication_date": now_datetime(),
		"email_account": status["account"]["name"],
		"in_reply_to": (in_reply_to or "").strip() or None,
		"has_attachment": 1 if decoded_atts else 0,
		"status": "Open",
		"seen": 1,
	}).insert(ignore_permissions=True)

	mail_attachments = []
	for safe_name, raw_bytes in decoded_atts:
		_store_private_attachment(safe_name, raw_bytes, "Communication", comm.name)
		mail_attachments.append({"fname": safe_name, "fcontent": raw_bytes})

	try:
		frappe.sendmail(
			recipients=to_list,
			cc=cc_list or None,
			bcc=bcc_list or None,
			sender=status["account"]["email_id"],
			subject=clean_subject,
			message=clean_body,
			attachments=mail_attachments or None,
			delayed=False,
		)
	except Exception as exc:
		frappe.log_error(title="Netryx SMTP send failed", message=str(exc))
		frappe.db.set_value("Communication", comm.name, "status", "Open")
		frappe.db.commit()
		frappe.throw(_("SMTP delivery failed: {0}").format(str(exc)[:200]), frappe.ValidationError)

	frappe.db.commit()
	return {"name": comm.name, "sent": True, "recipients": to_list}


@frappe.whitelist(methods=["GET"])
def download_email_attachment(file_id: str) -> None:
	"""Securely stream a private Communication Email attachment to authorized users only."""
	ctx = require_module_access("Email")
	require_doctype_permission("Communication", "read", ctx=ctx)
	is_admin = ctx.get("role_mode") in ("admin", "super")
	clean_id = (file_id or "").strip()
	if not clean_id or not frappe.db.exists("File", clean_id):
		frappe.throw(_("Attachment not found."), frappe.DoesNotExistError)
	file_doc = frappe.get_doc("File", clean_id)
	if file_doc.attached_to_doctype != "Communication" or not file_doc.attached_to_name:
		frappe.throw(_("Invalid email attachment."), frappe.PermissionError)
	comm = frappe.get_doc("Communication", file_doc.attached_to_name)
	if comm.communication_medium != "Email":
		frappe.throw(_("Invalid email attachment."), frappe.PermissionError)
	user_email = str((ctx.get("account") or {}).get("email") or ctx["user"]).strip().lower()
	tenant_emails = {
		str(e).strip().lower()
		for e in frappe.get_all(
			"User",
			filters={"name": ["in", list_tenant_user_names(enabled_only=False) + [ctx["user"]]]},
			pluck="email",
		)
		if e
	}
	tenant_emails.add(user_email)
	if not _email_visible_to_user(comm.as_dict(), user_email, is_admin, tenant_emails):
		frappe.throw(_("You do not have permission to download this attachment."), frappe.PermissionError)

	frappe.local.response.filename = file_doc.file_name
	frappe.local.response.filecontent = file_doc.get_content()
	frappe.local.response.type = "download"


@frappe.whitelist(methods=["POST"])
def sync_incoming_emails() -> dict:
	"""Trigger real IMAP fetch if an incoming Email Account is configured."""
	ctx = require_module_access("Email")
	require_active_entitlement(ctx, action="sync incoming emails")
	require_doctype_permission("Communication", "read", ctx=ctx)
	status = get_email_status()
	if not status["incoming_ready"]:
		return {
			"synced": False,
			"configured": False,
			"message": "Incoming IMAP Email Account is not configured yet.",
		}
	acct_doc = frappe.get_doc("Email Account", status["account"]["name"])
	acct_doc.receive()
	frappe.db.commit()
	return {"synced": True, "configured": True, "message": "Inbox synchronized."}
