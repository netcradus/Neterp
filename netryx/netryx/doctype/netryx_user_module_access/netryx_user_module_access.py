# Copyright (c) 2026, Netcradus and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class NetryxUserModuleAccess(Document):
	def validate(self):
		duplicate = frappe.db.exists(
			"Netryx User Module Access",
			{"user": self.user, "module": self.module, "name": ["!=", self.name]},
		)
		if duplicate:
			frappe.throw(_("{0} already has a record for module {1}.").format(self.user, self.module))
