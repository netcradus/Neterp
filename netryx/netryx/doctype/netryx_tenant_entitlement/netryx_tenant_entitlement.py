# Copyright (c) 2026, Netcradus and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate


class NetryxTenantEntitlement(Document):
	def validate(self):
		if (self.user_limit or 0) < 0:
			frappe.throw(_("User limit cannot be negative."))
		if (self.storage_limit_gb or 0) < 0:
			frappe.throw(_("Storage limit cannot be negative."))
		if self.start_date and self.expiry_date and getdate(self.expiry_date) < getdate(self.start_date):
			frappe.throw(_("Expiry date cannot be before the start date."))
		seen = set()
		for row in self.modules:
			if row.module in seen:
				frappe.throw(_("Module {0} is listed twice.").format(row.module))
			seen.add(row.module)
