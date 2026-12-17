# Copyright (c) 2026, Netcradus and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class NetryxApprovalLog(Document):
	def validate(self):
		if not self.is_new():
			frappe.throw(_("Approval history is append-only and cannot be modified."))

	def on_trash(self):
		if not frappe.flags.in_test:
			frappe.throw(_("Approval history is append-only and cannot be deleted."))
