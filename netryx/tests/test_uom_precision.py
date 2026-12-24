"""Unit tests for configurable UOM-based Inventory quantity precision."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import frappe

from netryx.inventory import stock_ledger
from netryx.inventory.uom_precision import (
	coerce_quantity_value,
	format_quantity,
	get_uom_rule,
	normalize_uom_overrides,
	validate_quantity_for_uom,
)
from netryx.netryx.doctype.netryx_stock_adjustment.netryx_stock_adjustment import NetryxStockAdjustment
from netryx.netryx.doctype.netryx_stock_transfer.netryx_stock_transfer import NetryxStockTransfer
from netryx.tenant_api import inventory as inv_api
from netryx.tenant_api import reports


def _throw(msg, exc_type=frappe.ValidationError):
	raise exc_type(msg)


def _fake_flt(val, precision=None):
	num = float(val or 0)
	return round(num, precision) if precision is not None else num


class _AttrDict(dict):
	def __getattr__(self, key):
		return self.get(key)


class TestUomPrecisionPolicy(unittest.TestCase):
	def test_whole_number_uoms_accept_integers_and_reject_fractions(self):
		for uom in ("Nos", "Pcs", "Pieces", "Box", "Set", "  pcs  ", "BOX"):
			with self.subTest(uom=uom):
				rule = get_uom_rule(uom, settings={})
				self.assertTrue(rule["must_be_whole_number"])
				self.assertEqual(rule["precision"], 0)
				val = validate_quantity_for_uom(10, uom, settings={})
				self.assertEqual(val, 10)
				self.assertIsInstance(val, int)
				self.assertEqual(validate_quantity_for_uom("10.00", uom, settings={}), 10)
				for bad in (10.5, "10.01", 0.5, 10.0001):
					with self.assertRaises(ValueError):
						validate_quantity_for_uom(bad, uom, settings={})

	def test_fractional_uoms_and_custom_uom_defaults(self):
		for uom in ("KG", "Litre", "Metre", "ml", "CustomUnit"):
			with self.subTest(uom=uom):
				rule = get_uom_rule(uom, settings={})
				self.assertFalse(rule["must_be_whole_number"])
				self.assertEqual(rule["precision"], 3)
				self.assertEqual(validate_quantity_for_uom(10.5, uom, settings={}), 10.5)
				self.assertEqual(validate_quantity_for_uom(2.375, uom, settings={}), 2.375)
				whole = validate_quantity_for_uom("10.000", uom, settings={})
				self.assertEqual(whole, 10)
				self.assertIsInstance(whole, int)
				with self.assertRaises(ValueError):
					validate_quantity_for_uom(1.2345, uom, settings={})

	def test_configurable_uom_overrides(self):
		overrides = normalize_uom_overrides(
			{
				"KG": {"must_be_whole_number": False, "precision": 4},
				"Drum": {"must_be_whole_number": True, "precision": 2},
			}
		)
		self.assertEqual(validate_quantity_for_uom(1.2345, "kg", settings=overrides), 1.2345)
		self.assertEqual(get_uom_rule("Drum", settings=overrides)["must_be_whole_number"], True)
		self.assertEqual(get_uom_rule("Drum", settings=overrides)["precision"], 0)
		with self.assertRaises(ValueError):
			validate_quantity_for_uom(1.5, "Drum", settings=overrides)
		with self.assertRaises(ValueError):
			normalize_uom_overrides({"KG": {"must_be_whole_number": False, "precision": 7}})
		with self.assertRaises(ValueError):
			normalize_uom_overrides({"KG": {"must_be_whole_number": False, "precision": True}})
		with self.assertRaises(ValueError):
			normalize_uom_overrides({"": {"must_be_whole_number": True}})

	def test_precision_values_are_strict_and_normalized_uom_duplicates_are_rejected(self):
		for invalid in (1.5, 2.0, float("inf"), float("-inf"), float("nan"), "Infinity", "NaN", "2.0"):
			with self.subTest(precision=invalid), self.assertRaises(ValueError):
				normalize_uom_overrides({"KG": {"must_be_whole_number": False, "precision": invalid}})
		self.assertEqual(
			normalize_uom_overrides({"KG": {"must_be_whole_number": False, "precision": 2}})["kg"]["precision"],
			2,
		)
		with self.assertRaisesRegex(ValueError, "Duplicate UOM"):
			normalize_uom_overrides(
				{
					" KG ": {"must_be_whole_number": False, "precision": 2},
					"kg": {"must_be_whole_number": False, "precision": 3},
				}
			)

	def test_get_uom_rule_ignores_malformed_settings_safely(self):
		bad_settings = {
			"KG": {"must_be_whole_number": False, "precision": float("nan")},
			"Nos": "invalid rule",
		}
		self.assertEqual(get_uom_rule("KG", settings=bad_settings)["precision"], 3)
		self.assertFalse(get_uom_rule("KG", settings=bad_settings)["must_be_whole_number"])
		self.assertEqual(get_uom_rule("Nos", settings=bad_settings)["precision"], 0)
		self.assertTrue(get_uom_rule("Nos", settings=bad_settings)["must_be_whole_number"])
		self.assertEqual(get_uom_rule("KG", settings=["malformed"])["precision"], 3)

	def test_formatting_never_silently_rounds_legacy_values(self):
		self.assertEqual(format_quantity(10.0), "10")
		self.assertEqual(format_quantity("10.000000"), "10")
		self.assertEqual(format_quantity(10.5), "10.5")
		self.assertEqual(format_quantity("12.3400"), "12.34")
		self.assertEqual(format_quantity(-2.0), "-2")
		self.assertEqual(format_quantity(0.0), "0")
		self.assertEqual(format_quantity("0.000001"), "0.000001")
		self.assertIsInstance(coerce_quantity_value(10.0), int)
		self.assertEqual(coerce_quantity_value(10.0), 10)
		# Legacy fractional value preserved intact
		self.assertEqual(coerce_quantity_value(10.5), 10.5)
		self.assertIsInstance(coerce_quantity_value(10.5), float)

	def test_inventory_api_parse_items_and_settings_auth(self):
		item_uoms = {"ITEM-NOS": "Nos", "ITEM-KG": "KG"}
		fake_db = SimpleNamespace(
			exists=lambda dt, name: dt == "Netryx Item" and name in item_uoms,
			get_value=lambda _dt, name, _field: item_uoms.get(name),
		)
		with (
			patch.dict(frappe.__dict__, {"db": fake_db, "throw": _throw}),
			patch.multiple(inv_api, _=lambda m: m, flt=_fake_flt, load_uom_precision_overrides=lambda: {}),
		):
			cleaned = inv_api._parse_items(
				[
					{"item": "ITEM-NOS", "qty": "10.00", "valuation_rate": 50},
					{"item": "ITEM-KG", "qty": "2.5", "valuation_rate": 100},
				]
			)
			self.assertEqual(cleaned[0]["qty"], 10)
			self.assertIsInstance(cleaned[0]["qty"], int)
			self.assertEqual(cleaned[1]["qty"], 2.5)

			with self.assertRaises(frappe.ValidationError):
				inv_api._parse_items([{"item": "ITEM-NOS", "qty": "10.5"}])

		with patch.object(inv_api, "require_tenant_admin", side_effect=frappe.PermissionError("Denied")):
			with self.assertRaises(frappe.PermissionError):
				inv_api.save_uom_precision_settings({"KG": {"must_be_whole_number": False, "precision": 2}})

	def test_adjustment_and_transfer_controllers_enforce_uom_precision(self):
		item_rows = {
			"ITEM-NOS": _AttrDict(status="Active", is_stock_item=1, standard_buy_rate=10, uom="Nos", item_code="LAP", item_name="Laptop"),
			"ITEM-KG": _AttrDict(status="Active", is_stock_item=1, standard_buy_rate=20, uom="KG", item_code="SUG", item_name="Sugar"),
		}
		fake_db = SimpleNamespace(
			get_value=lambda dt, name, _fields=None, as_dict=False: "Active" if dt == "Netryx Warehouse" else item_rows.get(name),
		)

		def run_adj(item, qty):
			doc = NetryxStockAdjustment.__new__(NetryxStockAdjustment)
			doc.posting_date = "2026-12-23"
			doc.warehouse = "WH-1"
			doc.direction = "Increase"
			doc.reason = "Test"
			doc.docstatus = 0
			doc.items = [SimpleNamespace(item=item, qty=qty, valuation_rate=0)]
			doc.validate()
			return doc

		def run_tr(item, qty):
			doc = NetryxStockTransfer.__new__(NetryxStockTransfer)
			doc.posting_date = "2026-12-23"
			doc.from_warehouse = "WH-1"
			doc.to_warehouse = "WH-2"
			doc.docstatus = 0
			doc.items = [SimpleNamespace(item=item, qty=qty, valuation_rate=0)]
			doc.validate()
			return doc

		with (
			patch.dict(frappe.__dict__, {"db": fake_db, "throw": _throw}),
			patch("netryx.netryx.doctype.netryx_stock_adjustment.netryx_stock_adjustment.flt", _fake_flt),
			patch("netryx.netryx.doctype.netryx_stock_adjustment.netryx_stock_adjustment._", lambda m: m),
			patch("netryx.netryx.doctype.netryx_stock_adjustment.netryx_stock_adjustment.load_uom_precision_overrides", lambda: {}),
			patch("netryx.netryx.doctype.netryx_stock_transfer.netryx_stock_transfer.flt", _fake_flt),
			patch("netryx.netryx.doctype.netryx_stock_transfer.netryx_stock_transfer._", lambda m: m),
			patch("netryx.netryx.doctype.netryx_stock_transfer.netryx_stock_transfer.load_uom_precision_overrides", lambda: {}),
		):
			self.assertEqual(run_adj("ITEM-NOS", 10).total_qty, 10)
			self.assertIsInstance(run_adj("ITEM-NOS", 10).total_qty, int)
			self.assertEqual(run_adj("ITEM-KG", 2.5).total_qty, 2.5)
			with self.assertRaises(frappe.ValidationError):
				run_adj("ITEM-NOS", 10.5)
			with self.assertRaises(frappe.ValidationError):
				run_tr("ITEM-NOS", 1.25)
			self.assertEqual(run_tr("ITEM-KG", 3.5).total_qty, 3.5)

	def test_stock_ledger_blocks_fractional_whole_uom_but_allows_legacy_reversal(self):
		fake_db = SimpleNamespace(
			exists=lambda dt, _val: dt in ("Netryx Item", "Netryx Warehouse"),
			get_value=lambda dt, _name, fields=None, as_dict=False: (
				_AttrDict(is_stock_item=1, uom="Nos", status="Active") if dt == "Netryx Item" else "Active"
			),
		)
		with (
			patch.dict(frappe.__dict__, {"db": fake_db, "throw": _throw}),
			patch.multiple(
				stock_ledger,
				_lock_masters=lambda _e: None,
				load_uom_precision_overrides=lambda: {},
				flt=_fake_flt,
				_=lambda m: m,
			),
		):
			with self.assertRaises(frappe.ValidationError):
				stock_ledger.post_stock_entries(
					[{
						"item": "ITEM-NOS",
						"warehouse": "WH-1",
						"voucher_doctype": "Netryx Stock Adjustment",
						"voucher_name": "SAD-1",
						"qty_delta": 10.5,
					}],
					is_reversal=False,
				)

			# Reversal skips UOM precision check so legacy fractional entries stay reversible.
			with (
				patch.object(stock_ledger, "get_stock_balance", return_value=10.5),
				patch.object(stock_ledger, "now_datetime", return_value="2026-12-23 10:00:00"),
				patch.dict(frappe.__dict__, {"session": SimpleNamespace(user="Administrator"), "flags": SimpleNamespace(get=lambda *_: None), "get_doc": lambda d: SimpleNamespace(name="SLE-REV", insert=lambda **_: None)}),
			):
				posted = stock_ledger.post_stock_entries(
					[{
						"item": "ITEM-NOS",
						"warehouse": "WH-1",
						"voucher_doctype": "Netryx Stock Adjustment",
						"voucher_name": "SAD-1",
						"qty_delta": -10.5,
						"reversal_of": "SLE-OLD",
					}],
					is_reversal=True,
				)
				self.assertEqual(posted, ["SLE-REV"])

	def test_reports_csv_outputs_whole_integers_and_preserves_fractions(self):
		def fake_sql(query, _params=(), as_dict=False):
			if "COUNT(*) AS total_rows" in query:
				return [{"total_rows": 2, "total_skus": 2, "total_value": 250.0, "low_stock_count": 0}]
			return [
				{
					"item": "ITEM-1", "item_code": "LAP-1", "item_name": "Laptop",
					"warehouse": "WH-1", "warehouse_code": "MAIN", "warehouse_name": "Main",
					"uom": "Nos", "qty_on_hand": 10.0, "reorder_level": 5.0,
					"stock_value": 200.0, "last_movement": "2026-12-23 10:00:00",
				},
				{
					"item": "ITEM-2", "item_code": "SUG-1", "item_name": "Sugar",
					"warehouse": "WH-1", "warehouse_code": "MAIN", "warehouse_name": "Main",
					"uom": "KG", "qty_on_hand": 10.5, "reorder_level": 2.0,
					"stock_value": 50.0, "last_movement": "2026-12-23 10:00:00",
				},
			]

		fake_db = SimpleNamespace(table_exists=lambda _dt: True, sql=fake_sql)
		with (
			patch.object(reports, "require_tenant_admin", return_value={"user": "ta@test.local"}),
			patch.multiple(reports, flt=_fake_flt, _=lambda m: m),
			patch.dict(frappe.__dict__, {"db": fake_db, "throw": _throw}),
		):
			rep = reports.run_report("stock_balances", limit=50, offset=0)

		self.assertIsInstance(rep["rows"][0]["qty_on_hand"], int)
		self.assertEqual(rep["rows"][0]["qty_on_hand"], 10)
		self.assertEqual(rep["rows"][1]["qty_on_hand"], 10.5)
		self.assertIn(",Nos,10,5,", rep["csv"])
		self.assertIn(",KG,10.5,2,", rep["csv"])
		self.assertNotIn(",10.0,", rep["csv"])


if __name__ == "__main__":
	unittest.main()
