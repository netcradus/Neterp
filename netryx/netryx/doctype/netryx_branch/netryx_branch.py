import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from netryx.master_data.validators import normalize_code, normalize_text

ALLOWED_STATUSES = ("Active", "Inactive")


class NetryxBranch(Document):
	def validate(self) -> None:
		self.branch_code = normalize_code(self.branch_code)
		self.branch_name = normalize_text(self.branch_name)
		self.company = normalize_text(self.company)
		self.status = normalize_text(self.status) or "Active"
		self.phone = normalize_text(self.phone)
		self.email = normalize_text(self.email)
		self.address = (self.address or "").strip()

		if not self.branch_code:
			frappe.throw(_("Branch code is required."), frappe.ValidationError)
		if len(self.branch_code) > 30:
			frappe.throw(_("Branch code must be 30 characters or fewer."), frappe.ValidationError)
		if not self.branch_name:
			frappe.throw(_("Branch name is required."), frappe.ValidationError)
		if len(self.branch_name) > 140:
			frappe.throw(_("Branch name must be 140 characters or fewer."), frappe.ValidationError)
		if not self.company:
			frappe.throw(_("Parent company is required."), frappe.ValidationError)
		if self.status not in ALLOWED_STATUSES:
			frappe.throw(_("Branch status must be Active or Inactive."), frappe.ValidationError)

		self.is_default = 1 if cint(self.is_default) else 0
		if self.status != "Active" and self.is_default:
			frappe.throw(_("An inactive branch cannot be marked as default."), frappe.ValidationError)

		prev = self.get_doc_before_save() if not self.is_new() else None
		company_changed = prev is None or getattr(prev, "company", None) != self.company
		activating = prev is None or (getattr(prev, "status", None) != "Active" and self.status == "Active")

		db = getattr(frappe, "db", None)
		if db and callable(getattr(db, "sql", None)):
			company_rows = db.sql(
				"SELECT name, status FROM `tabNetryx Company` WHERE name=%s FOR UPDATE",
				(self.company,),
			)
			if not company_rows:
				frappe.throw(_("Parent company '{0}' was not found.").format(self.company), frappe.ValidationError)
			company_status = company_rows[0][1]
			if (company_changed or activating) and company_status != "Active":
				frappe.throw(
					_("Cannot assign or activate a branch under inactive company '{0}'.").format(self.company),
					frappe.ValidationError,
				)

			dup_code = db.sql(
				"SELECT name FROM `tabNetryx Branch` "
				"WHERE company=%s AND LOWER(TRIM(branch_code))=%s AND name!=%s LIMIT 1",
				(self.company, self.branch_code.lower(), self.name or ""),
			)
			if dup_code:
				frappe.throw(
					_("Branch code '{0}' already exists for this company.").format(self.branch_code),
					frappe.ValidationError,
				)
			dup_name = db.sql(
				"SELECT name FROM `tabNetryx Branch` "
				"WHERE company=%s AND LOWER(TRIM(branch_name))=%s AND name!=%s LIMIT 1",
				(self.company, self.branch_name.lower(), self.name or ""),
			)
			if dup_name:
				frappe.throw(
					_("Branch name '{0}' already exists for this company.").format(self.branch_name),
					frappe.ValidationError,
				)

	def on_update(self) -> None:
		if cint(self.is_default) and self.status == "Active" and callable(getattr(getattr(frappe, "db", None), "sql", None)):
			frappe.db.sql(
				"UPDATE `tabNetryx Branch` SET is_default=0 "
				"WHERE company=%s AND name!=%s AND is_default=1",
				(self.company, self.name),
			)
