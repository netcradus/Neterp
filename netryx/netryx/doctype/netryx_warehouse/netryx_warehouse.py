import frappe
from frappe import _
from frappe.model.document import Document


class NetryxWarehouse(Document):
	def validate(self) -> None:
		self.warehouse_code = (self.warehouse_code or "").strip().upper()
		self.warehouse_name = (self.warehouse_name or "").strip()
		if not self.warehouse_code:
			frappe.throw(_("Warehouse code is required."))
		if not self.warehouse_name:
			frappe.throw(_("Warehouse name is required."))

		dup = frappe.db.get_value(
			"Netryx Warehouse",
			{"warehouse_code": self.warehouse_code, "name": ["!=", self.name or ""]},
			"name",
		)
		if dup:
			frappe.throw(_("Warehouse code '{0}' is already in use ({1}).").format(self.warehouse_code, dup))

		if self.is_default and getattr(self, "status", None) == "Inactive":
			frappe.throw(_("An Inactive warehouse cannot be set as the default warehouse."))

		if self.is_default:
			others = frappe.get_all(
				"Netryx Warehouse",
				filters={"is_default": 1, "name": ["!=", self.name or ""]},
				pluck="name",
			)
			for other in others:
				frappe.db.set_value("Netryx Warehouse", other, "is_default", 0)
