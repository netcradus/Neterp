# Copyright (c) 2026, Netcradus and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document

HEX_COLOUR = re.compile(r"^#[0-9A-Fa-f]{6}$")


class NetryxTenantProfile(Document):
	def validate(self):
		self.business_name = (self.business_name or "").strip()
		if not self.business_name:
			frappe.throw(_("Business name is required."))
		for fieldname in ("primary_color", "secondary_color"):
			value = self.get(fieldname)
			if value and not HEX_COLOUR.match(value):
				frappe.throw(_("{0} must be a colour like #FD7004.").format(self.meta.get_label(fieldname)))
