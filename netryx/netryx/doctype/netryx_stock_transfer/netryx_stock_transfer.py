import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, today

from netryx.inventory.stock_ledger import post_stock_entries, reverse_stock_entries
from netryx.inventory.uom_precision import (
	coerce_quantity_value,
	load_uom_precision_overrides,
	validate_quantity_for_uom,
)


class NetryxStockTransfer(Document):
	def validate(self) -> None:
		if not self.posting_date:
			self.posting_date = today()
		if not self.from_warehouse or not self.to_warehouse:
			frappe.throw(_("Source and destination warehouses are required."))
		if self.from_warehouse == self.to_warehouse:
			frappe.throw(_("Source and destination warehouses must be different."))

		for label, wh in (("Source", self.from_warehouse), ("Destination", self.to_warehouse)):
			status = frappe.db.get_value("Netryx Warehouse", wh, "status")
			if status != "Active":
				frappe.throw(_("{0} warehouse '{1}' is not Active.").format(label, wh))

		if not self.items:
			frappe.throw(_("Add at least one item line to transfer."))

		uom_overrides = load_uom_precision_overrides()
		total_qty = 0.0
		for idx, row in enumerate(self.items, start=1):
			qty = flt(row.qty, 6)
			if qty <= 0:
				frappe.throw(_("Row {0}: transfer quantity must be greater than zero.").format(idx))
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
			try:
				row.qty = validate_quantity_for_uom(
					row.qty,
					row.uom,
					settings=uom_overrides,
					field_label=f"Row {idx} transfer quantity",
				)
			except ValueError as exc:
				frappe.throw(_(str(exc)), frappe.ValidationError)
			if not flt(row.valuation_rate):
				row.valuation_rate = flt(item_doc.standard_buy_rate)
			total_qty += flt(row.qty, 6)

		self.total_qty = coerce_quantity_value(flt(total_qty, 6))
		if self.docstatus == 0:
			self.status = "Draft"

	def on_submit(self) -> None:
		entries = []
		for row in self.items:
			rate = flt(row.valuation_rate)
			qty = flt(row.qty, 6)
			entries.append({
				"item": row.item,
				"warehouse": self.from_warehouse,
				"uom": row.uom,
				"voucher_doctype": self.doctype,
				"voucher_name": self.name,
				"voucher_detail_no": row.name or str(row.idx),
				"qty_delta": -qty,
				"valuation_rate": rate,
				"remarks": self.remarks or f"Transfer out to {self.to_warehouse}",
			})
			entries.append({
				"item": row.item,
				"warehouse": self.to_warehouse,
				"uom": row.uom,
				"voucher_doctype": self.doctype,
				"voucher_name": self.name,
				"voucher_detail_no": row.name or str(row.idx),
				"qty_delta": qty,
				"valuation_rate": rate,
				"remarks": self.remarks or f"Transfer in from {self.from_warehouse}",
			})
		post_stock_entries(entries, allow_negative=False)
		self.db_set("status", "Submitted", update_modified=True)

	def on_cancel(self) -> None:
		reverse_stock_entries(
			self.doctype,
			self.name,
			allow_negative=False,
			remarks=f"Cancelled Stock Transfer {self.name}",
		)
		self.db_set("status", "Cancelled", update_modified=True)
