import frappe
from frappe import _
from frappe.model.document import Document


class NetryxStockLedgerEntry(Document):
	"""Strictly immutable append-only stock movement record."""

	def validate(self) -> None:
		if not self.is_new():
			frappe.throw(
				_("Stock Ledger Entries are immutable and cannot be modified. Post a reversal entry instead."),
				frappe.PermissionError,
			)
		if not frappe.flags.get("netryx_stock_posting"):
			frappe.throw(
				_("Stock Ledger Entries may only be created through the centralized stock posting service."),
				frappe.PermissionError,
			)

	def before_save(self) -> None:
		if not self.is_new():
			frappe.throw(
				_("Stock Ledger Entries are immutable and cannot be modified. Post a reversal entry instead."),
				frappe.PermissionError,
			)

	def on_trash(self) -> None:
		frappe.throw(
			_("Stock Ledger Entries are immutable and cannot be deleted. Post a reversal entry instead."),
			frappe.PermissionError,
		)
