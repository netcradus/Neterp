import frappe

from netryx.tenant_api.guards import require_authenticated_tenant_user


@frappe.whitelist(methods=["GET"])
def search_employees(search: str | None = None, limit: int = 20) -> list[dict]:
    """Return searchable internal employees from the current ERP site."""

    ctx = require_authenticated_tenant_user()

    try:
        limit = max(1, min(int(limit), 50))
    except (TypeError, ValueError):
        limit = 20

    current_user = ctx["user"]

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
