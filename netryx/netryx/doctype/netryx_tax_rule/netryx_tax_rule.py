import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from netryx.master_data.validators import (
	MAX_TAX_RATE,
	TAX_TYPE_SET,
	assert_case_insensitive_unique,
	normalize_code,
	normalize_text,
	parse_finite_non_negative_decimal,
	validate_date_range,
)


class NetryxTaxRule(Document):
	def validate(self) -> None:
		self.tax_name = normalize_text(self.tax_name)
		self.tax_code = normalize_code(self.tax_code)
		self.tax_type = normalize_text(self.tax_type) or "VAT"
		self.jurisdiction = normalize_text(self.jurisdiction)
		self.description = (self.description or "").strip()
		self.is_active = 1 if cint(self.is_active if self.is_active is not None else 1) else 0

		if not self.tax_name:
			frappe.throw(_("Tax name is required."), frappe.ValidationError)
		if not self.tax_code:
			frappe.throw(_("Tax code is required."), frappe.ValidationError)
		if self.tax_type not in TAX_TYPE_SET:
			frappe.throw(_("Invalid tax type '{0}'.").format(self.tax_type), frappe.ValidationError)

		try:
			rate_dec = parse_finite_non_negative_decimal(
				self.tax_rate,
				label="Tax rate",
				max_value=MAX_TAX_RATE,
				max_decimals=4,
			)
			start_date, end_date = validate_date_range(
				self.effective_from,
				self.effective_to,
				start_label="Effective From",
				end_label="Effective To",
			)
		except ValueError as exc:
			frappe.throw(_(str(exc)), frappe.ValidationError)

		self.tax_rate = float(rate_dec)
		self.effective_from = start_date
		self.effective_to = end_date

		assert_case_insensitive_unique(
			"Netryx Tax Rule",
			"tax_code",
			self.tax_code,
			exclude_name=self.name,
			label="Tax code",
		)
