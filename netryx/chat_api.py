import frappe

from netryx.tenant_api.guards import list_tenant_user_names, require_authenticated_tenant_user


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@frappe.whitelist(methods=["GET"])
def search_employees(search: str | None = None, limit: int = 20) -> list[dict]:
    """Return searchable enabled tenant users (never platform or non-tenant accounts)."""

    ctx = require_authenticated_tenant_user()

    if isinstance(limit, bool):
        limit = 20
    else:
        try:
            limit = max(1, min(int(limit), 50))
        except (TypeError, ValueError):
            limit = 20

    current_user = ctx["user"]
    # Strictly scope results to active tenant-scoped users; excludes Administrator,
    # Netryx Super Admin, System Manager, other platform roles, and Website Users.
    tenant_users = [u for u in list_tenant_user_names(enabled_only=True) if u != current_user]
    if not tenant_users:
        return []

    filters = {
        "enabled": 1,
        "user_type": "System User",
        "name": ["in", tenant_users],
    }

    clean_search = (search or "").strip()[:100] if isinstance(search, str) else ""
    or_filters = []

    if clean_search:
        search_pattern = f"%{_escape_like(clean_search)}%"
        or_filters = [
            ["User", "full_name", "like", search_pattern],
            ["User", "name", "like", search_pattern],
        ]

    employees = frappe.get_all(
        "User",
        filters=filters,
        or_filters=or_filters,
        fields=["name", "full_name", "user_image"],
        order_by="full_name asc",
        limit_page_length=limit,
    )

    allowed_set = set(tenant_users)
    return [
        {
            "email": employee.name,
            "full_name": employee.full_name or employee.name,
            "user_image": employee.user_image,
        }
        for employee in employees
        if employee.name in allowed_set
    ]
