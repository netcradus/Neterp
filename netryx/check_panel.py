import frappe


def run():
    print("MODULE DEF Netryx:", frappe.db.exists("Module Def", "Netryx"))
    print("MODULES netryx:", frappe.get_all("Module Def", filters={"app_name": "netryx"}, pluck="name"))
    d = frappe.get_doc("Dock", {"app": "netryx"})
    print("DOCK:", d.name, d.app, d.mount_on, d.standard, [i.title for i in d.items])
    for s in frappe.get_all("Sidebar", filters={"app": "netryx"}, fields=["name", "module", "standard"]):
        print("SIDEBAR:", s)
    try:
        from frappe.boot import get_module_sidebars
        keys = list(get_module_sidebars().keys())
        print("IN BOOT:", [k for k in keys if "Netryx" in k], "of", len(keys))
    except Exception as e:
        print("BOOT ERROR:", repr(e))
