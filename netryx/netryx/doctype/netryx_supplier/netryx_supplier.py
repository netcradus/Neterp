import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, validate_email_address


class NetryxSupplier(Document):
	def validate(self) -> None:
		self.supplier_code = (self.supplier_code or "").strip().upper()
		self.supplier_name = (self.supplier_name or "").strip()
		if not self.supplier_code:
			frappe.throw(_("Supplier code is required."))
		if not self.supplier_name:
			frappe.throw(_("Supplier name is required."))

		dup = frappe.db.get_value(
			"Netryx Supplier",
			{"supplier_code": self.supplier_code, "name": ["!=", self.name or ""]},
			"name",
		)
		if dup:
			frappe.throw(_("Supplier code '{0}' is already in use ({1}).").format(self.supplier_code, dup))

		if self.email:
			self.email = self.email.strip().lower()
			validate_email_address(self.email, throw=True)
		if cint(self.lead_time_days) < 0:
			frappe.throw(_("Lead time cannot be negative."))
		if cint(self.payment_terms_days) < 0:
			frappe.throw(_("Payment terms cannot be negative."))
