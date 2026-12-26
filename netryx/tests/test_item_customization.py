"""Focused unit tests for M2.4 Item Customization Integration."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx.customization.field_validation import build_validation_descriptor
from netryx.customization.schema import get_base_field_map, get_form_entry
from netryx.netryx.doctype.netryx_item.netryx_item import NetryxItem
from netryx.tenant_api import masters


class _FakeItemDoc:
	def __init__(self, initial=None):
		self.name = (initial or {}).get("name", "ITEM-00001")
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


class TestItemCustomization(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if getattr(frappe, "cache", None) is None:
			def throw(message, exception=frappe.ValidationError, **_kwargs):
				raise exception(message)

			cls.tr_fv = patch("netryx.customization.field_validation._", side_effect=lambda m, *a, **k: m)
			cls.tr_m = patch("netryx.tenant_api.masters._", side_effect=lambda m, *a, **k: m)
			cls.tr_i = patch("netryx.netryx.doctype.netryx_item.netryx_item._", side_effect=lambda m, *a, **k: m)
			cls.throw_patch = patch("frappe.throw", side_effect=throw)
			for p in (cls.tr_fv, cls.tr_m, cls.tr_i, cls.throw_patch):
				p.start()
				cls.addClassCleanup(p.stop)

	def _build_item_controller(self, **kwargs):
		doc = NetryxItem.__new__(NetryxItem)
		doc.name = kwargs.get("name", "ITEM-00001")
		doc.item_code = kwargs.get("item_code", "sku-001")
		doc.item_name = kwargs.get("item_name", "Widget A")
		doc.uom = kwargs.get("uom", "Nos")
		doc.standard_buy_rate = kwargs.get("standard_buy_rate", 10.0)
		doc.standard_sell_rate = kwargs.get("standard_sell_rate", 15.0)
		doc.reorder_level = kwargs.get("reorder_level", 5.0)
		doc.is_stock_item = kwargs.get("is_stock_item", 1)
		doc._is_new_flag = kwargs.get("is_new", True)
		doc._prev = kwargs.get("prev", None)
		doc.is_new = lambda: doc._is_new_flag
		doc.get_doc_before_save = lambda: doc._prev
		return doc

	def test_item_registry_locks_all_six_protected_fields_and_allows_five_configurable(self):
		entry = get_form_entry("Netryx Item")
		expected_locked = (
			"item_code",
			"uom",
			"status",
			"is_stock_item",
			"standard_buy_rate",
			"standard_sell_rate",
		)
		expected_configurable = (
			"item_name",
			"item_group",
			"reorder_level",
			"default_warehouse",
			"description",
		)
		for field in expected_locked:
			self.assertIn(field, entry.locked_fields)
			self.assertNotIn(field, entry.configurable_fields)
		for field in expected_configurable:
			self.assertIn(field, entry.configurable_fields)
			self.assertNotIn(field, entry.locked_fields)

	def test_item_policy_returns_inactive_fallback_when_unconfigured_or_disabled(self):
		db_missing = SimpleNamespace(table_exists=lambda _dt: False, exists=lambda *_a: False)
		with patch.object(masters.frappe, "db", db_missing):
			self.assertEqual(
				masters._get_active_customization_policy("Netryx Item"),
				{"active": False, "overrides": {}, "custom_fields": []},
			)

		db_present = SimpleNamespace(table_exists=lambda _dt: True, exists=lambda *_a: True)
		disabled_doc = SimpleNamespace(enabled=0, configuration_status="Disabled", field_customizations=[])
		with (
			patch.object(masters.frappe, "db", db_present),
			patch.object(masters.frappe, "get_doc", return_value=disabled_doc),
		):
			self.assertFalse(masters._get_active_customization_policy("Netryx Item")["active"])

	def test_item_policy_filters_all_six_locked_fields_and_loads_configurable_and_custom(self):
		locked_attempts = [
			SimpleNamespace(
				fieldname=fname, is_custom_field=0, is_active=1,
				custom_label="Tampered", mandatory=0, read_only=1, hidden=1, default_value="", select_options="",
			)
			for fname in ("item_code", "uom", "status", "is_stock_item", "standard_buy_rate", "standard_sell_rate")
		]
		configurable_overrides = [
			SimpleNamespace(
				fieldname="item_name", is_custom_field=0, is_active=1,
				custom_label="SKU Title", mandatory=1, read_only=0, hidden=0, default_value="", select_options="",
			),
			SimpleNamespace(
				fieldname="item_group", is_custom_field=0, is_active=1,
				custom_label="Category", mandatory=0, read_only=0, hidden=0, default_value="Hardware", select_options="",
			),
			SimpleNamespace(
				fieldname="reorder_level", is_custom_field=0, is_active=1,
				custom_label="Min Stock Alert", mandatory=0, read_only=0, hidden=0, default_value="10", select_options="",
			),
			SimpleNamespace(
				fieldname="default_warehouse", is_custom_field=0, is_active=1,
				custom_label="Primary Warehouse", mandatory=0, read_only=0, hidden=0, default_value="", select_options="",
			),
			SimpleNamespace(
				fieldname="description", is_custom_field=0, is_active=1,
				custom_label="Item Specs", mandatory=0, read_only=1, hidden=0, default_value="", select_options="",
			),
		]
		custom_row = SimpleNamespace(
			fieldname="cf_origin_ref", is_custom_field=1, is_active=1,
			custom_fieldtype="Data", custom_label="Origin Reference",
			mandatory=0, read_only=0, hidden=0, default_value="", select_options="", help_text="Optional ref",
		)
		live_cf = SimpleNamespace(
			fieldname="cf_origin_ref", fieldtype="Data", label="Origin Reference",
			options="", default="", reqd=0, read_only=0, hidden=0, description="Optional ref",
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
			patch.object(masters, "get_form_entry", return_value=get_form_entry("Netryx Item")),
			patch.object(masters, "get_base_field_map", return_value=get_base_field_map("Netryx Item")),
			patch.object(masters.frappe, "get_all", return_value=[live_cf]),
		):
			policy = masters._get_active_customization_policy("Netryx Item")

		self.assertTrue(policy["active"])
		for locked in ("item_code", "uom", "status", "is_stock_item", "standard_buy_rate", "standard_sell_rate"):
			self.assertNotIn(locked, policy["overrides"])
		self.assertEqual(
			set(policy["overrides"].keys()),
			{"item_name", "item_group", "reorder_level", "default_warehouse", "description"},
		)
		self.assertEqual([cf["fieldname"] for cf in policy["custom_fields"]], ["cf_origin_ref"])

	def test_save_item_enforces_defaults_mandatory_readonly_and_international_validation(self):
		policy = {
			"active": True,
			"overrides": {
				"description": {"fieldname": "description", "label": "Item Specs", "fieldtype": "Small Text", "reqd": False, "read_only": True, "hidden": False, "default": None, "select_options": []},
				"item_group": {"fieldname": "item_group", "label": "Category", "fieldtype": "Data", "reqd": True, "read_only": False, "hidden": False, "default": "Components", "select_options": []},
			},
			"custom_fields": [
				{
					"fieldname": "cf_manufacturer_tax_id", "label": "Manufacturer Tax ID", "fieldtype": "Data",
					"reqd": False, "read_only": False, "hidden": False, "default": "",
					"options": "", "select_options": [], "help_text": "",
					"validation": build_validation_descriptor({
						"validation_type": "tax_id",
						"validation_country": "DE",
						"validation_id_type": "vat_id",
						"validation_normalize": True,
					}),
				},
				{
					"fieldname": "cf_catalog_tier", "label": "Catalog Tier", "fieldtype": "Data",
					"reqd": False, "read_only": True, "hidden": False, "default": "CORE",
					"options": "", "select_options": [], "help_text": "",
				},
			],
		}

		# 1. Invalid DE VAT ID blocked before insert
		bad_doc = _FakeItemDoc()
		with (
			patch.object(masters, "require_tenant_admin"),
			patch.object(masters, "require_active_entitlement"),
			patch.object(masters, "_get_active_customization_policy", return_value=policy),
			patch.object(masters.frappe, "new_doc", return_value=bad_doc),
		):
			with self.assertRaises(frappe.ValidationError):
				masters.save_master(
					"item",
					{"item_code": "SKU-BAD", "item_name": "Bad Tax Item", "cf_manufacturer_tax_id": "DE111111126"},
				)
		self.assertFalse(bad_doc.inserted)

		# 2. Valid create applies defaults, normalizes DE VAT, drops unknown key
		good_doc = _FakeItemDoc()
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
				"item",
				{
					"item_code": "SKU-DE-1",
					"item_name": "Precision Bearing",
					"cf_manufacturer_tax_id": "de 111 111 125",
					"cf_unknown": "IGNORE",
				},
			)
		self.assertTrue(good_doc.inserted)
		self.assertEqual(created["item_group"], "Components")
		self.assertEqual(created["cf_catalog_tier"], "CORE")
		self.assertEqual(created["cf_manufacturer_tax_id"], "DE111111125")
		self.assertNotIn("cf_unknown", good_doc._data)

		# 3. Missing overridden mandatory item_group rejected on edit
		existing = _FakeItemDoc({
			"name": "ITEM-00001", "item_code": "SKU-DE-1", "item_name": "Precision Bearing",
			"item_group": "Components", "uom": "Nos", "status": "Active",
			"description": "Locked spec", "cf_catalog_tier": "CORE", "cf_manufacturer_tax_id": "DE111111125",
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
				masters.save_master("item", {"item_group": ""}, name="ITEM-00001")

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
				"item",
				{
					"item_group": "Bearings",
					"description": "TAMPER",
					"cf_catalog_tier": "TAMPER",
					"cf_manufacturer_tax_id": "de 111 111 125",
				},
				name="ITEM-00001",
			)
		self.assertTrue(existing.saved)
		self.assertEqual(updated["description"], "Locked spec")
		self.assertEqual(updated["cf_catalog_tier"], "CORE")
		self.assertEqual(updated["item_group"], "Bearings")

	def test_item_list_get_include_custom_fields_and_block_staff_write(self):
		policy = {
			"active": True,
			"overrides": {},
			"custom_fields": [{"fieldname": "cf_manufacturer_tax_id", "label": "Manufacturer Tax ID", "fieldtype": "Data"}],
		}
		fake_doc = _FakeItemDoc({
			"name": "ITEM-00001", "item_code": "SKU-1", "item_name": "Widget",
			"uom": "Nos", "status": "Active", "cf_manufacturer_tax_id": "DE111111125",
			"modified": "2026-12-22 14:00:00",
		})
		db = SimpleNamespace(exists=lambda *_a: True)
		with (
			patch.object(masters, "require_tenant_member", return_value={"role_mode": "staff"}),
			patch.object(masters, "_get_active_customization_policy", return_value=policy),
			patch.object(masters.frappe, "db", db),
			patch.object(masters.frappe, "get_doc", return_value=fake_doc),
			patch.object(masters.frappe, "get_all", side_effect=[["ITEM-00001"], [dict(fake_doc._data)]]) as get_all,
		):
			fetched = masters.get_master("item", "ITEM-00001")
			listed = masters.list_masters("item")

		self.assertEqual(fetched["cf_manufacturer_tax_id"], "DE111111125")
		self.assertIn("cf_manufacturer_tax_id", get_all.call_args_list[1].kwargs["fields"])
		self.assertFalse(listed["can_edit"])

		with (
			patch.object(masters, "require_tenant_admin", side_effect=frappe.PermissionError("Denied")),
			self.assertRaises(frappe.PermissionError),
		):
			masters.save_master("item", {"item_code": "X", "item_name": "X"})

	def test_item_controller_uppercase_uniqueness_rates_and_stock_ledger_guard(self):
		# Uppercase normalization & duplicate rejection
		doc = self._build_item_controller(item_code=" sku-100 ", item_name=" Bolt M8 ")
		db_ok = SimpleNamespace(get_value=lambda *_a, **_kw: None, table_exists=lambda _dt: False)
		with patch("netryx.netryx.doctype.netryx_item.netryx_item.frappe.db", db_ok):
			doc.validate()
		self.assertEqual(doc.item_code, "SKU-100")
		self.assertEqual(doc.item_name, "Bolt M8")

		db_dup = SimpleNamespace(get_value=lambda *_a, **_kw: "ITEM-00002", table_exists=lambda _dt: False)
		with (
			patch("netryx.netryx.doctype.netryx_item.netryx_item.frappe.db", db_dup),
			self.assertRaises(frappe.ValidationError),
		):
			self._build_item_controller(item_code="sku-100").validate()

		# Negative buy rate / sell rate / reorder level rejected
		for field in ("standard_buy_rate", "standard_sell_rate", "reorder_level"):
			with (
				self.subTest(field=field),
				patch("netryx.netryx.doctype.netryx_item.netryx_item.frappe.db", db_ok),
				self.assertRaises(frappe.ValidationError),
			):
				self._build_item_controller(**{field: -1}).validate()

		# Cannot toggle is_stock_item once stock ledger entries exist
		db_sle = SimpleNamespace(
			get_value=lambda *_a, **_kw: None,
			table_exists=lambda dt: dt == "Netryx Stock Ledger Entry",
			exists=lambda dt, _filters=None: dt == "Netryx Stock Ledger Entry",
		)
		toggle_doc = self._build_item_controller(
			is_new=False,
			is_stock_item=0,
			prev=SimpleNamespace(is_stock_item=1),
		)
		with (
			patch("netryx.netryx.doctype.netryx_item.netryx_item.frappe.db", db_sle),
			self.assertRaises(frappe.ValidationError),
		):
			toggle_doc.validate()
