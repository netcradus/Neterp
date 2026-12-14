# Copyright (c) 2026, Netcradus and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class NetryxWorkflowDefinition(Document):
	def validate(self):
		from netryx.workflow_engine.engine import validate_definition

		validate_definition(self, for_activation=self.status == "Active")

	def on_update(self):
		from netryx.workflow_engine.engine import clear_definition_cache

		clear_definition_cache()

	def on_trash(self):
		from netryx.workflow_engine.engine import clear_definition_cache

		if self.status != "Draft":
			frappe.throw(_("Only draft workflows can be deleted. Deactivate it instead."))
		if frappe.db.exists("Netryx Approval Request", {"workflow_definition": self.name}):
			frappe.throw(_("This workflow has approval history and cannot be deleted."))
		clear_definition_cache()
