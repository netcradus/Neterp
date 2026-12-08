import frappe


@frappe.whitelist()
def search_employees(search: str | None = None, limit: int = 20):
    """Return searchable internal employees from the current ERP site."""

    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw("Login required", frappe.PermissionError)

    try:
        limit = max(1, min(int(limit), 50))
    except (TypeError, ValueError):
        limit = 20

    current_user = frappe.session.user

    filters = {
        "enabled": 1,
        "user_type": "System User",
        "name": ["not in", ["Administrator", current_user]]
    }

    search = (search or "").strip()[:100]
    or_filters = []

    if search:
        search_pattern = f"%{search}%"
        or_filters = [
            ["User", "full_name", "like", search_pattern],
            ["User", "name", "like", search_pattern]
        ]

    employees = frappe.get_all(
        "User",
        filters=filters,
        or_filters=or_filters,
        fields=["name", "full_name", "user_image"],
        order_by="full_name asc",
        limit_page_length=limit
    )

    return [
        {
            "email": employee.name,
            "full_name": employee.full_name or employee.name,
            "user_image": employee.user_image
        }
        for employee in employees
    ]
