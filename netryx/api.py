import frappe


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
