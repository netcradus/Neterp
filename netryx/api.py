import frappe
from frappe.utils import getdate, today


@frappe.whitelist()
def create_staff(first_name, email, password, modules=None):

    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw("Login required")

    if frappe.db.exists("User", email):
        frappe.throw("User already exists")

    user = frappe.get_doc({
        "doctype": "User",
        "email": email,
        "first_name": first_name,
        "enabled": 1,
        "send_welcome_email": 0
    })

    user.new_password = password

    user.append("roles", {
        "role": "Staff"
    })

    user.insert(ignore_permissions=True)

    if isinstance(modules, str):
        modules = frappe.parse_json(modules)

    for module in modules or []:

        frappe.get_doc({
            "doctype": "Netryx User Module Access",
            "user": user.name,
            "module": module,
            "enabled": 1
        }).insert(ignore_permissions=True)

    return {
        "success": True,
        "user": user.name
    }


@frappe.whitelist()
def get_user_modules(user=None):

    user = user or frappe.session.user

    records = frappe.get_all(
        "Netryx User Module Access",
        filters={
            "user": user,
            "enabled": 1
        },
        fields=["module"]
    )

    return [r.module for r in records]

# NETRYX_PROFILE_SECURITY_APIS

from frappe.utils import getdate, today


def _current_user_doc():
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw("Login required", frappe.AuthenticationError)
    return frappe.get_doc("User", user)


@frappe.whitelist(methods=["GET"])
def get_my_profile():
    user = _current_user_doc()

    age = None
    if user.birth_date:
        dob = getdate(user.birth_date)
        current = getdate(today())
        age = current.year - dob.year - (
            (current.month, current.day) < (dob.month, dob.day)
        )

    return {
        "name": user.full_name or user.first_name or user.name,
        "first_name": user.first_name or "",
        "middle_name": user.middle_name or "",
        "last_name": user.last_name or "",
        "email": user.email,
        "birth_date": str(user.birth_date) if user.birth_date else "",
        "age": age,
        "user_image": user.user_image or "",
        "phone": user.phone or "",
        "mobile_no": user.mobile_no or "",
        "location": user.location or "",
        "bio": user.bio or "",
    }


@frappe.whitelist(methods=["POST"])
def update_my_profile(
    first_name,
    middle_name=None,
    last_name=None,
    birth_date=None,
    phone=None,
    mobile_no=None,
    location=None,
    bio=None,
):
    user = _current_user_doc()

    first_name = (first_name or "").strip()
    if not first_name:
        frappe.throw("First name is required.")

    user.first_name = first_name
    user.middle_name = (middle_name or "").strip()
    user.last_name = (last_name or "").strip()

    if birth_date:
        dob = getdate(birth_date)
        if dob > getdate(today()):
            frappe.throw("Date of birth cannot be in the future.")
        user.birth_date = dob
    else:
        user.birth_date = None

    user.phone = (phone or "").strip()
    user.mobile_no = (mobile_no or "").strip()
    user.location = (location or "").strip()
    user.bio = (bio or "").strip()

    user.save(ignore_permissions=True)
    return get_my_profile()


@frappe.whitelist(methods=["POST"])
def change_my_password(old_password, new_password):
    _current_user_doc()

    if not old_password or not new_password:
        frappe.throw("Current and new passwords are required.")

    # Use Frappe's own password policy, reuse checks, password hashing,
    # session handling, and authenticated old-password verification.
    from frappe.core.doctype.user.user import update_password

    return update_password(
        new_password=new_password,
        old_password=old_password,
        logout_all_sessions=1,
    )


@frappe.whitelist(methods=["POST"])
def delete_my_account(old_password, confirmation):
    user = _current_user_doc()
    username = frappe.session.user

    if username in ("Administrator", "Guest"):
        frappe.throw("This system account cannot be deleted.")

    if confirmation != "DELETE MY ACCOUNT":
        frappe.throw("The confirmation phrase does not match.")

    if not old_password:
        frappe.throw("Your current password is required.")

    # Re-authenticate the current session.
    frappe.local.login_manager.check_password(username, old_password)

    roles = set(frappe.get_roles(username))
    if "System Manager" in roles:
        managers = frappe.get_all(
            "Has Role",
            filters={"role": "System Manager", "parenttype": "User"},
            pluck="parent",
        )
        other_active_managers = [
            manager for manager in set(managers)
            if manager != username
            and frappe.db.get_value("User", manager, "enabled")
        ]
        if not other_active_managers:
            frappe.throw(
                "You are the last active System Manager. "
                "Assign another active System Manager before deleting this account."
            )

    # Let Frappe run the normal User deletion lifecycle and link checks.
    frappe.delete_doc("User", username, ignore_permissions=True)

    return {"success": True, "message": "Account deletion completed."}

