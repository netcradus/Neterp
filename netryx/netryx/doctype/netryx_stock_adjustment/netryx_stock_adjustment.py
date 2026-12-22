import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, today

from netryx.inventory.stock_ledger import post_stock_entries, reverse_stock_entries


class NetryxStockAdjustment(Document):
	def validate(self) -> None:
		if not self.posting_date:
			self.posting_date = today()
		if not self.warehouse:
			frappe.throw(_("Warehouse is required."))
		status = frappe.db.get_value("Netryx Warehouse", self.warehouse, "status")
		if status != "Active":
			frappe.throw(_("Warehouse '{0}' is not Active.").format(self.warehouse))
		if self.direction not in ("Increase", "Decrease"):
			frappe.throw(_("Direction must be Increase or Decrease."))
		self.reason = (self.reason or "").strip()
		if not self.reason:
			frappe.throw(_("A reason is required for stock adjustments."))
		if not self.items:
			frappe.throw(_("Add at least one item line to adjust."))

		total_qty = 0.0
		for idx, row in enumerate(self.items, start=1):
			qty = flt(row.qty, 6)
			if qty <= 0:
				frappe.throw(_("Row {0}: adjustment quantity must be greater than zero.").format(idx))
			item_doc = frappe.db.get_value(
				"Netryx Item",
				row.item,
				["status", "is_stock_item", "standard_buy_rate", "uom", "item_code", "item_name"],
				as_dict=True,
			)
			if not item_doc or item_doc.status != "Active":
				frappe.throw(_("Row {0}: item '{1}' is missing or inactive.").format(idx, row.item))
			if not int(item_doc.is_stock_item or 0):
				frappe.throw(_("Row {0}: item '{1}' is not a stock-maintained item.").format(idx, row.item))
			row.item_code = item_doc.item_code
			row.item_name = item_doc.item_name
			row.uom = item_doc.uom or "Nos"
			if not flt(row.valuation_rate):
				row.valuation_rate = flt(item_doc.standard_buy_rate)
			total_qty += qty

		self.total_qty = flt(total_qty, 6)
		if self.docstatus == 0:
			self.status = "Draft"

	def on_submit(self) -> None:
		sign = 1.0 if self.direction == "Increase" else -1.0
		entries = []
		for row in self.items:
			entries.append({
				"item": row.item,
				"warehouse": self.warehouse,
				"uom": row.uom,
				"voucher_doctype": self.doctype,
				"voucher_name": self.name,
				"voucher_detail_no": row.name or str(row.idx),
				"qty_delta": sign * flt(row.qty, 6),
				"valuation_rate": flt(row.valuation_rate),
				"remarks": f"{self.adjustment_type} ({self.direction}): {self.reason}",
			})
		post_stock_entries(entries, allow_negative=False)
		self.db_set("status", "Submitted", update_modified=True)

	def on_cancel(self) -> None:
		reverse_stock_entries(
			self.doctype,
			self.name,
			allow_negative=False,
			remarks=f"Cancelled Stock Adjustment {self.name}",
		)
		self.db_set("status", "Cancelled", update_modified=True)
