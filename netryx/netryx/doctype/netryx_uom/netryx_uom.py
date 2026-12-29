import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from netryx.inventory.uom_precision import (
	MAX_UOM_NAME_LENGTH,
	normalize_uom_key,
	sync_uom_override,
	validate_precision_int,
)
from netryx.master_data.validators import assert_case_insensitive_unique, normalize_code, normalize_text


class NetryxUOM(Document):
	def validate(self) -> None:
		self.uom_name = normalize_text(self.uom_name)
		self.abbreviation = normalize_code(self.abbreviation)
		self.description = (self.description or "").strip()

		if not self.uom_name:
			frappe.throw(_("UOM name is required."), frappe.ValidationError)
		if len(self.uom_name) > MAX_UOM_NAME_LENGTH:
			frappe.throw(
				_("UOM name must be {0} characters or fewer.").format(MAX_UOM_NAME_LENGTH),
				frappe.ValidationError,
			)
		if not self.abbreviation:
			frappe.throw(_("UOM abbreviation is required."), frappe.ValidationError)
		if len(self.abbreviation) > 16:
			frappe.throw(_("UOM abbreviation must be 16 characters or fewer."), frappe.ValidationError)

		whole = bool(cint(self.must_be_whole_number))
		if whole:
			precision = 0
		else:
			try:
				precision = validate_precision_int(self.quantity_precision, label="Quantity precision")
			except ValueError as exc:
				frappe.throw(_(str(exc)), frappe.ValidationError)
			if precision == 0:
				whole = True

		self.must_be_whole_number = 1 if whole else 0
		self.quantity_precision = precision
		self.is_active = 1 if cint(self.is_active if self.is_active is not None else 1) else 0
		if not self.is_new() and callable(getattr(getattr(frappe, "db", None), "sql", None)):
			frappe.db.sql("SELECT name FROM `tabNetryx UOM` WHERE name=%s FOR UPDATE", self.name)
		prev = self.get_doc_before_save() if not self.is_new() else None
		if prev:
			identity_changed = (
				normalize_uom_key(prev.uom_name) != normalize_uom_key(self.uom_name)
				or normalize_uom_key(prev.abbreviation) != normalize_uom_key(self.abbreviation)
			)
			precision_changed = (
				cint(prev.must_be_whole_number) != cint(self.must_be_whole_number)
				or cint(prev.quantity_precision) != cint(self.quantity_precision)
			)
			if not cint(self.is_active) and cint(prev.is_active):
				self._assert_no_item_references("deactivate")
			if (identity_changed or precision_changed) and self._has_dependents():
				frappe.throw(
					_("Cannot change UOM identity or precision while Items or inventory history depend on '{0}'.").format(prev.uom_name),
					frappe.ValidationError,
				)

		assert_case_insensitive_unique(
			"Netryx UOM",
			"uom_name",
			self.uom_name,
			exclude_name=self.name,
			label="UOM name",
		)
		assert_case_insensitive_unique(
			"Netryx UOM",
			"abbreviation",
			self.abbreviation,
			exclude_name=self.name,
			label="UOM abbreviation",
		)
		for row in frappe.get_all(
			"Netryx UOM", fields=["name", "uom_name", "abbreviation"], limit_page_length=0
		):
			if row.get("name") == self.name:
				continue
			if normalize_uom_key(row.get("uom_name")) == normalize_uom_key(self.abbreviation) or normalize_uom_key(
				row.get("abbreviation")
			) == normalize_uom_key(self.uom_name):
				frappe.throw(
					_("UOM name and abbreviation must not match another UOM identity."),
					frappe.DuplicateEntryError,
				)

	def on_update(self) -> None:
		if not getattr(getattr(frappe, "local", None), "db", None):
			return
		prev = self.get_doc_before_save() if not self.is_new() else None
		prev_label = prev.uom_name if prev else None
		sync_uom_override(
			self.uom_name,
			must_be_whole_number=bool(cint(self.must_be_whole_number)),
			precision=int(self.quantity_precision or 0),
			# Keep the saved rule available for existing Items and historical ledger reversals.
			remove=False,
			previous_uom_label=prev_label,
		)
		if normalize_uom_key(self.abbreviation) != normalize_uom_key(self.uom_name):
			prev = self.get_doc_before_save() if not self.is_new() else None
			sync_uom_override(
				self.abbreviation,
				must_be_whole_number=bool(cint(self.must_be_whole_number)),
				precision=int(self.quantity_precision or 0),
				remove=False,
				previous_uom_label=prev.abbreviation if prev else None,
			)

	def _matching_keys(self) -> set[str]:
		return {normalize_uom_key(self.uom_name), normalize_uom_key(self.abbreviation)} - {""}

	def _has_dependents(self) -> bool:
		keys = self._matching_keys()
		if frappe.db.table_exists("Netryx Item"):
			if self._find_item_reference(keys):
				return True
		if frappe.db.table_exists("Netryx Stock Ledger Entry"):
			if callable(getattr(frappe.db, "sql", None)):
				query_keys = tuple(sorted(keys))
				if len(query_keys) == 1:
					query_keys = (query_keys[0], query_keys[0])
				return bool(
					frappe.db.sql(
						"SELECT name FROM `tabNetryx Stock Ledger Entry` "
						"WHERE LOWER(TRIM(uom)) IN (%s, %s) LIMIT 1 FOR UPDATE",
						query_keys,
					)
				)
			for row in frappe.get_all(
				"Netryx Stock Ledger Entry", fields=["uom"], limit_page_length=0
			):
				if normalize_uom_key(row.get("uom")) in keys:
					return True
		return False

	def _find_item_reference(self, keys: set[str]):
		if callable(getattr(frappe.db, "sql", None)):
			query_keys = tuple(sorted(keys))
			if len(query_keys) == 1:
				query_keys = (query_keys[0], query_keys[0])
			rows = frappe.db.sql(
				"SELECT name, item_code FROM `tabNetryx Item` "
				"WHERE LOWER(TRIM(uom)) IN (%s, %s) FOR UPDATE",
				query_keys,
			)
			return rows[0] if rows else None
		for item in frappe.get_all("Netryx Item", fields=["name", "item_code", "uom"], limit_page_length=0):
			if normalize_uom_key(item.get("uom")) in keys:
				return item.get("name"), item.get("item_code")
		return None

	def _assert_no_item_references(self, action: str) -> None:
		keys = self._matching_keys()
		if frappe.db.table_exists("Netryx Item"):
			item = self._find_item_reference(keys)
			if item:
				frappe.throw(
					_("Cannot {0} UOM '{1}' because Item '{2}' uses it.").format(
						action, self.uom_name, item[1] or item[0]
					),
					frappe.ValidationError,
				)

	def on_trash(self) -> None:
		if callable(getattr(getattr(frappe, "db", None), "sql", None)):
			frappe.db.sql("SELECT name FROM `tabNetryx UOM` WHERE name=%s FOR UPDATE", self.name)
		keys = self._matching_keys()
		if frappe.db.table_exists("Netryx Item"):
			item = self._find_item_reference(keys)
			if item:
				frappe.throw(
					_("Cannot delete UOM '{0}' because Item '{1}' uses it.").format(
						self.uom_name, item[1] or item[0]
					),
					frappe.LinkExistsError,
				)
		if frappe.db.table_exists("Netryx Stock Ledger Entry"):
			for sle in frappe.get_all(
				"Netryx Stock Ledger Entry", fields=["uom"], limit_page_length=0
			):
				if normalize_uom_key(sle.get("uom")) in keys:
					frappe.throw(
						_("Cannot delete UOM '{0}' because stock ledger history references it.").format(
							self.uom_name
						),
						frappe.LinkExistsError,
					)
		if getattr(getattr(frappe, "local", None), "db", None):
			for label in {self.uom_name, self.abbreviation}:
				sync_uom_override(
					label,
					must_be_whole_number=True,
					precision=0,
					remove=True,
				)
