import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt


class NetryxItem(Document):
	def validate(self) -> None:
		self.item_code = (self.item_code or "").strip().upper()
		self.item_name = (self.item_name or "").strip()
		self.uom = (self.uom or "").strip() or "Nos"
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
