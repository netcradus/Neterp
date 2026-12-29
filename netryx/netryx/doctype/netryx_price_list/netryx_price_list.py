import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from netryx.master_data.validators import (
	PRICE_LIST_CLASSIFICATION_SET,
	assert_case_insensitive_unique,
	normalize_code,
	normalize_text,
	validate_currency_code,
)


class NetryxPriceList(Document):
	def validate(self) -> None:
		self.price_list_name = normalize_text(self.price_list_name)
		self.price_list_code = normalize_code(self.price_list_code)
		self.classification = normalize_text(self.classification) or "Selling"
		self.description = (self.description or "").strip()
		self.is_active = 1 if cint(self.is_active if self.is_active is not None else 1) else 0

		if not self.price_list_name:
			frappe.throw(_("Price list name is required."), frappe.ValidationError)
		if not self.price_list_code:
			frappe.throw(_("Price list code is required."), frappe.ValidationError)
		if self.classification not in PRICE_LIST_CLASSIFICATION_SET:
			frappe.throw(
				_("Invalid classification '{0}'. Must be Selling or Buying.").format(self.classification),
				frappe.ValidationError,
			)

		try:
			self.currency = validate_currency_code(self.currency)
		except ValueError as exc:
			frappe.throw(_(str(exc)), frappe.ValidationError)

		assert_case_insensitive_unique(
			"Netryx Price List",
			"price_list_code",
			self.price_list_code,
			exclude_name=self.name,
			label="Price list code",
		)
		assert_case_insensitive_unique(
			"Netryx Price List",
			"price_list_name",
			self.price_list_name,
			exclude_name=self.name,
			label="Price list name",
		)

		if not self.is_new() and frappe.db.table_exists("Netryx Item Price"):
			prev = self.get_doc_before_save()
			if prev:
				if callable(getattr(frappe.db, "sql", None)):
					frappe.db.sql("SELECT name FROM `tabNetryx Price List` WHERE name=%s FOR UPDATE", self.name)
					dependent_rows = frappe.db.sql(
						"SELECT name FROM `tabNetryx Item Price` WHERE price_list=%s FOR UPDATE", self.name
					)
					dependent = dependent_rows[0][0] if dependent_rows else None
				else:
					dependent = frappe.db.get_value(
						"Netryx Item Price", {"price_list": self.name}, "name"
					)
				if prev.is_active and not self.is_active and dependent:
					frappe.throw(
						_("Cannot deactivate Price List '{0}' because Item Price '{1}' depends on it.").format(
							self.price_list_name, dependent
						),
						frappe.ValidationError,
					)
				if normalize_code(prev.currency) != self.currency and dependent:
					frappe.throw(
						_("Cannot change currency for Price List '{0}' because dependent Item Price records exist.").format(
							self.price_list_name
						),
						frappe.ValidationError,
					)

	def on_trash(self) -> None:
		if frappe.db.table_exists("Netryx Item Price"):
			if callable(getattr(frappe.db, "sql", None)):
				frappe.db.sql("SELECT name FROM `tabNetryx Price List` WHERE name=%s FOR UPDATE", self.name)
				dep_rows = frappe.db.sql(
					"SELECT name FROM `tabNetryx Item Price` WHERE price_list=%s FOR UPDATE", self.name
				)
				dep = dep_rows[0][0] if dep_rows else None
			else:
				dep = frappe.db.get_value("Netryx Item Price", {"price_list": self.name}, "name")
			if dep:
				frappe.throw(
					_("Cannot delete Price List '{0}' because Item Price '{1}' depends on it.").format(
						self.price_list_name, dep
					),
					frappe.LinkExistsError,
				)
