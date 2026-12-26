"""Focused unit tests for M2.2.5 master customization integration in masters.py."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx.tenant_api import masters


class _FakeDoc:
	def __init__(self, initial=None):
		self.name = (initial or {}).get("name", "CUST-00099")
		self._data = dict(initial or {})

	def get(self, key, default=None):
		return self._data.get(key, default)

	def set(self, key, value):
		self._data[key] = value

	def insert(self, ignore_permissions=False):
		return self

	def save(self, ignore_permissions=False):
		return self


class TestMastersCustomization(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if getattr(frappe, "cache", None) is None:
			def throw(message, exception=frappe.ValidationError, **_kwargs):
				raise exception(message)

			cls.tr_patch = patch("netryx.tenant_api.masters._", side_effect=lambda msg, *a, **k: msg)
			cls.throw_patch = patch("frappe.throw", side_effect=throw)
			cls.tr_patch.start()
			cls.throw_patch.start()
			cls.addClassCleanup(cls.tr_patch.stop)
			cls.addClassCleanup(cls.throw_patch.stop)

	def _customer_entry(self):
		return SimpleNamespace(
			doctype="Netryx Customer",
			locked_fields=frozenset({"customer_code", "status", "credit_limit"}),
			configurable_fields=frozenset(
				{"customer_name", "email", "phone", "payment_terms_days", "tax_id", "billing_address", "shipping_address", "notes"}
			),
			allowed_custom_fieldtypes=frozenset(
				{"Data", "Small Text", "Long Text", "Int", "Float", "Currency", "Date", "Datetime", "Check", "Select", "Link"}
			),
		)

	def _customer_base_map(self):
		return {
			"customer_code": {"fieldname": "customer_code", "label": "Customer Code", "fieldtype": "Data", "base_reqd": True, "read_only": False, "select_options": []},
			"customer_name": {"fieldname": "customer_name", "label": "Customer Name", "fieldtype": "Data", "base_reqd": True, "read_only": False, "select_options": []},
			"email": {"fieldname": "email", "label": "Email", "fieldtype": "Data", "base_reqd": False, "read_only": False, "select_options": []},
			"phone": {"fieldname": "phone", "label": "Phone", "fieldtype": "Data", "base_reqd": False, "read_only": False, "select_options": []},
			"tax_id": {"fieldname": "tax_id", "label": "Tax ID / VAT", "fieldtype": "Data", "base_reqd": False, "read_only": False, "select_options": []},
			"notes": {"fieldname": "notes", "label": "Notes", "fieldtype": "Small Text", "base_reqd": False, "read_only": False, "select_options": []},
		}

	def test_policy_returns_inactive_fallback_when_unconfigured_or_disabled(self):
		db_missing = SimpleNamespace(table_exists=lambda _dt: False, exists=lambda *_a: False)
		with patch.object(masters.frappe, "db", db_missing):
			self.assertEqual(
				masters._get_active_customization_policy("Netryx Customer"),
				{"active": False, "overrides": {}, "custom_fields": []},
			)

		db_present = SimpleNamespace(table_exists=lambda _dt: True, exists=lambda *_a: True)
		disabled_doc = SimpleNamespace(enabled=0, configuration_status="Disabled", field_customizations=[])
		with (
			patch.object(masters.frappe, "db", db_present),
			patch.object(masters.frappe, "get_doc", return_value=disabled_doc),
		):
			self.assertFalse(masters._get_active_customization_policy("Netryx Customer")["active"])

	def test_policy_filters_locked_unknown_and_missing_live_custom_fields(self):
		cfg_doc = SimpleNamespace(
			enabled=1,
			configuration_status="Active",
			field_customizations=[
				# Valid active custom field
				SimpleNamespace(
					fieldname="cf_gst_number", is_custom_field=1, is_active=1,
					custom_fieldtype="Small Text", custom_label="GST Number",
					mandatory=0, read_only=0, hidden=0, default_value="", select_options="", help_text="GSTIN",
				),
				# Inactive custom field -> ignored
				SimpleNamespace(
					fieldname="cf_old_field", is_custom_field=1, is_active=0,
					custom_fieldtype="Data", custom_label="Old",
					mandatory=0, read_only=0, hidden=1, default_value="", select_options="", help_text="",
				),
				# Custom field missing from live tabCustom Field -> ignored
				SimpleNamespace(
					fieldname="cf_ghost", is_custom_field=1, is_active=1,
					custom_fieldtype="Data", custom_label="Ghost",
					mandatory=0, read_only=0, hidden=0, default_value="", select_options="", help_text="",
				),
				# Attempted override on locked field -> ignored
				SimpleNamespace(
					fieldname="customer_code", is_custom_field=0, is_active=1,
					custom_label="Hacked", mandatory=0, read_only=1, hidden=1, default_value="", select_options="",
				),
				# Valid override on configurable base field
				SimpleNamespace(
					fieldname="phone", is_custom_field=0, is_active=1,
					custom_label="Mobile Number", mandatory=1, read_only=0, hidden=0, default_value="", select_options="",
				),
			],
		)
		live_cf = SimpleNamespace(
			fieldname="cf_gst_number", fieldtype="Small Text", label="GST Number",
			options="", default="", reqd=0, read_only=0, hidden=0, description="GSTIN",
		)
		db = SimpleNamespace(table_exists=lambda _dt: True, exists=lambda *_a: True, get_value=lambda *_a, **_kw: None)
		with (
			patch.object(masters.frappe, "db", db),
			patch.object(masters.frappe, "get_doc", return_value=cfg_doc),
			patch.object(masters, "get_form_entry", return_value=self._customer_entry()),
			patch.object(masters, "get_base_field_map", return_value=self._customer_base_map()),
			patch.object(masters.frappe, "get_all", return_value=[live_cf]),
		):
			policy = masters._get_active_customization_policy("Netryx Customer")

		self.assertTrue(policy["active"])
		self.assertEqual([cf["fieldname"] for cf in policy["custom_fields"]], ["cf_gst_number"])
		self.assertNotIn("customer_code", policy["overrides"])
		self.assertEqual(policy["overrides"]["phone"]["label"], "Mobile Number")
		self.assertTrue(policy["overrides"]["phone"]["reqd"])

	def test_save_master_persists_custom_field_applies_default_and_blocks_readonly_edit(self):
		policy = {
			"active": True,
			"overrides": {
				"notes": {"fieldname": "notes", "label": "Internal Notes", "fieldtype": "Small Text", "reqd": False, "read_only": True, "hidden": False, "default": None, "select_options": []},
				"phone": {"fieldname": "phone", "label": "Mobile Number", "fieldtype": "Data", "reqd": True, "read_only": False, "hidden": False, "default": None, "select_options": []},
			},
			"custom_fields": [
				{
					"fieldname": "cf_gst_number", "label": "GST Number", "fieldtype": "Small Text",
					"reqd": True, "read_only": False, "hidden": False, "default": "UNREGISTERED",
					"options": "", "select_options": [], "help_text": "GSTIN",
				},
				{
					"fieldname": "cf_locked_tag", "label": "Tag", "fieldtype": "Data",
					"reqd": False, "read_only": True, "hidden": False, "default": "STD",
					"options": "", "select_options": [], "help_text": "",
				},
			],
		}

		# CREATE: applies defaults for omitted fields & ignores unknown key
		created = _FakeDoc()
		db_create = SimpleNamespace(exists=lambda *_a: False, commit=MagicMock())
		with (
			patch.object(masters, "require_tenant_admin"),
			patch.object(masters, "require_active_entitlement"),
			patch.object(masters, "_get_active_customization_policy", return_value=policy),
			patch.object(masters.frappe, "db", db_create),
			patch.object(masters.frappe, "new_doc", return_value=created),
			patch.object(masters, "record_admin_audit"),
		):
			result = masters.save_master(
				"customer",
				{"customer_code": "C-1", "customer_name": "Acme", "phone": "999", "cf_unknown": "DROP"},
			)
		self.assertEqual(result["cf_gst_number"], "UNREGISTERED")
		self.assertEqual(result["cf_locked_tag"], "STD")
		self.assertNotIn("cf_unknown", created._data)

		# CREATE missing overridden mandatory base field -> ValidationError
		with (
			patch.object(masters, "require_tenant_admin"),
			patch.object(masters, "require_active_entitlement"),
			patch.object(masters, "_get_active_customization_policy", return_value=policy),
			patch.object(masters.frappe, "new_doc", return_value=_FakeDoc()),
		):
			with self.assertRaises(frappe.ValidationError):
				masters.save_master("customer", {"customer_code": "C-2", "customer_name": "No Phone"})

		# EDIT: preserves read_only base override & read_only custom field while updating editable custom field
		existing = _FakeDoc({
			"name": "CUST-00001", "customer_code": "C-1", "customer_name": "Acme",
			"status": "Active", "phone": "999", "notes": "Keep me",
			"cf_gst_number": "OLD-GST", "cf_locked_tag": "STD",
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
				"customer",
				{"notes": "TAMPER", "cf_locked_tag": "TAMPER", "cf_gst_number": "27AABCU9603R1ZM", "phone": "888"},
				name="CUST-00001",
			)
		self.assertEqual(updated["notes"], "Keep me")
		self.assertEqual(updated["cf_locked_tag"], "STD")
		self.assertEqual(updated["cf_gst_number"], "27AABCU9603R1ZM")
		self.assertEqual(updated["phone"], "888")

	def test_coerce_field_value_validates_types_and_select(self):
		self.assertEqual(masters._coerce_field_value("12", "Int", "Count"), 12)
		self.assertEqual(masters._coerce_field_value("10.5", "Float", "Rate"), 10.5)
		self.assertEqual(masters._coerce_field_value("true", "Check", "Flag"), 1)
		self.assertEqual(masters._coerce_field_value("2026-12-22T11:00", "Datetime", "At"), "2026-12-22 11:00")
		self.assertEqual(
			masters._coerce_field_value("Gold", "Select", "Tier", select_options=["Gold", "Silver"]),
			"Gold",
		)
		with self.assertRaises(frappe.ValidationError):
			masters._coerce_field_value("Platinum", "Select", "Tier", select_options=["Gold", "Silver"])
		with self.assertRaises(frappe.ValidationError):
			masters._coerce_field_value("abc", "Int", "Count")
