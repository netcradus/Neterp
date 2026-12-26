import hashlib

import frappe
from frappe.utils import now_datetime

from netryx.tenant_api.guards import require_active_entitlement


def _get_current_user():
    """Return the logged-in, enabled internal System User."""

    user = frappe.session.user

    if not user or user == "Guest":
        frappe.throw("Login required", frappe.PermissionError)

    account = frappe.db.get_value(
        "User",
        user,
        ["enabled", "user_type"],
        as_dict=True
    )

    if (
        not account
        or not account.enabled
        or account.user_type != "System User"
        or user == "Administrator"
    ):
        frappe.throw(
            "Only enabled internal employees can use chat.",
            frappe.PermissionError
        )

    return user


def _get_active_participant(room, user):
    return frappe.db.exists(
        "ChatParticipant",
        {
            "room": room,
            "user": user,
            "status": "Active"
        }
    )


def _find_existing_direct_room(user_one, user_two):
    """Find a direct room with exactly these two active participants."""

    my_rooms = frappe.get_all(
        "ChatParticipant",
        filters={"user": user_one, "status": "Active"},
        pluck="room"
    )

    their_rooms = frappe.get_all(
        "ChatParticipant",
        filters={"user": user_two, "status": "Active"},
        pluck="room"
    )

    common_rooms = set(my_rooms).intersection(their_rooms)

    if not common_rooms:
        return None

    rooms = frappe.get_all(
        "ChatRoom",
        filters={
            "name": ["in", list(common_rooms)],
            "room_type": "Direct",
            "status": "Active"
        },
        fields=["name"],
        order_by="creation asc"
    )

    for room in rooms:
        active_users = frappe.get_all(
            "ChatParticipant",
            filters={
                "room": room.name,
                "status": "Active"
            },
            pluck="user"
        )

        if set(active_users) == {user_one, user_two}:
            return room.name

    return None


@frappe.whitelist(methods=["POST"])
def start_direct_chat(target_user: str) -> dict:
    """Create or retrieve a private one-to-one conversation."""

    current_user = _get_current_user()
    require_active_entitlement({"user": current_user}, action="start direct chats")

    target_user = (target_user or "").strip()

    if not target_user:
        frappe.throw("Select an employee.")

    if target_user == current_user:
        frappe.throw("You cannot start a chat with yourself.")

    if target_user == "Administrator":
        frappe.throw("The selected employee is unavailable.")

    employee = frappe.db.get_value(
        "User",
        target_user,
        ["enabled", "user_type", "full_name", "user_image"],
        as_dict=True
    )

    if (
        not employee
        or not employee.enabled
        or employee.user_type != "System User"
    ):
        frappe.throw("The selected employee is unavailable.")

    # Acquire a lock for this employee pair.
    pair = ":".join(sorted([current_user, target_user]))
    pair_hash = hashlib.sha256(pair.encode("utf-8")).hexdigest()
    lock_key = frappe.cache.make_key(
        f"netryx:direct-chat:{pair_hash}"
    )

    lock = frappe.cache.lock(
        lock_key,
        timeout=60,
        blocking_timeout=10
    )

    if not lock.acquire(blocking=True):
        frappe.throw(
            "This conversation is being created. Please try again."
        )

    try:
        # Lock both User rows in a consistent order.
        # These database locks remain active until the request transaction
        # commits or rolls back.
        locked_users = (
            frappe.qb.from_("User")
            .select("name")
            .where(
                frappe.qb.Field("name").isin(
                    sorted([current_user, target_user])
                )
            )
            .orderby("name")
            .for_update()
            .run(as_dict=True)
        )

        if len(locked_users) != 2:
            frappe.throw("One of the selected accounts is unavailable.")

        # Reuse an existing conversation if one already exists.
        existing_room = _find_existing_direct_room(
            current_user,
            target_user
        )

        if existing_room:
            return {
                "room": existing_room,
                "room_title": employee.full_name or target_user,
                "existing": True,
                "participant": {
                    "email": target_user,
                    "full_name": employee.full_name or target_user,
                    "user_image": employee.user_image
                }
            }

        # Create the conversation.
        timestamp = now_datetime()

        room = frappe.get_doc({
            "doctype": "ChatRoom",
            "room_title": employee.full_name or target_user,
            "room_type": "Direct",
            "status": "Active",
            "created_by": current_user
        })

        room.insert(ignore_permissions=True)

        # Add both employees as active participants.
        for user in [current_user, target_user]:
            participant = frappe.get_doc({
                "doctype": "ChatParticipant",
                "room": room.name,
                "user": user,
                "role": "Member",
                "status": "Active",
                "joined_at": timestamp
            })

            participant.insert(ignore_permissions=True)

        return {
            "room": room.name,
            "room_title": employee.full_name or target_user,
            "existing": False,
            "participant": {
                "email": target_user,
                "full_name": employee.full_name or target_user,
                "user_image": employee.user_image
            }
        }

    finally:
        try:
            lock.release()
        except Exception:
            frappe.log_error(
                title="Netryx direct-chat lock release failed",
                message=frappe.get_traceback()
            )


@frappe.whitelist(methods=["GET"])
def get_messages(room: str, limit: int = 50) -> list:
    """Return recent messages for a room the current user belongs to."""

    current_user = _get_current_user()

    room = (room or "").strip()
    if not room:
        frappe.throw("Select a conversation.")

    try:
        limit = max(1, min(int(limit), 100))
    except (TypeError, ValueError):
        limit = 50

    room_info = frappe.db.get_value(
        "ChatRoom",
        room,
        ["status"],
        as_dict=True
    )

    if not room_info or room_info.status != "Active":
        frappe.throw("This conversation is unavailable.")

    if not _get_active_participant(room, current_user):
        frappe.throw(
            "You are not a participant in this conversation.",
            frappe.PermissionError
        )

    messages = frappe.get_all(
        "ChatMessage",
        filters={"room": room},
        fields=["name", "sender", "content", "sent_at"],
        order_by="sent_at desc, creation desc",
        limit_page_length=limit
    )

    messages.reverse()

    sender_names = {}
    for message in messages:
        if message.sender not in sender_names:
            sender_names[message.sender] = (
                frappe.db.get_value("User", message.sender, "full_name")
                or message.sender
            )

        message["sender_name"] = sender_names[message.sender]
        message["is_mine"] = message.sender == current_user

    return messages


@frappe.whitelist(methods=["POST"])
def send_message(room: str, content: str) -> dict:
    """Send a message to an active conversation the user belongs to."""

    current_user = _get_current_user()
    require_active_entitlement({"user": current_user}, action="send chat messages")

    room = (room or "").strip()
    content = (content or "").strip()

    if not room:
        frappe.throw("Select a conversation.")

    if not content:
        frappe.throw("Message cannot be empty.")

    if len(content) > 4000:
        frappe.throw("Message cannot exceed 4000 characters.")

    room_info = frappe.db.get_value(
        "ChatRoom",
        room,
        ["status"],
        as_dict=True
    )

    if not room_info or room_info.status != "Active":
        frappe.throw("This conversation is unavailable.")

    if not _get_active_participant(room, current_user):
        frappe.throw(
            "You are not a participant in this conversation.",
            frappe.PermissionError
        )

    sent_at = now_datetime()

    message = frappe.get_doc({
        "doctype": "ChatMessage",
        "room": room,
        "sender": current_user,
        "content": content,
        "sent_at": sent_at
    })

    message.insert(ignore_permissions=True)

    frappe.db.set_value(
        "ChatRoom",
        room,
        "last_message_at",
        sent_at
    )

    sender_name = (
        frappe.db.get_value("User", current_user, "full_name")
        or current_user
    )

    return {
        "name": message.name,
        "room": room,
        "sender": current_user,
        "sender_name": sender_name,
        "content": content,
        "sent_at": sent_at,
        "is_mine": True
    }


@frappe.whitelist(methods=["POST"])
def mark_read(room: str) -> dict:
    """Update the current user's last-read timestamp for a room."""

    current_user = _get_current_user()
    require_active_entitlement({"user": current_user}, action="mark chat messages as read")

    room = (room or "").strip()
    if not room:
        frappe.throw("Select a conversation.")

    room_info = frappe.db.get_value(
        "ChatRoom",
        room,
        ["status"],
        as_dict=True
    )

    if not room_info or room_info.status != "Active":
        frappe.throw("This conversation is unavailable.")

    participant = frappe.db.get_value(
        "ChatParticipant",
        {
            "room": room,
            "user": current_user,
            "status": "Active"
        },
        "name"
    )

    if not participant:
        frappe.throw(
            "You are not a participant in this conversation.",
            frappe.PermissionError
        )

    last_read_at = now_datetime()

    frappe.db.set_value(
        "ChatParticipant",
        participant,
        "last_read_at",
        last_read_at
    )

    return {
        "room": room,
        "last_read_at": last_read_at
    }
