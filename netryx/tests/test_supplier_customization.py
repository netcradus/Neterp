"""Focused unit tests for M2.3 Supplier Customization Integration."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx.customization.field_validation import build_validation_descriptor
from netryx.customization.schema import get_base_field_map, get_form_entry
from netryx.tenant_api import masters


class _FakeSupplierDoc:
	def __init__(self, initial=None):
		self.name = (initial or {}).get("name", "SUP-00001")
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


class TestSupplierCustomization(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if getattr(frappe, "cache", None) is None:
			def throw(message, exception=frappe.ValidationError, **_kwargs):
				raise exception(message)

			cls.tr_fv = patch("netryx.customization.field_validation._", side_effect=lambda m, *a, **k: m)
			cls.tr_m = patch("netryx.tenant_api.masters._", side_effect=lambda m, *a, **k: m)
			cls.throw_patch = patch("frappe.throw", side_effect=throw)
			for p in (cls.tr_fv, cls.tr_m, cls.throw_patch):
				p.start()
				cls.addClassCleanup(p.stop)

	def test_supplier_registry_locks_protected_fields_and_exposes_configurable_fields(self):
		entry = get_form_entry("Netryx Supplier")
		for locked in ("supplier_code", "status", "payment_terms_days"):
			self.assertIn(locked, entry.locked_fields)
			self.assertNotIn(locked, entry.configurable_fields)
		for configurable in ("supplier_name", "email", "phone", "lead_time_days", "tax_id", "address", "notes"):
			self.assertIn(configurable, entry.configurable_fields)

	def test_supplier_policy_returns_inactive_fallback_when_unconfigured_or_disabled(self):
		db_missing = SimpleNamespace(table_exists=lambda _dt: False, exists=lambda *_a: False)
		with patch.object(masters.frappe, "db", db_missing):
			self.assertEqual(
				masters._get_active_customization_policy("Netryx Supplier"),
				{"active": False, "overrides": {}, "custom_fields": []},
			)

		db_present = SimpleNamespace(table_exists=lambda _dt: True, exists=lambda *_a: True)
		disabled_doc = SimpleNamespace(enabled=0, configuration_status="Disabled", field_customizations=[])
		with (
			patch.object(masters.frappe, "db", db_present),
			patch.object(masters.frappe, "get_doc", return_value=disabled_doc),
		):
			self.assertFalse(masters._get_active_customization_policy("Netryx Supplier")["active"])

	def test_supplier_policy_filters_locked_fields_and_loads_live_custom_fields(self):
		cfg_doc = SimpleNamespace(
			enabled=1,
			configuration_status="Active",
			field_customizations=[
				# Valid custom field
				SimpleNamespace(
					fieldname="cf_vendor_tax_id", is_custom_field=1, is_active=1,
					custom_fieldtype="Data", custom_label="Vendor Tax ID",
					mandatory=0, read_only=0, hidden=0, default_value="", select_options="", help_text="Tax registration",
				),
				# Locked field override attempts -> must be ignored
				SimpleNamespace(
					fieldname="supplier_code", is_custom_field=0, is_active=1,
					custom_label="Renamed", mandatory=0, read_only=1, hidden=1, default_value="", select_options="",
				),
				SimpleNamespace(
					fieldname="status", is_custom_field=0, is_active=1,
					custom_label="State", mandatory=0, read_only=1, hidden=1, default_value="", select_options="",
				),
				SimpleNamespace(
					fieldname="payment_terms_days", is_custom_field=0, is_active=1,
					custom_label="Terms", mandatory=0, read_only=1, hidden=1, default_value="", select_options="",
				),
				# Valid configurable base overrides
				SimpleNamespace(
					fieldname="lead_time_days", is_custom_field=0, is_active=1,
					custom_label="Delivery Lead Time", mandatory=0, read_only=0, hidden=0, default_value="7", select_options="",
				),
				SimpleNamespace(
					fieldname="tax_id", is_custom_field=0, is_active=1,
					custom_label="Supplier Tax Ref", mandatory=1, read_only=0, hidden=0, default_value="", select_options="",
				),
			],
		)
		live_cf = SimpleNamespace(
			fieldname="cf_vendor_tax_id", fieldtype="Data", label="Vendor Tax ID",
			options="", default="", reqd=0, read_only=0, hidden=0, description="Tax registration",
		)
		db = SimpleNamespace(table_exists=lambda _dt: True, exists=lambda *_a: True, get_value=lambda *_a, **_kw: None)
		with (
			patch.object(masters.frappe, "db", db),
			patch.object(masters.frappe, "get_doc", return_value=cfg_doc),
			patch.object(masters, "get_form_entry", return_value=get_form_entry("Netryx Supplier")),
			patch.object(masters, "get_base_field_map", return_value=get_base_field_map("Netryx Supplier")),
			patch.object(masters.frappe, "get_all", return_value=[live_cf]),
		):
			policy = masters._get_active_customization_policy("Netryx Supplier")

		self.assertTrue(policy["active"])
		self.assertEqual([cf["fieldname"] for cf in policy["custom_fields"]], ["cf_vendor_tax_id"])
		self.assertNotIn("supplier_code", policy["overrides"])
		self.assertNotIn("status", policy["overrides"])
		self.assertNotIn("payment_terms_days", policy["overrides"])
		self.assertEqual(policy["overrides"]["lead_time_days"]["label"], "Delivery Lead Time")
		self.assertEqual(policy["overrides"]["lead_time_days"]["default"], "7")
		self.assertTrue(policy["overrides"]["tax_id"]["reqd"])

	def test_save_supplier_enforces_international_tax_id_normalization_mandatory_and_readonly(self):
		policy = {
			"active": True,
			"overrides": {
				"notes": {"fieldname": "notes", "label": "Internal Notes", "fieldtype": "Small Text", "reqd": False, "read_only": True, "hidden": False, "default": None, "select_options": []},
				"tax_id": {"fieldname": "tax_id", "label": "Supplier Tax Ref", "fieldtype": "Data", "reqd": True, "read_only": False, "hidden": False, "default": None, "select_options": []},
				"lead_time_days": {"fieldname": "lead_time_days", "label": "Lead Time", "fieldtype": "Int", "reqd": False, "read_only": False, "hidden": False, "default": "14", "select_options": []},
			},
			"custom_fields": [
				{
					"fieldname": "cf_supplier_vat", "label": "UK VAT", "fieldtype": "Data",
					"reqd": False, "read_only": False, "hidden": False, "default": "",
					"options": "", "select_options": [], "help_text": "",
					"validation": build_validation_descriptor({
						"validation_type": "tax_id",
						"validation_country": "GB",
						"validation_id_type": "vat",
						"validation_normalize": True,
					}),
				},
				{
					"fieldname": "cf_vendor_tier", "label": "Tier", "fieldtype": "Data",
					"reqd": False, "read_only": True, "hidden": False, "default": "STANDARD",
					"options": "", "select_options": [], "help_text": "",
				},
			],
		}

		# 1. Invalid UK VAT rejected before DB insert
		bad_doc = _FakeSupplierDoc()
		with (
			patch.object(masters, "require_tenant_admin"),
			patch.object(masters, "require_active_entitlement"),
			patch.object(masters, "_get_active_customization_policy", return_value=policy),
			patch.object(masters.frappe, "new_doc", return_value=bad_doc),
		):
			with self.assertRaises(frappe.ValidationError):
				masters.save_master(
					"supplier",
					{"supplier_code": "SUP-BAD", "supplier_name": "Bad VAT Co", "tax_id": "T-1", "cf_supplier_vat": "DE111111125"},
				)
		self.assertFalse(bad_doc.inserted)

		# 2. Missing overridden mandatory tax_id rejected before DB insert
		missing_doc = _FakeSupplierDoc()
		with (
			patch.object(masters, "require_tenant_admin"),
			patch.object(masters, "require_active_entitlement"),
			patch.object(masters, "_get_active_customization_policy", return_value=policy),
			patch.object(masters.frappe, "new_doc", return_value=missing_doc),
		):
			with self.assertRaises(frappe.ValidationError):
				masters.save_master("supplier", {"supplier_code": "SUP-NO-TAX", "supplier_name": "No Tax Co"})
		self.assertFalse(missing_doc.inserted)

		# 3. Valid create applies defaults, normalizes UK VAT, ignores unknown keys
		good_doc = _FakeSupplierDoc()
		db_create = SimpleNamespace(exists=lambda *_a: False, commit=MagicMock())
		with (
			patch.object(masters, "require_tenant_admin"),
			patch.object(masters, "require_active_entitlement"),
			patch.object(masters, "_get_active_customization_policy", return_value=policy),
			patch.object(masters.frappe, "db", db_create),
			patch.object(masters.frappe, "new_doc", return_value=good_doc),
			patch.object(masters, "record_admin_audit"),
		):
			created = masters.save_master(
				"supplier",
				{
					"supplier_code": "SUP-UK-1",
					"supplier_name": "Brit Supply Ltd",
					"tax_id": "GB-REF",
					"cf_supplier_vat": "gb 123 4567 89",
					"cf_unapproved": "DROP",
				},
			)
		self.assertTrue(good_doc.inserted)
		self.assertEqual(created["cf_supplier_vat"], "GB123456789")
		self.assertEqual(created["cf_vendor_tier"], "STANDARD")
		self.assertEqual(created["lead_time_days"], 14)
		self.assertNotIn("cf_unapproved", good_doc._data)

		# 4. Edit preserves read-only override & read-only custom field while updating VAT
		existing = _FakeSupplierDoc({
			"name": "SUP-00001", "supplier_code": "SUP-UK-1", "supplier_name": "Brit Supply Ltd",
			"status": "Active", "tax_id": "GB-REF", "notes": "Audit note",
			"cf_supplier_vat": "GB123456789", "cf_vendor_tier": "STANDARD",
		})
		db_edit = SimpleNamespace(exists=lambda *_a: True, commit=MagicMock())
		with (
			patch.object(masters, "require_tenant_admin"),
			patch.object(masters, "require_active_entitlement"),
			patch.object(masters, "_get_active_customization_policy", return_value=policy),
			patch.object(masters.frappe, "db", db_edit),
			patch.object(masters.frappe, "get_doc", return_value=existing),
			patch.object(masters, "record_admin_audit"),
		):
			updated = masters.save_master(
				"supplier",
				{
					"notes": "TAMPER",
					"cf_vendor_tier": "TAMPER",
					"cf_supplier_vat": "xi 987 6543 21",
				},
				name="SUP-00001",
			)
		self.assertTrue(existing.saved)
		self.assertEqual(updated["notes"], "Audit note")
		self.assertEqual(updated["cf_vendor_tier"], "STANDARD")
		self.assertEqual(updated["cf_supplier_vat"], "XI987654321")

	def test_supplier_list_and_get_include_active_custom_fields_and_block_staff_write(self):
		policy = {
			"active": True,
			"overrides": {},
			"custom_fields": [{"fieldname": "cf_supplier_vat", "label": "UK VAT", "fieldtype": "Data"}],
		}
		fake_doc = _FakeSupplierDoc({
			"name": "SUP-00001", "supplier_code": "SUP-1", "supplier_name": "Acme Supply",
			"status": "Active", "cf_supplier_vat": "GB123456789", "modified": "2026-12-22 13:00:00",
		})
		db = SimpleNamespace(exists=lambda *_a: True)
		with (
			patch.object(masters, "require_tenant_member", return_value={"role_mode": "staff"}),
			patch.object(masters, "_get_active_customization_policy", return_value=policy),
			patch.object(masters.frappe, "db", db),
			patch.object(masters.frappe, "get_doc", return_value=fake_doc),
			patch.object(masters.frappe, "get_all", side_effect=[["SUP-00001"], [dict(fake_doc._data)]]) as get_all,
		):
			fetched = masters.get_master("supplier", "SUP-00001")
			listed = masters.list_masters("supplier")

		self.assertEqual(fetched["cf_supplier_vat"], "GB123456789")
		self.assertIn("cf_supplier_vat", get_all.call_args_list[1].kwargs["fields"])
		self.assertFalse(listed["can_edit"])

		with (
			patch.object(masters, "require_tenant_admin", side_effect=frappe.PermissionError("Denied")),
			self.assertRaises(frappe.PermissionError),
		):
			masters.save_master("supplier", {"supplier_code": "X", "supplier_name": "X"})
