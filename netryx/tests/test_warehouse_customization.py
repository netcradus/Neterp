"""Focused unit tests for M2.5 Warehouse Customization Integration."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx.customization.field_validation import build_validation_descriptor
from netryx.customization.schema import get_base_field_map, get_form_entry
from netryx.netryx.doctype.netryx_warehouse.netryx_warehouse import NetryxWarehouse
from netryx.tenant_api import masters


class _FakeWarehouseDoc:
	def __init__(self, initial=None):
		self.name = (initial or {}).get("name", "WH-00001")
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


class TestWarehouseCustomization(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if getattr(frappe, "cache", None) is None:
			def throw(message, exception=frappe.ValidationError, **_kwargs):
				raise exception(message)

			cls.tr_fv = patch("netryx.customization.field_validation._", side_effect=lambda m, *a, **k: m)
			cls.tr_m = patch("netryx.tenant_api.masters._", side_effect=lambda m, *a, **k: m)
			cls.tr_w = patch("netryx.netryx.doctype.netryx_warehouse.netryx_warehouse._", side_effect=lambda m, *a, **k: m)
			cls.throw_patch = patch("frappe.throw", side_effect=throw)
			for p in (cls.tr_fv, cls.tr_m, cls.tr_w, cls.throw_patch):
				p.start()
				cls.addClassCleanup(p.stop)

	def _build_warehouse_controller(self, **kwargs):
		doc = NetryxWarehouse.__new__(NetryxWarehouse)
		doc.name = kwargs.get("name", "WH-00001")
		doc.warehouse_code = kwargs.get("warehouse_code", "wh-main")
		doc.warehouse_name = kwargs.get("warehouse_name", "Main Warehouse")
		doc.is_default = kwargs.get("is_default", 0)
		return doc

	def test_warehouse_registry_locks_protected_fields_and_allows_configurable(self):
		entry = get_form_entry("Netryx Warehouse")
		for locked in ("warehouse_code", "status", "is_default"):
			self.assertIn(locked, entry.locked_fields)
			self.assertNotIn(locked, entry.configurable_fields)
		for configurable in ("warehouse_name", "address", "notes"):
			self.assertIn(configurable, entry.configurable_fields)
			self.assertNotIn(configurable, entry.locked_fields)

	def test_warehouse_policy_returns_inactive_fallback_when_unconfigured_or_disabled(self):
		db_missing = SimpleNamespace(table_exists=lambda _dt: False, exists=lambda *_a: False)
		with patch.object(masters.frappe, "db", db_missing):
			self.assertEqual(
				masters._get_active_customization_policy("Netryx Warehouse"),
				{"active": False, "overrides": {}, "custom_fields": []},
			)

		db_present = SimpleNamespace(table_exists=lambda _dt: True, exists=lambda *_a: True)
		disabled_doc = SimpleNamespace(enabled=0, configuration_status="Disabled", field_customizations=[])
		with (
			patch.object(masters.frappe, "db", db_present),
			patch.object(masters.frappe, "get_doc", return_value=disabled_doc),
		):
			self.assertFalse(masters._get_active_customization_policy("Netryx Warehouse")["active"])

	def test_warehouse_policy_filters_locked_fields_and_loads_configurable_and_custom(self):
		locked_attempts = [
			SimpleNamespace(
				fieldname=fname, is_custom_field=0, is_active=1,
				custom_label="Tampered", mandatory=0, read_only=1, hidden=1, default_value="", select_options="",
			)
			for fname in ("warehouse_code", "status", "is_default")
		]
		configurable_overrides = [
			SimpleNamespace(
				fieldname="warehouse_name", is_custom_field=0, is_active=1,
				custom_label="Location Name", mandatory=1, read_only=0, hidden=0, default_value="", select_options="",
			),
			SimpleNamespace(
				fieldname="address", is_custom_field=0, is_active=1,
				custom_label="Street Address", mandatory=0, read_only=0, hidden=0, default_value="Default Bay", select_options="",
			),
			SimpleNamespace(
				fieldname="notes", is_custom_field=0, is_active=1,
				custom_label="Dock Notes", mandatory=0, read_only=1, hidden=0, default_value="", select_options="",
			),
		]
		custom_row = SimpleNamespace(
			fieldname="cf_site_tax_id", is_custom_field=1, is_active=1,
			custom_fieldtype="Data", custom_label="Site Tax ID",
			mandatory=0, read_only=0, hidden=0, default_value="", select_options="", help_text="Optional tax ID",
		)
		live_cf = SimpleNamespace(
			fieldname="cf_site_tax_id", fieldtype="Data", label="Site Tax ID",
			options="", default="", reqd=0, read_only=0, hidden=0, description="Optional tax ID",
		)
		cfg_doc = SimpleNamespace(
			enabled=1,
			configuration_status="Active",
			field_customizations=[*locked_attempts, *configurable_overrides, custom_row],
		)
		db = SimpleNamespace(table_exists=lambda _dt: True, exists=lambda *_a: True, get_value=lambda *_a, **_kw: None)
		with (
			patch.object(masters.frappe, "db", db),
			patch.object(masters.frappe, "get_doc", return_value=cfg_doc),
			patch.object(masters, "get_form_entry", return_value=get_form_entry("Netryx Warehouse")),
			patch.object(masters, "get_base_field_map", return_value=get_base_field_map("Netryx Warehouse")),
			patch.object(masters.frappe, "get_all", return_value=[live_cf]),
		):
			policy = masters._get_active_customization_policy("Netryx Warehouse")

		self.assertTrue(policy["active"])
		for locked in ("warehouse_code", "status", "is_default"):
			self.assertNotIn(locked, policy["overrides"])
		self.assertEqual(set(policy["overrides"].keys()), {"warehouse_name", "address", "notes"})
		self.assertEqual([cf["fieldname"] for cf in policy["custom_fields"]], ["cf_site_tax_id"])

	def test_save_warehouse_enforces_defaults_mandatory_readonly_and_international_validation(self):
		policy = {
			"active": True,
			"overrides": {
				"notes": {"fieldname": "notes", "label": "Dock Notes", "fieldtype": "Small Text", "reqd": False, "read_only": True, "hidden": False, "default": None, "select_options": []},
				"address": {"fieldname": "address", "label": "Street Address", "fieldtype": "Small Text", "reqd": True, "read_only": False, "hidden": False, "default": "Gate A", "select_options": []},
			},
			"custom_fields": [
				{
					"fieldname": "cf_site_abn", "label": "Facility ABN", "fieldtype": "Data",
					"reqd": False, "read_only": False, "hidden": False, "default": "",
					"options": "", "select_options": [], "help_text": "",
					"validation": build_validation_descriptor({
						"validation_type": "tax_id",
						"validation_country": "AU",
						"validation_id_type": "abn",
						"validation_normalize": True,
					}),
				},
				{
					"fieldname": "cf_zone_code", "label": "Zone Code", "fieldtype": "Data",
					"reqd": False, "read_only": True, "hidden": False, "default": "ZONE-1",
					"options": "", "select_options": [], "help_text": "",
				},
			],
		}

		# 1. Invalid AU ABN rejected before DB insert
		bad_doc = _FakeWarehouseDoc()
		with (
			patch.object(masters, "require_tenant_admin"),
			patch.object(masters, "require_active_entitlement"),
			patch.object(masters, "_get_active_customization_policy", return_value=policy),
			patch.object(masters.frappe, "new_doc", return_value=bad_doc),
		):
			with self.assertRaises(frappe.ValidationError):
				masters.save_master(
					"warehouse",
					{"warehouse_code": "WH-BAD", "warehouse_name": "Bad ABN", "cf_site_abn": "51824753557"},
				)
		self.assertFalse(bad_doc.inserted)

		# 2. Valid create applies defaults, normalizes AU ABN, drops unknown keys
		good_doc = _FakeWarehouseDoc()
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
				"warehouse",
				{
					"warehouse_code": "WH-AU-1",
					"warehouse_name": "Sydney Hub",
					"cf_site_abn": "51 824 753 556",
					"cf_unknown": "IGNORE",
				},
			)
		self.assertTrue(good_doc.inserted)
		self.assertEqual(created["address"], "Gate A")
		self.assertEqual(created["cf_zone_code"], "ZONE-1")
		self.assertEqual(created["cf_site_abn"], "51824753556")
		self.assertNotIn("cf_unknown", good_doc._data)

		# 3. Missing overridden mandatory address rejected on edit
		existing = _FakeWarehouseDoc({
			"name": "WH-00001", "warehouse_code": "WH-AU-1", "warehouse_name": "Sydney Hub",
			"status": "Active", "is_default": 0, "address": "Gate A", "notes": "Keep dock note",
			"cf_zone_code": "ZONE-1", "cf_site_abn": "51824753556",
		})
		db_edit = SimpleNamespace(exists=lambda *_a: True, commit=MagicMock())
		with (
			patch.object(masters, "require_tenant_admin"),
			patch.object(masters, "require_active_entitlement"),
			patch.object(masters, "_get_active_customization_policy", return_value=policy),
			patch.object(masters.frappe, "db", db_edit),
			patch.object(masters.frappe, "get_doc", return_value=existing),
		):
			with self.assertRaises(frappe.ValidationError):
				masters.save_master("warehouse", {"address": ""}, name="WH-00001")

		# 4. Edit preserves read-only override & read-only custom field
		with (
			patch.object(masters, "require_tenant_admin"),
			patch.object(masters, "require_active_entitlement"),
			patch.object(masters, "_get_active_customization_policy", return_value=policy),
			patch.object(masters.frappe, "db", db_edit),
			patch.object(masters.frappe, "get_doc", return_value=existing),
			patch.object(masters, "record_admin_audit"),
		):
			updated = masters.save_master(
				"warehouse",
				{
					"address": "Gate B",
					"notes": "TAMPER",
					"cf_zone_code": "TAMPER",
					"cf_site_abn": "51 824 753 556",
				},
				name="WH-00001",
			)
		self.assertTrue(existing.saved)
		self.assertEqual(updated["address"], "Gate B")
		self.assertEqual(updated["notes"], "Keep dock note")
		self.assertEqual(updated["cf_zone_code"], "ZONE-1")

	def test_warehouse_list_get_include_custom_fields_and_block_staff_write(self):
		policy = {
			"active": True,
			"overrides": {},
			"custom_fields": [{"fieldname": "cf_site_abn", "label": "Facility ABN", "fieldtype": "Data"}],
		}
		fake_doc = _FakeWarehouseDoc({
			"name": "WH-00001", "warehouse_code": "WH-MAIN", "warehouse_name": "Main",
			"status": "Active", "is_default": 1, "cf_site_abn": "51824753556",
			"modified": "2026-12-22 14:20:00",
		})
		db = SimpleNamespace(exists=lambda *_a: True)
		with (
			patch.object(masters, "require_tenant_member", return_value={"role_mode": "staff"}),
			patch.object(masters, "_get_active_customization_policy", return_value=policy),
			patch.object(masters.frappe, "db", db),
			patch.object(masters.frappe, "get_doc", return_value=fake_doc),
			patch.object(masters.frappe, "get_all", side_effect=[["WH-00001"], [dict(fake_doc._data)]]) as get_all,
		):
			fetched = masters.get_master("warehouse", "WH-00001")
			listed = masters.list_masters("warehouse")

		self.assertEqual(fetched["cf_site_abn"], "51824753556")
		self.assertIn("cf_site_abn", get_all.call_args_list[1].kwargs["fields"])
		self.assertFalse(listed["can_edit"])

		with (
			patch.object(masters, "require_tenant_admin", side_effect=frappe.PermissionError("Denied")),
			self.assertRaises(frappe.PermissionError),
		):
			masters.save_master("warehouse", {"warehouse_code": "X", "warehouse_name": "X"})

	def test_warehouse_controller_code_uniqueness_required_name_and_single_default(self):
		# Uppercase normalization
		doc = self._build_warehouse_controller(warehouse_code=" wh-north ", warehouse_name=" North Hub ")
		db_ok = SimpleNamespace(get_value=lambda *_a, **_kw: None, set_value=MagicMock())
		with patch("netryx.netryx.doctype.netryx_warehouse.netryx_warehouse.frappe.db", db_ok):
			doc.validate()
		self.assertEqual(doc.warehouse_code, "WH-NORTH")
		self.assertEqual(doc.warehouse_name, "North Hub")

		# Required warehouse_name
		with (
			patch("netryx.netryx.doctype.netryx_warehouse.netryx_warehouse.frappe.db", db_ok),
			self.assertRaises(frappe.ValidationError),
		):
			self._build_warehouse_controller(warehouse_name="   ").validate()

		# Duplicate warehouse_code rejected
		db_dup = SimpleNamespace(get_value=lambda *_a, **_kw: "WH-00002", set_value=MagicMock())
		with (
			patch("netryx.netryx.doctype.netryx_warehouse.netryx_warehouse.frappe.db", db_dup),
			self.assertRaises(frappe.ValidationError),
		):
			self._build_warehouse_controller(warehouse_code="wh-north").validate()

		# Single-default invariant unsets previous default warehouses
		db_def = SimpleNamespace(get_value=lambda *_a, **_kw: None, set_value=MagicMock())
		with (
			patch("netryx.netryx.doctype.netryx_warehouse.netryx_warehouse.frappe.db", db_def),
			patch("netryx.netryx.doctype.netryx_warehouse.netryx_warehouse.frappe.get_all", return_value=["WH-00002", "WH-00003"]),
		):
			self._build_warehouse_controller(name="WH-00004", warehouse_code="wh-new", is_default=1).validate()
		self.assertEqual(db_def.set_value.call_count, 2)
		db_def.set_value.assert_any_call("Netryx Warehouse", "WH-00002", "is_default", 0)
		db_def.set_value.assert_any_call("Netryx Warehouse", "WH-00003", "is_default", 0)
