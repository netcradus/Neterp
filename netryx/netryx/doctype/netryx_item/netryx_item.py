import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt


class NetryxItem(Document):
	def validate(self) -> None:
		self.item_code = (self.item_code or "").strip().upper()
		self.item_name = (self.item_name or "").strip()
		self.uom = (self.uom or "").strip() or "Nos"
		self.item_group = (getattr(self, "item_group", None) or "").strip()
		self._lock_master_references()
		if not self.item_code:
			frappe.throw(_("Item code / SKU is required."))
		if not self.item_name:
			frappe.throw(_("Item name is required."))

		dup = frappe.db.get_value(
			"Netryx Item",
			{"item_code": self.item_code, "name": ["!=", self.name or ""]},
			"name",
		)
		if dup:
			frappe.throw(_("Item code '{0}' is already in use ({1}).").format(self.item_code, dup))

		if flt(self.standard_buy_rate) < 0:
			frappe.throw(_("Standard buy rate cannot be negative."))
		if flt(self.standard_sell_rate) < 0:
			frappe.throw(_("Standard sell rate cannot be negative."))
		if flt(self.reorder_level) < 0:
			frappe.throw(_("Reorder level cannot be negative."))

		if not self.is_new() and frappe.db.table_exists("Netryx Stock Ledger Entry"):
			prev = self.get_doc_before_save()
			if prev and cint(prev.is_stock_item) != cint(self.is_stock_item):
				if frappe.db.exists("Netryx Stock Ledger Entry", {"item": self.name}):
					frappe.throw(_("Cannot change 'Maintain Stock' once stock ledger entries exist for this item."))

	def _lock_master_references(self) -> None:
		"""Serialize Item saves with UOM and Item Group deactivation checks."""
		db = getattr(frappe, "db", None)
		if not db or not callable(getattr(db, "sql", None)):
			return
		table_exists = getattr(db, "table_exists", None)
		if not callable(table_exists):
			return
		previous = self.get_doc_before_save() if not self.is_new() else None
		uom = getattr(self, "uom", None) or ""
		item_group = getattr(self, "item_group", None) or ""
		if uom and table_exists("Netryx UOM"):
			key = uom.strip().lower()
			rows = db.sql(
				"SELECT name, is_active FROM `tabNetryx UOM` "
				"WHERE LOWER(TRIM(uom_name))=%s OR LOWER(TRIM(abbreviation))=%s "
				"ORDER BY name FOR UPDATE",
				(key, key),
			)
			if (previous is None or getattr(previous, "uom", None) != uom) and any(
				not int(row[1] or 0) for row in rows
			):
				frappe.throw(_("Cannot assign an inactive UOM to an Item."), frappe.ValidationError)
		if item_group and table_exists("Netryx Item Group"):
			key = item_group.strip().lower()
			rows = db.sql(
				"SELECT name, is_active FROM `tabNetryx Item Group` "
				"WHERE name=%s OR LOWER(TRIM(group_name))=%s OR LOWER(TRIM(group_code))=%s "
				"ORDER BY name FOR UPDATE",
				(item_group, key, key),
			)
			if (previous is None or getattr(previous, "item_group", None) != item_group) and any(
				not int(row[1] or 0) for row in rows
			):
				frappe.throw(_("Cannot assign an inactive Item Group to an Item."), frappe.ValidationError)
