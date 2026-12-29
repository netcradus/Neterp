import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from netryx.master_data.validators import (
	assert_case_insensitive_unique,
	normalize_code,
	normalize_text,
	parse_iso_date,
	validate_currency_code,
)

ALLOWED_STATUSES = ("Active", "Inactive")


class NetryxCompany(Document):
	def validate(self) -> None:
		self.company_code = normalize_code(self.company_code)
		self.company_name = normalize_text(self.company_name)
		self.status = normalize_text(self.status) or "Active"
		self.country = normalize_text(self.country)
		self.tax_id = normalize_text(self.tax_id)
		self.description = (self.description or "").strip()

		if not self.company_code:
			frappe.throw(_("Company code is required."), frappe.ValidationError)
		if len(self.company_code) > 30:
			frappe.throw(_("Company code must be 30 characters or fewer."), frappe.ValidationError)
		if not self.company_name:
			frappe.throw(_("Company name is required."), frappe.ValidationError)
		if len(self.company_name) > 140:
			frappe.throw(_("Company name must be 140 characters or fewer."), frappe.ValidationError)
		if self.status not in ALLOWED_STATUSES:
			frappe.throw(_("Company status must be Active or Inactive."), frappe.ValidationError)

		try:
			self.default_currency = validate_currency_code(self.default_currency or "INR")
		except ValueError as exc:
			frappe.throw(_(str(exc)), frappe.ValidationError)

		try:
			fy_start = parse_iso_date(self.fiscal_year_start, label="Fiscal year start")
			fy_end = parse_iso_date(self.fiscal_year_end, label="Fiscal year end")
		except ValueError as exc:
			frappe.throw(_(str(exc)), frappe.ValidationError)

		if fy_start and fy_end and fy_start >= fy_end:
			frappe.throw(_("Fiscal year start must be earlier than fiscal year end."), frappe.ValidationError)
		self.fiscal_year_start = fy_start
		self.fiscal_year_end = fy_end

		self.is_default = 1 if cint(self.is_default) else 0
		if self.status != "Active" and self.is_default:
			frappe.throw(_("An inactive company cannot be marked as default."), frappe.ValidationError)

		db = getattr(frappe, "db", None)
		if not self.is_new() and db and callable(getattr(db, "sql", None)):
			locked = db.sql(
				"SELECT name, status FROM `tabNetryx Company` WHERE name=%s FOR UPDATE",
				(self.name,),
			)
			if not locked:
				frappe.throw(_("Company not found."), frappe.DoesNotExistError)
			prev_status = locked[0][1]
			if prev_status == "Active" and self.status == "Inactive":
				if db.table_exists("Netryx Branch"):
					active_branches = db.sql(
						"SELECT name FROM `tabNetryx Branch` WHERE company=%s AND status='Active' LIMIT 1 FOR UPDATE",
						(self.name,),
					)
					if active_branches:
						frappe.throw(
							_("Cannot deactivate company '{0}' while active branches belong to it.").format(self.company_name),
							frappe.ValidationError,
						)

		assert_case_insensitive_unique(
			"Netryx Company",
			"company_code",
			self.company_code,
			exclude_name=self.name,
			label="Company code",
		)
		assert_case_insensitive_unique(
			"Netryx Company",
			"company_name",
			self.company_name,
			exclude_name=self.name,
			label="Company name",
		)

	def on_update(self) -> None:
		if cint(self.is_default) and self.status == "Active" and callable(getattr(getattr(frappe, "db", None), "sql", None)):
			frappe.db.sql(
				"UPDATE `tabNetryx Company` SET is_default=0 WHERE name!=%s AND is_default=1",
				(self.name,),
			)
