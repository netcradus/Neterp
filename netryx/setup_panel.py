import frappe

PANELS = [
    ("Netryx Main", "sliders-soft"),
    ("Netryx Dashboards", "calculator-soft"),
    ("Netryx Applications", "storefront-soft"),
    ("Netryx Layouts", "sliders-soft"),
]


def run():
    module = "Netryx" if frappe.db.exists("Module Def", "Netryx") else None
    for title, icon in PANELS:
        if not frappe.db.exists("Sidebar", {"title": title}):
            doc = frappe.new_doc("Sidebar")
            doc.title = title
            doc.app = "netryx"
            doc.header_icon = icon
            doc.standard = 0
            if module:
                doc.module = module
            doc.insert(ignore_permissions=True)

    if not frappe.db.exists("Dock", {"app": "netryx"}):
        dock = frappe.new_doc("Dock")
        dock.app = "netryx"
        dock.mount_on = "erpnext"
        dock.standard = 0
        for title, icon in PANELS:
            dock.append("items", {
                "link_type": "Sidebar",
                "link_to": title,
                "icon": icon,
                "title": title.replace("Netryx ", ""),
            })
        dock.insert(ignore_permissions=True)

    frappe.db.commit()
    child = frappe.get_meta("Sidebar").get_field("items").options
    print("SIDEBAR ITEM FIELDS:", [(f.fieldname, f.fieldtype, f.options) for f in frappe.get_meta(child).fields])
    print("DOCKS:", frappe.get_all("Dock", pluck="name"))
    print("SIDEBARS:", frappe.get_all("Sidebar", filters={"app": "netryx"}, pluck="name"))
