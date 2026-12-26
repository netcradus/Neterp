"""Comprehensive unit tests for M2.2.6 International Custom Field Validation Engine."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx.customization import api, validator
from netryx.customization.field_validation import (
	COUNTRY_TAX_ID_REGISTRY,
	VERIFICATION_NOTICE,
	build_validation_descriptor,
	get_country_tax_id_rule,
	get_validation_registry_metadata,
	validate_and_normalize_value,
	validate_field_validation_config,
)
from netryx.tenant_api import masters


class _FakeDoc:
	def __init__(self, initial=None):
		self.name = (initial or {}).get("name", "CUST-00099")
		self._data = dict(initial or {})
		self.inserted = False
		self.saved = False

	def get(self, key, default=None):
		return self._data.get(key, default)

	def set(self, key, value):
		self._data[key] = value

	def insert(self, ignore_permissions=False):
		self.inserted = True
		return self

	def save(self, ignore_permissions=False):
		self.saved = True
		return self


class TestInternationalFieldValidation(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if getattr(frappe, "cache", None) is None:
			def throw(message, exception=frappe.ValidationError, **_kwargs):
				raise exception(message)

			cls.tr_fv = patch("netryx.customization.field_validation._", side_effect=lambda m, *a, **k: m)
			cls.tr_val = patch("netryx.customization.validator._", side_effect=lambda m, *a, **k: m)
			cls.tr_m = patch("netryx.tenant_api.masters._", side_effect=lambda m, *a, **k: m)
			cls.tr_api = patch("netryx.customization.api._", side_effect=lambda m, *a, **k: m)
			cls.throw_patch = patch("frappe.throw", side_effect=throw)
			for p in (cls.tr_fv, cls.tr_val, cls.tr_m, cls.tr_api, cls.throw_patch):
				p.start()
				cls.addClassCleanup(p.stop)

	# --- Registry scope & India/GSTIN exclusion ------------------------------

	def test_registry_covers_exact_9_international_countries_and_excludes_india(self):
		expected = {"US", "GB", "DE", "FR", "AU", "CA", "AE", "SA", "SG"}
		self.assertEqual(set(COUNTRY_TAX_ID_REGISTRY.keys()), expected)
		self.assertNotIn("IN", COUNTRY_TAX_ID_REGISTRY)
		self.assertIsNone(get_country_tax_id_rule("IN", "gstin"))
		self.assertIsNone(get_country_tax_id_rule("IN"))

		meta = get_validation_registry_metadata()
		codes = {c["code"] for c in meta["countries"]}
		self.assertEqual(codes, expected)
		self.assertEqual(meta["verification_scope"], "format_only")
		self.assertEqual(meta["verification_notice"], VERIFICATION_NOTICE)

	def test_label_gst_number_never_triggers_indian_gst_validation(self):
		# Without explicit country/ID rule, a field named "GST Number" stays validation_type="none".
		desc = build_validation_descriptor({"field_key": "cf_new_field_1", "label": "GST Number"})
		self.assertEqual(desc["validation_type"], "none")
		self.assertEqual(
			validate_and_normalize_value("ANY-FREEFORM-123", desc, field_label="GST Number", required=False),
			"ANY-FREEFORM-123",
		)

	# --- Generic validation types --------------------------------------------

	def test_generic_validation_types_valid_invalid_and_boundaries(self):
		# Email (normalizes lowercase by default)
		self.assertEqual(
			validate_and_normalize_value("  User@Example.COM ", {"validation_type": "email"}, field_label="Email"),
			"user@example.com",
		)
		self.assertEqual(
			validate_and_normalize_value("User@Example.COM", {"validation_type": "email", "validation_normalize": False}, field_label="Email"),
			"User@Example.COM",
		)
		with self.assertRaises(frappe.ValidationError):
			validate_and_normalize_value("not-an-email", {"validation_type": "email"}, field_label="Email")

		# Phone
		self.assertEqual(
			validate_and_normalize_value("+44 20 7946 0958", {"validation_type": "phone"}, field_label="Phone"),
			"+44 20 7946 0958",
		)
		for bad_phone in ("12345", "+1-234-567-8901-234567", "abc-def-ghij"):
			with self.subTest(phone=bad_phone), self.assertRaises(frappe.ValidationError):
				validate_and_normalize_value(bad_phone, {"validation_type": "phone"}, field_label="Phone")

		# URL (http/https only)
		self.assertEqual(
			validate_and_normalize_value("https://example.com/path?x=1", {"validation_type": "url"}, field_label="URL"),
			"https://example.com/path?x=1",
		)
		for bad_url in ("ftp://example.com", "javascript:alert(1)", "example.com"):
			with self.subTest(url=bad_url), self.assertRaises(frappe.ValidationError):
				validate_and_normalize_value(bad_url, {"validation_type": "url"}, field_label="URL")

		# Numeric / Integer / Decimal
		self.assertEqual(validate_and_normalize_value("42", {"validation_type": "integer"}, field_label="Qty"), "42")
		with self.assertRaises(frappe.ValidationError):
			validate_and_normalize_value("42.5", {"validation_type": "integer"}, field_label="Qty")
		self.assertEqual(validate_and_normalize_value("-12.75", {"validation_type": "decimal"}, field_label="Rate"), "-12.75")
		self.assertEqual(validate_and_normalize_value("100", {"validation_type": "numeric"}, field_label="Val"), "100")
		with self.assertRaises(frappe.ValidationError):
			validate_and_normalize_value("12e3", {"validation_type": "decimal"}, field_label="Rate")

		# Date (real calendar date)
		self.assertEqual(validate_and_normalize_value("2026-12-22", {"validation_type": "date"}, field_label="Date"), "2026-12-22")
		for bad_date in ("2026-02-30", "22-12-2026", "2026/12/22"):
			with self.subTest(date=bad_date), self.assertRaises(frappe.ValidationError):
				validate_and_normalize_value(bad_date, {"validation_type": "date"}, field_label="Date")

		# Alphanumeric
		self.assertEqual(validate_and_normalize_value("ABC123", {"validation_type": "alphanumeric"}, field_label="Code"), "ABC123")
		with self.assertRaises(frappe.ValidationError):
			validate_and_normalize_value("ABC-123", {"validation_type": "alphanumeric"}, field_label="Code")

		# Boundary length (> 200 chars rejected)
		with self.assertRaises(frappe.ValidationError):
			validate_and_normalize_value("A" * 201, {"validation_type": "alphanumeric"}, field_label="Code")

	# --- Optional vs Required semantics --------------------------------------

	def test_optional_empty_allowed_and_required_empty_rejected(self):
		rule = {"validation_type": "tax_id", "validation_country": "US", "validation_id_type": "ein"}
		self.assertEqual(validate_and_normalize_value("", rule, field_label="US EIN", required=False), "")
		self.assertEqual(validate_and_normalize_value("   ", rule, field_label="US EIN", required=False), "")
		self.assertEqual(validate_and_normalize_value(None, rule, field_label="US EIN", required=False), "")
		with self.assertRaises(frappe.ValidationError):
			validate_and_normalize_value("", rule, field_label="US EIN", required=True)
		with self.assertRaises(frappe.ValidationError):
			validate_and_normalize_value("   ", rule, field_label="US EIN", required=True)

	# --- All 9 international tax/business ID rules ---------------------------

	def test_all_9_country_rules_valid_invalid_and_normalization(self):
		cases = [
			# (country, id_type, valid_input, expected_normalized, invalid_inputs)
			("US", "ein", "123456789", "12-3456789", ["00-1234567", "07-1234567", "96-1234567", "12-345678", "AB-1234567"]),
			("GB", "vat", "gb 123 4567 89", "GB123456789", ["GB12345", "GD500", "HA499", "DE123456789"]),
			("GB", "vat", "xi 123456789", "XI123456789", []),
			("GB", "vat", "gb 123 4567 89 001", "GB123456789001", []),
			("GB", "vat", "GD001", "GD001", []),
			("GB", "vat", "HA999", "HA999", []),
			("DE", "vat_id", "de 111 111 125", "DE111111125", ["DE111111126", "DE12345678", "FR111111125"]),
			("FR", "vat", "fr 64 443061841", "FR64443061841", ["FR65443061841", "FRO0443061841", "FR12345"]),
			("FR", "vat", "fr ab 123456789", "FRAB123456789", []),
			("AU", "abn", "51 824 753 556", "51824753556", ["51824753557", "5182475355", "AB824753556"]),
			("CA", "gst_hst", "123456789 rt 0001", "123456789RT0001", ["123456789RT0000", "123456789RP0001", "12345678RT0001"]),
			("AE", "trn", "100 1234 5678 9003", "100123456789003", ["10012345678900", "10012345678900A"]),
			("SA", "vat", "3000 0000 0000 003", "300000000000003", ["100000000000003", "300000000000002", "30000000000003"]),
			("SG", "uen", "2023 12345 a", "202312345A", ["R23LL1234A", "2023123A", "189912345A"]),
			("SG", "uen", "53212345a", "53212345A", []),
			("SG", "uen", "t23ll1234a", "T23LL1234A", []),
			("SG", "uen", "s99ss1234a", "S99SS1234A", []),
		]
		for cc, id_type, valid_in, expected, invalids in cases:
			rule = {"validation_type": "tax_id", "validation_country": cc, "validation_id_type": id_type}
			with self.subTest(country=cc, id_type=id_type, valid=valid_in):
				out = validate_and_normalize_value(valid_in, rule, field_label=f"{cc} ID", required=True)
				self.assertEqual(out, expected)
			for bad in invalids:
				with self.subTest(country=cc, id_type=id_type, invalid=bad):
					with self.assertRaises(frappe.ValidationError) as raised:
						validate_and_normalize_value(bad, rule, field_label=f"{cc} ID", required=True)
					self.assertIn(VERIFICATION_NOTICE, str(raised.exception))

	def test_normalization_can_be_disabled(self):
		rule = {
			"validation_type": "tax_id",
			"validation_country": "US",
			"validation_id_type": "ein",
			"validation_normalize": False,
		}
		with self.assertRaises(frappe.ValidationError):
			validate_and_normalize_value("123456789", rule, field_label="US EIN")
		self.assertEqual(validate_and_normalize_value("12-3456789", rule, field_label="US EIN"), "12-3456789")

	# --- Unsupported country fallback ----------------------------------------

	def test_unsupported_country_uses_explicit_fallback_never_other_country_rule(self):
		# Even "IN" is treated as unsupported and never applies Indian GST rules.
		allow_rule = {
			"validation_type": "tax_id",
			"validation_country": "IN",
			"validation_id_type": "gstin",
			"validation_fallback": "allow_any",
		}
		self.assertEqual(
			validate_and_normalize_value("FREEFORM-VALUE-1", allow_rule, field_label="Tax ID"),
			"FREEFORM-VALUE-1",
		)

		alnum_rule = {
			"validation_type": "tax_id",
			"validation_country": "JP",
			"validation_id_type": "corp",
			"validation_fallback": "alphanumeric",
		}
		self.assertEqual(validate_and_normalize_value("JP1234567890", alnum_rule, field_label="Tax ID"), "JP1234567890")
		with self.assertRaises(frappe.ValidationError):
			validate_and_normalize_value("JP-1234", alnum_rule, field_label="Tax ID")

		regex_rule = {
			"validation_type": "tax_id",
			"validation_country": "BR",
			"validation_fallback": "custom_regex",
			"validation_regex": r"\d{14}",
		}
		self.assertEqual(validate_and_normalize_value("12345678901234", regex_rule, field_label="Tax ID"), "12345678901234")
		with self.assertRaises(frappe.ValidationError):
			validate_and_normalize_value("12345", regex_rule, field_label="Tax ID")

	# --- Safe custom regex enforcement ---------------------------------------

	def test_custom_regex_reuses_safe_parser_and_blocks_redos(self):
		for bad_pattern in (r"(a+)+$", r"((a)+)+$", r"(a|a)+$", r"(a)\1", r"(?=a)a"):
			with self.subTest(pattern=bad_pattern), self.assertRaises(frappe.ValidationError):
				validate_field_validation_config(
					{"validation_type": "custom_regex", "validation_regex": bad_pattern},
					"Data",
					field_key="cf_code",
					validate_regex_fn=validator._validate_regex,
				)

		cfg = validate_field_validation_config(
			{"validation_type": "custom_regex", "validation_regex": r"[A-Z]{2}[0-9]{4}"},
			"Data",
			field_key="cf_code",
			validate_regex_fn=validator._validate_regex,
		)
		self.assertEqual(validate_and_normalize_value("AB1234", cfg, field_label="Code"), "AB1234")
		with self.assertRaises(frappe.ValidationError):
			validate_and_normalize_value("ab1234", cfg, field_label="Code")

	def test_validator_rejects_incompatible_fieldtype_and_bad_default(self):
		with self.assertRaises(frappe.ValidationError):
			validate_field_validation_config(
				{"validation_type": "email"},
				"Int",
				field_key="cf_bad",
				validate_regex_fn=validator._validate_regex,
			)
		with self.assertRaises(frappe.ValidationError):
			validator.validate_custom_field_definition(
				"Netryx Customer",
				{
					"field_key": "cf_us_ein",
					"label": "US EIN",
					"fieldtype": "Data",
					"validation_type": "tax_id",
					"validation_country": "US",
					"validation_id_type": "ein",
					"default": "00-1234567",
				},
			)

	# --- Direct backend save_master API bypass prevention --------------------

	def test_save_master_blocks_invalid_tax_id_and_normalizes_valid_before_db_write(self):
		policy = {
			"active": True,
			"overrides": {},
			"custom_fields": [
				{
					"fieldname": "cf_tax_id",
					"label": "Tax ID",
					"fieldtype": "Data",
					"reqd": False,
					"read_only": False,
					"hidden": False,
					"default": "",
					"options": "",
					"select_options": [],
					"help_text": "",
					"validation": build_validation_descriptor(
						{
							"validation_type": "tax_id",
							"validation_country": "AU",
							"validation_id_type": "abn",
							"validation_normalize": True,
						}
					),
				},
			],
		}

		bad_doc = _FakeDoc()
		with (
			patch.object(masters, "require_tenant_admin"),
			patch.object(masters, "require_active_entitlement"),
			patch.object(masters, "_get_active_customization_policy", return_value=policy),
			patch.object(masters.frappe, "new_doc", return_value=bad_doc),
		):
			with self.assertRaises(frappe.ValidationError):
				masters.save_master(
					"customer",
					{"customer_code": "C-BAD", "customer_name": "Bad ABN", "cf_tax_id": "51824753557"},
				)
		self.assertFalse(bad_doc.inserted)

		good_doc = _FakeDoc()
		db_mock = SimpleNamespace(exists=lambda *_a: False, commit=MagicMock())
		with (
			patch.object(masters, "require_tenant_admin"),
			patch.object(masters, "require_active_entitlement"),
			patch.object(masters, "_get_active_customization_policy", return_value=policy),
			patch.object(masters.frappe, "db", db_mock),
			patch.object(masters.frappe, "new_doc", return_value=good_doc),
			patch.object(masters, "record_admin_audit"),
		):
			saved = masters.save_master(
				"customer",
				{"customer_code": "C-OK", "customer_name": "Good ABN", "cf_tax_id": "51 824 753 556"},
			)
		self.assertTrue(good_doc.inserted)
		self.assertEqual(saved["cf_tax_id"], "51824753556")

	def test_save_master_integer_validation_rejects_fractional_string_before_write(self):
		policy = {
			"active": True,
			"overrides": {},
			"custom_fields": [
				{
					"fieldname": "cf_seats",
					"label": "Seats",
					"fieldtype": "Int",
					"reqd": False,
					"read_only": False,
					"hidden": False,
					"default": "",
					"options": "",
					"select_options": [],
					"help_text": "",
					"validation": build_validation_descriptor({"validation_type": "integer"}),
				},
			],
		}
		bad_doc = _FakeDoc()
		with (
			patch.object(masters, "require_tenant_admin"),
			patch.object(masters, "require_active_entitlement"),
			patch.object(masters, "_get_active_customization_policy", return_value=policy),
			patch.object(masters.frappe, "new_doc", return_value=bad_doc),
		):
			with self.assertRaises(frappe.ValidationError):
				masters.save_master("customer", {"customer_code": "C-F", "customer_name": "Frac", "cf_seats": "12.5"})
		self.assertFalse(bad_doc.inserted)

	def test_validation_registry_endpoint_requires_reader_and_is_not_guest(self):
		self.assertIn(api.get_validation_registry, frappe.whitelisted)
		self.assertNotIn(api.get_validation_registry, frappe.guest_methods)
		with (
			patch.object(api, "require_customization_reader", side_effect=frappe.PermissionError("Denied")),
			self.assertRaises(frappe.PermissionError),
		):
			api.get_validation_registry()
