"""Idempotent setup for the Tenant Admin roles.

Run once per site (safe to run again):
    bench --site <site> execute netryx.tenant_admin.setup.ensure_roles
"""

import frappe

from netryx.tenant_admin.constants import ROLE_TENANT_ADMIN, ROLE_TENANT_STAFF, TENANT_HOME_PAGE

ROLE_DEFINITIONS = {
	# home_page sends these users to the Tenant workspace right after login.
	ROLE_TENANT_ADMIN: {"desk_access": 1, "home_page": TENANT_HOME_PAGE},
	ROLE_TENANT_STAFF: {"desk_access": 1, "home_page": TENANT_HOME_PAGE},
}


def ensure_roles() -> None:
	for role_name, values in ROLE_DEFINITIONS.items():
		if frappe.db.exists("Role", role_name):
			role = frappe.get_doc("Role", role_name)
			changed = False
			for key, value in values.items():
				if role.get(key) != value:
					role.set(key, value)
					changed = True
			if changed:
				role.save(ignore_permissions=True)
		else:
			frappe.get_doc({"doctype": "Role", "role_name": role_name, **values}).insert(ignore_permissions=True)
	frappe.db.commit()
