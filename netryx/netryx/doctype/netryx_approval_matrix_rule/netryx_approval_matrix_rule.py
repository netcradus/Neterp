# Copyright (c) 2026, Netcradus and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class NetryxApprovalMatrixRule(Document):
	def validate(self):
		from netryx.workflow_engine.engine import validate_matrix_rule

		validate_matrix_rule(self)
