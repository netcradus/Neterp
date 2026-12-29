"""Unit tests for Phase 4B Master Data API (pricing.py) and shared validators."""

import datetime as dt
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx.master_data.validators import (
	date_ranges_overlap,
	get_currency_precision,
	is_tax_rule_effective,
	parse_finite_non_negative_decimal,
	parse_iso_date,
	validate_currency_code,
	validate_date_range,
)
from netryx.tenant_api import pricing


def _throw(msg, exc_type=frappe.ValidationError, **_kwargs):
	raise exc_type(msg)


class _FakeDoc(dict):
	def __init__(self, doctype, **kwargs):
		super().__init__(kwargs)
		self.doctype = doctype
		self.name = kwargs.get("name", f"{doctype}-1")

	def get(self, key, default=None):
		return super().get(key, default)

	def set(self, key, value):
		self[key] = value
		setattr(self, key, value)

	def insert(self, ignore_permissions=False):
		self._inserted = True

	def save(self, ignore_permissions=False):
		self._saved = True


class TestMasterDataValidators(unittest.TestCase):
	def test_parse_finite_non_negative_decimal_rejects_bad_values(self):
		self.assertEqual(parse_finite_non_negative_decimal("12.34", label="Price", max_decimals=4), Decimal("12.34"))
		self.assertEqual(parse_finite_non_negative_decimal(0, label="Tax rate", max_value=Decimal("100")), Decimal("0"))
		for bad in (True, False, None, "", "   ", -0.01, "-5", "NaN", "Infinity", float("nan"), float("inf"), float("-inf"), "abc"):
			with self.subTest(bad=bad):
				with self.assertRaises(ValueError):
					parse_finite_non_negative_decimal(bad, label="Value")
		with self.assertRaises(ValueError):
			parse_finite_non_negative_decimal("100.01", label="Tax rate", max_value=Decimal("100"))
		with self.assertRaises(ValueError):
			parse_finite_non_negative_decimal("1.23456", label="Price", max_decimals=4)

	def test_date_range_overlap_and_effective_tax_rule(self):
		self.assertEqual(validate_date_range("2026-01-01", "2026-12-31"), ("2026-01-01", "2026-12-31"))
		self.assertEqual(validate_date_range("", None), (None, None))
		with self.assertRaises(ValueError):
			validate_date_range("2026-12-31", "2026-01-01")
		with self.assertRaises(ValueError):
			parse_iso_date("2026-02-30", label="Date")
		with self.assertRaises(ValueError):
			parse_iso_date("01-01-2026", label="Date")

		self.assertTrue(date_ranges_overlap(None, None, "2026-01-01", "2026-01-02"))
		self.assertTrue(date_ranges_overlap("2026-01-01", "2026-06-30", "2026-06-30", "2026-12-31"))
		self.assertFalse(date_ranges_overlap("2026-01-01", "2026-06-30", "2026-07-01", "2026-12-31"))

		self.assertTrue(is_tax_rule_effective(1, "2026-01-01", "2026-12-31", on_date="2026-06-15"))
		self.assertFalse(is_tax_rule_effective(0, "2026-01-01", "2026-12-31", on_date="2026-06-15"))
		self.assertFalse(is_tax_rule_effective(1, "2026-07-01", "2026-12-31", on_date="2026-06-15"))
		self.assertFalse(is_tax_rule_effective(1, "2026-01-01", "2026-05-31", on_date="2026-06-15"))
		self.assertTrue(is_tax_rule_effective(1, None, None, on_date="2026-06-15"))

	def test_currency_validation_and_precision(self):
		with patch.object(frappe, "local", SimpleNamespace(db=None)):
			self.assertEqual(validate_currency_code(" usd "), "USD")
			self.assertEqual(validate_currency_code("jpy"), "JPY")
			for bad in ("", "US", "USDD", "123", "ZZZ"):
				with self.subTest(bad=bad), self.assertRaises(ValueError):
					validate_currency_code(bad)
		self.assertEqual(get_currency_precision("JPY"), 0)
		self.assertEqual(get_currency_precision("USD"), 2)
		self.assertEqual(get_currency_precision("INR"), 2)


class TestPricingMasterAPI(unittest.TestCase):
	def setUp(self):
		self.throw_patch = patch.object(frappe, "throw", side_effect=_throw)
		self.throw_patch.start()
		self.addCleanup(self.throw_patch.stop)
		self.tr_patch = patch("netryx.tenant_api.pricing._", side_effect=lambda m, *_a, **_k: m)
		self.tr_patch.start()
		self.addCleanup(self.tr_patch.stop)
		self.ent_patch = patch.object(pricing, "require_active_entitlement", side_effect=lambda ctx=None, **_k: ctx)
		self.ent_patch.start()
		self.addCleanup(self.ent_patch.stop)

	def test_staff_read_only_and_write_denied(self):
		fake_db = SimpleNamespace(table_exists=lambda _dt: False)
		with (
			patch.object(pricing, "require_tenant_member", return_value={"role_mode": "staff"}),
			patch.object(frappe, "db", fake_db),
		):
			res = pricing.list_pricing_masters("uom")
			self.assertFalse(res["can_edit"])
			self.assertFalse(res["available"])

		with patch.object(pricing, "require_tenant_admin", side_effect=frappe.PermissionError("Denied")):
			with self.assertRaises(frappe.PermissionError):
				pricing.save_pricing_master("uom", {"uom_name": "Crate", "abbreviation": "CRT", "quantity_precision": 0})
			with self.assertRaises(frappe.PermissionError):
				pricing.set_pricing_master_status("tax_rule", "TAX-00001", 0)
			with self.assertRaises(frappe.PermissionError):
				pricing.delete_pricing_master("price_list", "PL-00001")

	def test_invalid_master_type_and_payload_rejected(self):
		with patch.object(pricing, "require_tenant_admin", return_value={"role_mode": "admin"}):
			with self.assertRaises(frappe.ValidationError):
				pricing.save_pricing_master("unknown_master", {})
			with self.assertRaises(frappe.ValidationError):
				pricing.save_pricing_master("uom", "not-json")
			with self.assertRaises(frappe.ValidationError):
				pricing.save_pricing_master("uom", "[]")
		with patch.object(pricing, "require_tenant_member", return_value={"role_mode": "admin"}):
			with self.assertRaises(frappe.ValidationError):
				pricing.list_pricing_masters("uom", limit="abc")

	def test_save_uom_enforces_strict_integer_precision(self):
		created = []
		fake_db = SimpleNamespace(exists=lambda _dt, _n: False, commit=lambda: None, table_exists=lambda _dt: True)
		def new_doc(dt_name):
			d = _FakeDoc(dt_name)
			created.append(d)
			return d

		with (
			patch.object(pricing, "require_tenant_admin", return_value={"role_mode": "admin"}),
			patch.object(pricing, "record_admin_audit"),
			patch.object(frappe, "db", fake_db),
			patch.object(frappe, "new_doc", side_effect=new_doc),
		):
			for bad in (1.5, 2.0, True, False, -1, 7, "2", "", None):
				with self.subTest(bad_precision=bad), self.assertRaises(frappe.ValidationError):
					pricing.save_pricing_master(
						"uom",
						{"uom_name": "Litre", "abbreviation": "LTR", "must_be_whole_number": 0, "quantity_precision": bad},
					)
			res = pricing.save_pricing_master(
				"uom",
				{"uom_name": "Drum", "abbreviation": "DRM", "must_be_whole_number": 1, "quantity_precision": 3},
			)
			self.assertEqual(res["must_be_whole_number"], 1)
			self.assertEqual(res["quantity_precision"], 0)

	def test_save_tax_rule_and_item_price_numeric_and_date_validation(self):
		fake_db = SimpleNamespace(exists=lambda _dt, _n: False, commit=lambda: None, table_exists=lambda _dt: True)
		with (
			patch.object(pricing, "require_tenant_admin", return_value={"role_mode": "admin"}),
			patch.object(pricing, "record_admin_audit"),
			patch.object(frappe, "db", fake_db),
			patch.object(frappe, "new_doc", side_effect=lambda dt_name: _FakeDoc(dt_name)),
		):
			for bad_rate in (-1, 101, "NaN", "Infinity", float("nan"), True):
				with self.subTest(bad_rate=bad_rate), self.assertRaises(frappe.ValidationError):
					pricing.save_pricing_master(
						"tax_rule",
						{"tax_name": "VAT", "tax_code": "VAT1", "tax_rate": bad_rate},
					)
			for bad_price in (-0.01, "NaN", "Infinity", "1.23456", False):
				with self.subTest(bad_price=bad_price), self.assertRaises(frappe.ValidationError):
					pricing.save_pricing_master(
						"item_price",
						{"item": "ITEM-1", "price_list": "PL-1", "price": bad_price},
					)
			with self.assertRaises(frappe.ValidationError):
				pricing.save_pricing_master(
					"tax_rule",
					{"tax_name": "VAT", "tax_code": "VAT1", "tax_rate": 10, "effective_from": "not-a-date"},
				)

	def test_resolve_active_tax_rules_excludes_inactive_expired_and_future(self):
		rows = [
			{"name": "TAX-1", "tax_name": "DE VAT 19%", "tax_code": "DE19", "tax_type": "VAT", "tax_rate": 19, "jurisdiction": "Germany", "effective_from": "2026-01-01", "effective_to": "2026-12-31", "is_active": 1},
			{"name": "TAX-2", "tax_name": "Expired", "tax_code": "EXP", "tax_type": "VAT", "tax_rate": 5, "jurisdiction": "UK", "effective_from": "2020-01-01", "effective_to": "2025-12-31", "is_active": 1},
			{"name": "TAX-3", "tax_name": "Future", "tax_code": "FUT", "tax_type": "VAT", "tax_rate": 10, "jurisdiction": "UAE", "effective_from": "2027-01-01", "effective_to": None, "is_active": 1},
		]
		fake_db = SimpleNamespace(table_exists=lambda _dt: True)
		with (
			patch.object(pricing, "require_tenant_member", return_value={"role_mode": "staff"}),
			patch.object(frappe, "db", fake_db),
			patch.object(frappe, "get_all", return_value=rows),
		):
			res = pricing.resolve_active_tax_rules(on_date="2026-06-15")
		self.assertEqual([r["tax_code"] for r in res["rows"]], ["DE19"])
		self.assertTrue(res["rows"][0]["is_effective"])

		with (
			patch.object(pricing, "require_tenant_member", return_value={"role_mode": "staff"}),
			patch.object(frappe, "db", fake_db),
		):
			with self.assertRaises(frappe.ValidationError):
				pricing.resolve_active_tax_rules(on_date="bad-date")

	def test_delete_pricing_master_and_status_update_audit(self):
		doc = _FakeDoc("Netryx Tax Rule", name="TAX-1", tax_code="DE19", tax_name="DE VAT", is_active=1)
		fake_db = SimpleNamespace(exists=lambda _dt, name: name == "TAX-1", commit=MagicMock())
		with (
			patch.object(pricing, "require_tenant_admin", return_value={"role_mode": "admin"}),
			patch.object(pricing, "record_admin_audit") as audit,
			patch.object(frappe, "db", fake_db),
			patch.object(frappe, "get_doc", return_value=doc),
			patch.object(frappe, "delete_doc") as delete_doc,
		):
			st = pricing.set_pricing_master_status("tax_rule", "TAX-1", False)
			self.assertEqual(st, {"name": "TAX-1", "is_active": 0})
			dl = pricing.delete_pricing_master("tax_rule", "TAX-1")
			self.assertEqual(dl, {"deleted": True, "name": "TAX-1"})
			delete_doc.assert_called_once_with("Netryx Tax Rule", "TAX-1", ignore_permissions=True)
			self.assertEqual(audit.call_count, 2)
			self.assertEqual(fake_db.commit.call_count, 2)

		with (
			patch.object(pricing, "require_tenant_admin", return_value={"role_mode": "admin"}),
			patch.object(frappe, "db", fake_db),
		):
			with self.assertRaises(frappe.DoesNotExistError):
				pricing.delete_pricing_master("tax_rule", "TAX-MISSING")

	def test_get_pricing_master_options_returns_active_metadata(self):
		fake_db = SimpleNamespace(table_exists=lambda _dt: True)
		with (
			patch.object(pricing, "require_tenant_member", return_value={"role_mode": "staff"}),
			patch.object(frappe, "db", fake_db),
			patch.object(frappe, "get_all", return_value=[]),
			patch.object(pricing, "get_available_currencies", return_value=["USD", "EUR", "INR"]),
		):
			opts = pricing.get_pricing_master_options()
		self.assertEqual(opts["currencies"], ["USD", "EUR", "INR"])
		self.assertIn("VAT", opts["tax_types"])
		self.assertEqual(opts["classifications"], ["Selling", "Buying"])


if __name__ == "__main__":
	unittest.main()
