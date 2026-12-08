import frappe


def _check_billing_access():
    """Allow only the designated Netryx platform billing administrator."""

    user = frappe.session.user

    if user != "administrator@gmail.com":
        frappe.throw(
            "You are not authorized to access Netryx Billing.",
            frappe.PermissionError
        )

    if "System Manager" not in frappe.get_roles(user):
        frappe.throw(
            "System Manager permission is required.",
            frappe.PermissionError
        )


@frappe.whitelist(methods=["GET"])
def get_billing_overview():
    """Read existing ERPNext billing records. Does not create or modify data."""

    _check_billing_access()

    invoices = frappe.get_list(
        "Sales Invoice",
        fields=[
            "name", "customer", "customer_name",
            "posting_date", "due_date", "currency",
            "grand_total", "outstanding_amount", "status"
        ],
        order_by="posting_date desc, creation desc",
        limit_page_length=100
    )

    subscriptions = frappe.get_list(
        "Subscription",
        fields=[
            "name", "party", "company", "status",
            "start_date", "end_date",
            "next_billing_period_start"
        ],
        order_by="creation desc",
        limit_page_length=100
    )

    payments = frappe.get_list(
        "Payment Entry",
        fields=[
            "name", "payment_type", "party",
            "party_name", "posting_date",
            "mode_of_payment", "paid_amount",
            "received_amount", "status"
        ],
        order_by="posting_date desc, creation desc",
        limit_page_length=100
    )

    return {
        "invoices": invoices,
        "subscriptions": subscriptions,
        "payments": payments,
        "counts": {
            "invoices": len(invoices),
            "subscriptions": len(subscriptions),
            "payments": len(payments)
        }
    }
