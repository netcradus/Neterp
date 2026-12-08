import frappe


def link(label, link_type, link_to):
    return {"type": "Link", "label": label, "link_type": link_type, "link_to": link_to}


def section(label):
    return {"type": "Section Break", "label": label}


PANELS = {
    "Netryx Main": [
        link("Home", "Workspace", "Home"),
        link("Selling", "Workspace", "Selling"),
        link("Buying", "Workspace", "Buying"),
        link("Stock", "Workspace", "Stock"),
        link("Manufacturing", "Workspace", "Manufacturing"),
        link("CRM", "Workspace", "CRM"),
        link("Projects", "Workspace", "Projects"),
    ],
    "Netryx Dashboards": [
        section("Finance"),
        link("Accounting", "Workspace", "Accounting"),
        link("Financial Reports", "Workspace", "Financial Reports"),
        link("Payments", "Workspace", "Payments"),
        link("Invoicing", "Workspace", "Invoicing"),
        section("Sales"),
        link("Sales Analytics", "Workspace", "Selling"),
        link("Customers (CRM)", "Workspace", "CRM"),
        section("Warehouse"),
        link("Inventory", "Workspace", "Stock"),
        link("Purchasing", "Workspace", "Buying"),
        link("Production", "Workspace", "Manufacturing"),
    ],
    "Netryx Applications": [
        link("Calendar", "DocType", "Event"),
        link("Email", "DocType", "Communication"),
        link("Notes", "DocType", "Note"),
        link("To Do", "DocType", "ToDo"),
        link("Workflow and Approvals", "DocType", "Workflow Action"),
    ],
}


def run():
    for title, items in PANELS.items():
        doc = frappe.get_doc("Sidebar", title)
        doc.items = []
        for it in items:
            doc.append("items", it)
        doc.save(ignore_permissions=True)
        print("filled", title, len(items))
    frappe.db.commit()
