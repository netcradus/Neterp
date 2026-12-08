import frappe
from frappe.utils import now_datetime


def _get_current_user():
    user = frappe.session.user

    if not user or user == "Guest":
        frappe.throw("Login required", frappe.PermissionError)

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


@frappe.whitelist()
def start_direct_chat(target_user):
    """Create or retrieve a one-to-one conversation."""

    current_user = _get_current_user()

    target_user = (target_user or "").strip()

    if not target_user:
        frappe.throw("Select an employee.")

    if target_user == current_user:
        frappe.throw("You cannot start a chat with yourself.")

    employee = frappe.db.get_value(
        "User",
        target_user,
        ["enabled", "user_type", "full_name"],
        as_dict=True
    )

    if (
        not employee
        or not employee.enabled
        or employee.user_type != "System User"
    ):
        frappe.throw("The selected employee is unavailable.")

    # Find active rooms belonging to the current user.
    my_rooms = frappe.get_all(
        "ChatParticipant",
        filters={
            "user": current_user,
            "status": "Active"
        },
        pluck="room"
    )

    # Find active rooms belonging to the selected employee.
    their_rooms = frappe.get_all(
        "ChatParticipant",
        filters={
            "user": target_user,
            "status": "Active"
        },
        pluck="room"
    )

    common_rooms = set(my_rooms).intersection(their_rooms)

    # Reuse an existing active direct conversation.
    if common_rooms:
        existing_room = frappe.get_all(
            "ChatRoom",
            filters={
                "name": ["in", list(common_rooms)],
                "room_type": "Direct",
                "status": "Active"
            },
            fields=["name", "room_title", "room_type"],
            limit_page_length=1
        )

        if existing_room:
            return {
                "room": existing_room[0].name,
                "room_title": existing_room[0].room_title,
                "existing": True
            }

    # Create a new direct conversation.
    room = frappe.get_doc({
        "doctype": "ChatRoom",
        "room_title": employee.full_name or target_user,
        "room_type": "Direct",
        "status": "Active",
        "created_by": current_user
    })

    room.insert(ignore_permissions=True)

    timestamp = now_datetime()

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
        "room_title": room.room_title,
        "existing": False
    }
