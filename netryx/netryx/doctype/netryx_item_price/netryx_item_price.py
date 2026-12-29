import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from netryx.master_data.validators import (
	MAX_PRICE_DECIMALS,
	date_ranges_overlap,
	normalize_code,
	normalize_text,
	parse_finite_non_negative_decimal,
	parse_iso_date,
	validate_currency_code,
	validate_date_range,
)


class NetryxItemPrice(Document):
	def validate(self) -> None:
		self.item = normalize_text(self.item)
		self.price_list = normalize_text(self.price_list)
		self.is_active = 1 if cint(self.is_active if self.is_active is not None else 1) else 0

		if not self.item:
			frappe.throw(_("Item is required."), frappe.ValidationError)
		if not self.price_list:
			frappe.throw(_("Price List is required."), frappe.ValidationError)

		db = getattr(frappe, "db", None)
		use_sql_locks = bool(db and callable(getattr(db, "sql", None)))
		if use_sql_locks:
			# Lock order matches NetryxPriceList: Item -> Price List -> Item Price.
			# Locking current target rows first guarantees authoritative status and
			# currency reads under MariaDB REPEATABLE READ without deadlocks.
			item_rows = db.sql(
				"SELECT status FROM `tabNetryx Item` WHERE name=%s FOR UPDATE",
				self.item,
			)
			list_rows = db.sql(
				"SELECT currency, is_active, price_list_name FROM `tabNetryx Price List` WHERE name=%s FOR UPDATE",
				self.price_list,
			)
			if not item_rows:
				frappe.throw(_("Item '{0}' does not exist.").format(self.item), frappe.ValidationError)
			if not list_rows:
				frappe.throw(
					_("Price List '{0}' does not exist.").format(self.price_list),
					frappe.ValidationError,
				)
			item_status = item_rows[0][0]
			pl_currency = normalize_code(list_rows[0][0])
			pl_active = list_rows[0][1]
			pl_name = list_rows[0][2] or self.price_list

			prev = None
			if not self.is_new():
				prev_rows = db.sql(
					"SELECT item, price_list, is_active FROM `tabNetryx Item Price` WHERE name=%s FOR UPDATE",
					self.name,
				)
				if not prev_rows:
					frappe.throw(
						_("Item Price '{0}' no longer exists.").format(self.name),
						frappe.DoesNotExistError,
					)
				prev = frappe._dict(
					item=prev_rows[0][0],
					price_list=prev_rows[0][1],
					is_active=prev_rows[0][2],
				)
		else:
			if not frappe.db.exists("Netryx Item", self.item):
				frappe.throw(_("Item '{0}' does not exist.").format(self.item), frappe.ValidationError)
			if not frappe.db.exists("Netryx Price List", self.price_list):
				frappe.throw(
					_("Price List '{0}' does not exist.").format(self.price_list),
					frappe.ValidationError,
				)
			item_status = frappe.db.get_value("Netryx Item", self.item, "status")
			pl_meta = frappe.db.get_value(
				"Netryx Price List",
				self.price_list,
				["currency", "is_active", "price_list_name"],
				as_dict=True,
			)
			pl_currency = normalize_code(pl_meta.currency if pl_meta else "")
			pl_active = pl_meta.is_active if pl_meta else 0
			pl_name = (pl_meta.price_list_name if pl_meta else None) or self.price_list
			prev = None if self.is_new() else self.get_doc_before_save()

		item_changed = prev is None or normalize_text(prev.item) != self.item
		price_list_changed = prev is None or normalize_text(prev.price_list) != self.price_list
		needs_active_item = bool(self.is_active) or item_changed
		needs_active_price_list = bool(self.is_active) or price_list_changed

		if needs_active_item and item_status != "Active":
			frappe.throw(
				_("Cannot save an Item Price for inactive Item '{0}'.").format(self.item),
				frappe.ValidationError,
			)
		if needs_active_price_list and not cint(pl_active):
			frappe.throw(
				_("Cannot save an Item Price for inactive Price List '{0}'.").format(self.price_list),
				frappe.ValidationError,
			)

		if not self.currency:
			self.currency = pl_currency
		else:
			try:
				self.currency = validate_currency_code(self.currency)
			except ValueError as exc:
				frappe.throw(_(str(exc)), frappe.ValidationError)
		if self.currency != pl_currency:
			frappe.throw(
				_("Item Price currency '{0}' must match Price List '{1}' currency '{2}'.").format(
					self.currency,
					pl_name,
					pl_currency,
				),
				frappe.ValidationError,
			)

		try:
			price_dec = parse_finite_non_negative_decimal(
				self.price,
				label="Price",
				max_decimals=MAX_PRICE_DECIMALS,
			)
			start_date, end_date = validate_date_range(
				self.valid_from,
				self.valid_to,
				start_label="Valid From",
				end_label="Valid To",
			)
		except ValueError as exc:
			frappe.throw(_(str(exc)), frappe.ValidationError)

		self.price = float(price_dec)
		self.valid_from = start_date
		self.valid_to = end_date

		if self.is_active:
			self._assert_no_overlap(start_date, end_date)

	def _assert_no_overlap(self, start_date: str | None, end_date: str | None) -> None:
		db = getattr(frappe, "db", None)
		if db and callable(getattr(db, "sql", None)):
			rows = db.sql(
				"SELECT name, valid_from, valid_to FROM `tabNetryx Item Price` "
				"WHERE item=%s AND price_list=%s AND is_active=1 "
				"ORDER BY name FOR UPDATE",
				(self.item, self.price_list),
			)
			siblings = [
				{"name": row[0], "valid_from": row[1], "valid_to": row[2]}
				for row in rows
			]
		else:
			siblings = frappe.get_all(
				"Netryx Item Price",
				filters={
					"item": self.item,
					"price_list": self.price_list,
					"is_active": 1,
				},
				fields=["name", "valid_from", "valid_to"],
			)
		for row in siblings:
			if self.name and row.get("name") == self.name:
				continue
			other_start = parse_iso_date(row.get("valid_from"), label="Valid From")
			other_end = parse_iso_date(row.get("valid_to"), label="Valid To")
			if date_ranges_overlap(start_date, end_date, other_start, other_end):
				frappe.throw(
					_(
						"Overlapping active Item Price exists for Item '{0}' in Price List '{1}' ({2})."
					).format(self.item, self.price_list, row.get("name")),
					frappe.ValidationError,
				)
