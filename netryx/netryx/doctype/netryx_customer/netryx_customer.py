import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, validate_email_address


class NetryxCustomer(Document):
	def validate(self) -> None:
		self.customer_code = (self.customer_code or "").strip().upper()
		self.customer_name = (self.customer_name or "").strip()
		if not self.customer_code:
			frappe.throw(_("Customer code is required."))
		if not self.customer_name:
			frappe.throw(_("Customer name is required."))

		dup = frappe.db.get_value(
			"Netryx Customer",
			{"customer_code": self.customer_code, "name": ["!=", self.name or ""]},
			"name",
		)
		if dup:
			frappe.throw(_("Customer code '{0}' is already in use ({1}).").format(self.customer_code, dup))

		if self.email:
			self.email = self.email.strip().lower()
			validate_email_address(self.email, throw=True)
		if flt(self.credit_limit) < 0:
			frappe.throw(_("Credit limit cannot be negative."))
		if cint(self.payment_terms_days) < 0:
			frappe.throw(_("Payment terms cannot be negative."))
