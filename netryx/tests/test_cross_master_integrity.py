"""Unit tests for M2.6 Cross-Master Integration & Relationship Validation.

Zero database writes — uses isolated mocks for Frappe DB/doc APIs so tests can
run safely without mutating ``netryx.localhost``.
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx.inventory import stock_ledger
from netryx.netryx.doctype.netryx_warehouse.netryx_warehouse import NetryxWarehouse
from netryx.tenant_api import masters


class _FakeDoc:
	def __init__(self, name: str, initial: dict | None = None):
		self.name = name
		self._data = dict(initial or {})
		self.inserted = False
		self.saved = False

	@property
	def status(self):
		return self._data.get("status")

	@status.setter
	def status(self, value):
		self._data["status"] = value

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


class TestCrossMasterIntegrity(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if getattr(frappe, "cache", None) is None:
			def throw(message, exception=frappe.ValidationError, **_kwargs):
				raise exception(message)

			cls.patches = [
				patch("netryx.tenant_api.masters._", side_effect=lambda m, *a, **k: m),
				patch("netryx.tenant_api.masters.require_active_entitlement"),
				patch("netryx.inventory.stock_ledger._", side_effect=lambda m, *a, **k: m),
				patch("netryx.netryx.doctype.netryx_warehouse.netryx_warehouse._", side_effect=lambda m, *a, **k: m),
				patch("frappe.throw", side_effect=throw),
				patch("frappe.utils.data.rounded", side_effect=lambda val, precision=0, *_a, **_k: round(float(val or 0), precision)),
			]
			for p in cls.patches:
				p.start()
				cls.addClassCleanup(p.stop)

	def _clean_db(
		self,
		*,
		exists_map=None,
		values_map=None,
		sql_handler=None,
		tables=None,
		has_column=True,
	):
		exists_map = exists_map or {}
		values_map = values_map or {}
		tables = set(tables if tables is not None else [])

		def fake_exists(doctype, filters=None):
			if isinstance(filters, dict):
				return exists_map.get((doctype, tuple(sorted(filters.items()))), False)
			return exists_map.get((doctype, filters), False)

		def _freeze(val):
			if isinstance(val, list):
				return tuple(_freeze(v) for v in val)
			if isinstance(val, dict):
				return tuple(sorted((k, _freeze(v)) for k, v in val.items()))
			return val

		def fake_get_value(doctype, filters=None, fieldname=None, as_dict=False, **_kwargs):
			norm_filters = _freeze(filters)
			norm_field = tuple(fieldname) if isinstance(fieldname, list) else fieldname
			key = (doctype, norm_filters, norm_field)
			if key in values_map:
				val = values_map[key]
				if as_dict and isinstance(val, dict):
					return frappe._dict(val)
				return val
			return None

		def fake_sql(query, params=None, **_kwargs):
			if sql_handler:
				return sql_handler(query, params)
			return []

		return SimpleNamespace(
			exists=fake_exists,
			get_value=fake_get_value,
			sql=fake_sql,
			table_exists=lambda dt: dt in tables,
			has_column=lambda _dt, _col: has_column,
			set_value=MagicMock(),
			commit=MagicMock(),
		)

	# ------------------------------------------------------------------
	# _validate_link_references
	# ------------------------------------------------------------------
	def test_rejects_new_base_link_nonexistent_or_inactive(self):
		cfg = masters.MASTER_CONFIG["item"]
		policy = {"active": True, "overrides": {}, "custom_fields": []}
		doc = _FakeDoc("ITEM-001", {"default_warehouse": "WH-MISS"})

		with patch.object(masters.frappe, "db", self._clean_db(exists_map={})):
			with self.assertRaises(frappe.ValidationError) as ctx:
				masters._validate_link_references(doc, cfg, policy, prev_doc=None)
			self.assertIn("does not exist", str(ctx.exception))

		doc_inact = _FakeDoc("ITEM-001", {"default_warehouse": "WH-OLD"})
		db = self._clean_db(
			exists_map={("Netryx Warehouse", "WH-OLD"): True},
			values_map={("Netryx Warehouse", "WH-OLD", "status"): "Inactive"},
		)
		with patch.object(masters.frappe, "db", db):
			with self.assertRaises(frappe.ValidationError) as ctx:
				masters._validate_link_references(doc_inact, cfg, policy, prev_doc=None)
			self.assertIn("Inactive", str(ctx.exception))

	def test_allows_new_base_link_when_active(self):
		cfg = masters.MASTER_CONFIG["item"]
		policy = {"active": True, "overrides": {}, "custom_fields": []}
		doc = _FakeDoc("ITEM-001", {"default_warehouse": "WH-ACT"})
		db = self._clean_db(
			exists_map={("Netryx Warehouse", "WH-ACT"): True},
			values_map={("Netryx Warehouse", "WH-ACT", "status"): "Active"},
		)
		with patch.object(masters.frappe, "db", db):
			masters._validate_link_references(doc, cfg, policy, prev_doc=None)

	def test_custom_link_validation_and_allowlist(self):
		cfg = masters.MASTER_CONFIG["customer"]
		policy = {
			"active": True,
			"overrides": {},
			"custom_fields": [
				{
					"fieldname": "cf_supplier",
					"label": "Preferred Supplier",
					"fieldtype": "Link",
					"options": "Netryx Supplier",
				}
			],
		}
		doc_hold = _FakeDoc("CUST-001", {"cf_supplier": "SUP-HOLD"})
		db_hold = self._clean_db(
			exists_map={("Netryx Supplier", "SUP-HOLD"): True},
			values_map={("Netryx Supplier", "SUP-HOLD", "status"): "On Hold"},
		)
		with patch.object(masters.frappe, "db", db_hold):
			with self.assertRaises(frappe.ValidationError) as ctx:
				masters._validate_link_references(doc_hold, cfg, policy, prev_doc=None)
			self.assertIn("On Hold", str(ctx.exception))

		bad_policy = {
			"active": True,
			"overrides": {},
			"custom_fields": [
				{
					"fieldname": "cf_bad",
					"label": "Unsafe Link",
					"fieldtype": "Link",
					"options": "User",
				}
			],
		}
		doc_bad = _FakeDoc("CUST-001", {"cf_bad": "Administrator"})
		with patch.object(masters.frappe, "db", self._clean_db()):
			with self.assertRaises(frappe.ValidationError) as ctx:
				masters._validate_link_references(doc_bad, cfg, bad_policy, prev_doc=None)
			self.assertIn("Invalid link target", str(ctx.exception))

		db_active = self._clean_db(
			exists_map={("Netryx Supplier", "SUP-ACT"): True},
			values_map={("Netryx Supplier", "SUP-ACT", "status"): "Active"},
		)
		doc_ok = _FakeDoc("CUST-001", {"cf_supplier": "SUP-ACT"})
		with patch.object(masters.frappe, "db", db_active):
			masters._validate_link_references(doc_ok, cfg, policy, prev_doc=None)

	def test_unchanged_inactive_link_allowed_and_change_rules_enforced(self):
		cfg = masters.MASTER_CONFIG["item"]
		policy = {
			"active": True,
			"overrides": {},
			"custom_fields": [
				{
					"fieldname": "cf_pref_cust",
					"label": "Preferred Customer",
					"fieldtype": "Link",
					"options": "Netryx Customer",
				}
			],
		}
		prev = {"default_warehouse": "WH-OLD", "cf_pref_cust": "CUST-OLD"}
		doc_same = _FakeDoc("ITEM-001", {"default_warehouse": "WH-OLD", "cf_pref_cust": "CUST-OLD", "item_name": "Renamed"})
		# No db.exists / get_value should even fail because unchanged references are skipped.
		with patch.object(masters.frappe, "db", self._clean_db()):
			masters._validate_link_references(doc_same, cfg, policy, prev_doc=prev)

		# Changing to another Inactive record must fail.
		doc_bad_change = _FakeDoc("ITEM-001", {"default_warehouse": "WH-OLD-2", "cf_pref_cust": "CUST-OLD"})
		db_bad = self._clean_db(
			exists_map={("Netryx Warehouse", "WH-OLD-2"): True},
			values_map={("Netryx Warehouse", "WH-OLD-2", "status"): "Inactive"},
		)
		with patch.object(masters.frappe, "db", db_bad):
			with self.assertRaises(frappe.ValidationError):
				masters._validate_link_references(doc_bad_change, cfg, policy, prev_doc=prev)

		# Changing to an Active record must succeed.
		doc_good_change = _FakeDoc("ITEM-001", {"default_warehouse": "WH-ACT", "cf_pref_cust": "CUST-OLD"})
		db_good = self._clean_db(
			exists_map={("Netryx Warehouse", "WH-ACT"): True},
			values_map={("Netryx Warehouse", "WH-ACT", "status"): "Active"},
		)
		with patch.object(masters.frappe, "db", db_good):
			masters._validate_link_references(doc_good_change, cfg, policy, prev_doc=prev)

	# ------------------------------------------------------------------
	# _assert_can_deactivate
	# ------------------------------------------------------------------
	def test_deactivate_blocks_default_warehouse(self):
		db = self._clean_db(values_map={("Netryx Warehouse", "WH-1", "is_default"): 1})
		with patch.object(masters.frappe, "db", db), patch.object(masters.frappe, "get_all", return_value=[]):
			with self.assertRaises(frappe.ValidationError) as ctx:
				masters._assert_can_deactivate("Netryx Warehouse", "WH-1")
			self.assertIn("default warehouse", str(ctx.exception))

	def test_deactivate_blocks_warehouse_used_by_active_item(self):
		db = self._clean_db(
			values_map={
				("Netryx Warehouse", "WH-1", "is_default"): 0,
				("Netryx Item", (("default_warehouse", "WH-1"), ("status", "Active")), "name"): "ITEM-9",
			}
		)
		with patch.object(masters.frappe, "db", db), patch.object(masters.frappe, "get_all", return_value=[]):
			with self.assertRaises(frappe.ValidationError) as ctx:
				masters._assert_can_deactivate("Netryx Warehouse", "WH-1")
			self.assertIn("ITEM-9", str(ctx.exception))

	def test_deactivate_blocks_nonzero_stock_balance_and_allows_zero(self):
		for doctype, name in (("Netryx Item", "ITEM-1"), ("Netryx Warehouse", "WH-1")):
			db_pos = self._clean_db(
				tables={"Netryx Stock Ledger Entry"},
				sql_handler=lambda _q, _p: [(12.5,)],
			)
			with patch.object(masters.frappe, "db", db_pos), patch.object(masters.frappe, "get_all", return_value=[]):
				with self.assertRaises(frappe.ValidationError) as ctx:
					masters._assert_can_deactivate(doctype, name)
				self.assertIn("stock balance", str(ctx.exception))

			db_zero = self._clean_db(
				tables={"Netryx Stock Ledger Entry"},
				sql_handler=lambda _q, _p: [(0.0,)],
			)
			with patch.object(masters.frappe, "db", db_zero), patch.object(masters.frappe, "get_all", return_value=[]):
				masters._assert_can_deactivate(doctype, name)

	def test_deactivate_blocks_draft_stock_transfer_and_adjustment(self):
		# Warehouse in draft Stock Transfer header
		def sql_wh_str(query, _params):
			if "tabNetryx Stock Transfer" in query:
				return [("STR-2026-00001",)]
			return []

		db_wh_str = self._clean_db(tables={"Netryx Stock Transfer"}, sql_handler=sql_wh_str)
		with patch.object(masters.frappe, "db", db_wh_str), patch.object(masters.frappe, "get_all", return_value=[]):
			with self.assertRaises(frappe.ValidationError) as ctx:
				masters._assert_can_deactivate("Netryx Warehouse", "WH-1")
			self.assertIn("STR-2026-00001", str(ctx.exception))

		# Item in draft Stock Transfer child line
		def sql_item_str(query, _params):
			if "tabNetryx Stock Transfer" in query and "tabNetryx Stock Line" in query:
				return [("STR-2026-00002",)]
			return []

		db_item_str = self._clean_db(
			tables={"Netryx Stock Transfer", "Netryx Stock Line"},
			sql_handler=sql_item_str,
		)
		with patch.object(masters.frappe, "db", db_item_str), patch.object(masters.frappe, "get_all", return_value=[]):
			with self.assertRaises(frappe.ValidationError) as ctx:
				masters._assert_can_deactivate("Netryx Item", "ITEM-1")
			self.assertIn("STR-2026-00002", str(ctx.exception))

		# Warehouse in draft Stock Adjustment header
		def sql_wh_sad(query, _params):
			if "tabNetryx Stock Adjustment" in query:
				return [("SAD-2026-00001",)]
			return []

		db_wh_sad = self._clean_db(tables={"Netryx Stock Adjustment"}, sql_handler=sql_wh_sad)
		with patch.object(masters.frappe, "db", db_wh_sad), patch.object(masters.frappe, "get_all", return_value=[]):
			with self.assertRaises(frappe.ValidationError) as ctx:
				masters._assert_can_deactivate("Netryx Warehouse", "WH-1")
			self.assertIn("SAD-2026-00001", str(ctx.exception))

		# Item in draft Stock Adjustment child line
		def sql_item_sad(query, _params):
			if "tabNetryx Stock Adjustment" in query and "tabNetryx Stock Line" in query:
				return [("SAD-2026-00002",)]
			return []

		db_item_sad = self._clean_db(
			tables={"Netryx Stock Adjustment", "Netryx Stock Line"},
			sql_handler=sql_item_sad,
		)
		with patch.object(masters.frappe, "db", db_item_sad), patch.object(masters.frappe, "get_all", return_value=[]):
			with self.assertRaises(frappe.ValidationError) as ctx:
				masters._assert_can_deactivate("Netryx Item", "ITEM-1")
			self.assertIn("SAD-2026-00002", str(ctx.exception))

	def test_deactivate_blocks_active_custom_link_reference(self):
		cf_rows = [{"dt": "Netryx Customer", "fieldname": "cf_supplier_ref", "label": "Vendor"}]
		db = self._clean_db(
			values_map={
				("Netryx Customer", (("cf_supplier_ref", "SUP-1"), ("status", "Active")), "name"): "CUST-77",
			},
			has_column=True,
		)
		with patch.object(masters.frappe, "db", db), patch.object(masters.frappe, "get_all", return_value=cf_rows):
			with self.assertRaises(frappe.ValidationError) as ctx:
				masters._assert_can_deactivate("Netryx Supplier", "SUP-1")
			self.assertIn("CUST-77", str(ctx.exception))
			self.assertIn("Vendor", str(ctx.exception))

		# Missing column or no active reference does not block.
		db_no_col = self._clean_db(has_column=False)
		with patch.object(masters.frappe, "db", db_no_col), patch.object(masters.frappe, "get_all", return_value=cf_rows):
			masters._assert_can_deactivate("Netryx Supplier", "SUP-1")

	def test_save_master_and_set_master_status_enforce_guards(self):
		# save_master rejects inactive link before saving
		doc_item = _FakeDoc("ITEM-1", {"item_code": "IT1", "item_name": "Widget", "status": "Active", "default_warehouse": ""})
		db_link = self._clean_db(
			exists_map={("Netryx Item", "ITEM-1"): True, ("Netryx Warehouse", "WH-DEAD"): True},
			values_map={("Netryx Warehouse", "WH-DEAD", "status"): "Inactive"},
		)
		with (
			patch.object(masters, "require_tenant_admin", return_value={"role_mode": "admin"}),
			patch.object(masters, "_get_active_customization_policy", return_value={"active": False, "overrides": {}, "custom_fields": []}),
			patch.object(masters.frappe, "db", db_link),
			patch.object(masters.frappe, "get_doc", return_value=doc_item),
			patch.object(masters, "record_admin_audit"),
		):
			with self.assertRaises(frappe.ValidationError):
				masters.save_master("item", {"default_warehouse": "WH-DEAD"}, name="ITEM-1")
			self.assertFalse(doc_item.saved)

		# set_master_status blocks Active -> Inactive when _assert_can_deactivate fails
		doc_wh = _FakeDoc("WH-1", {"warehouse_code": "MAIN", "status": "Active", "is_default": 1})
		db_wh = self._clean_db(
			exists_map={("Netryx Warehouse", "WH-1"): True},
			values_map={("Netryx Warehouse", "WH-1", "is_default"): 1},
		)
		with (
			patch.object(masters, "require_tenant_admin", return_value={"role_mode": "admin"}),
			patch.object(masters.frappe, "db", db_wh),
			patch.object(masters.frappe, "get_doc", return_value=doc_wh),
			patch.object(masters.frappe, "get_all", return_value=[]),
			patch.object(masters, "record_admin_audit"),
		):
			with self.assertRaises(frappe.ValidationError):
				masters.set_master_status("warehouse", "WH-1", "Inactive")
			self.assertFalse(doc_wh.saved)

		# set_master_status allows Inactive -> Inactive and Inactive -> Active without calling deactivate check
		doc_inact = _FakeDoc("WH-2", {"warehouse_code": "OLD", "status": "Inactive", "is_default": 0})
		db_inact = self._clean_db(exists_map={("Netryx Warehouse", "WH-2"): True})
		with (
			patch.object(masters, "require_tenant_admin", return_value={"role_mode": "admin"}),
			patch.object(masters.frappe, "db", db_inact),
			patch.object(masters.frappe, "get_doc", return_value=doc_inact),
			patch.object(masters, "_assert_can_deactivate") as mock_guard,
			patch.object(masters, "record_admin_audit"),
		):
			res = masters.set_master_status("warehouse", "WH-2", "Inactive")
			self.assertEqual(res["status"], "Inactive")
			mock_guard.assert_not_called()

	def test_save_master_blocks_status_transition_to_inactive_with_dependency(self):
		doc_wh = _FakeDoc("WH-1", {"warehouse_code": "MAIN", "warehouse_name": "Main", "status": "Active", "is_default": 1})
		db_wh = self._clean_db(
			exists_map={("Netryx Warehouse", "WH-1"): True},
			values_map={("Netryx Warehouse", "WH-1", "is_default"): 1},
		)
		with (
			patch.object(masters, "require_tenant_admin", return_value={"role_mode": "admin"}),
			patch.object(masters, "_get_active_customization_policy", return_value={"active": False, "overrides": {}, "custom_fields": []}),
			patch.object(masters.frappe, "db", db_wh),
			patch.object(masters.frappe, "get_doc", return_value=doc_wh),
			patch.object(masters.frappe, "get_all", return_value=[]),
			patch.object(masters, "record_admin_audit"),
		):
			with self.assertRaises(frappe.ValidationError):
				masters.save_master("warehouse", {"status": "Inactive"}, name="WH-1")
			self.assertFalse(doc_wh.saved)

	# ------------------------------------------------------------------
	# NetryxWarehouse controller
	# ------------------------------------------------------------------
	def test_warehouse_controller_rejects_inactive_default_without_clearing_others(self):
		doc = NetryxWarehouse.__new__(NetryxWarehouse)
		doc.name = "WH-1"
		doc.warehouse_code = "wh-old"
		doc.warehouse_name = "Old Warehouse"
		doc.status = "Inactive"
		doc.is_default = 1
		db = self._clean_db()
		with patch.object(frappe, "db", db), patch.object(frappe, "get_all", return_value=["WH-OTHER"]) as mock_all:
			with self.assertRaises(frappe.ValidationError) as ctx:
				doc.validate()
			self.assertIn("Inactive warehouse", str(ctx.exception))
			mock_all.assert_not_called()
			db.set_value.assert_not_called()

	def test_warehouse_controller_allows_active_default_and_inactive_non_default(self):
		doc_act = NetryxWarehouse.__new__(NetryxWarehouse)
		doc_act.name = "WH-1"
		doc_act.warehouse_code = "wh-main"
		doc_act.warehouse_name = "Main"
		doc_act.status = "Active"
		doc_act.is_default = 1
		db = self._clean_db()
		with patch.object(frappe, "db", db), patch.object(frappe, "get_all", return_value=["WH-OLD"]):
			doc_act.validate()
		db.set_value.assert_called_once_with("Netryx Warehouse", "WH-OLD", "is_default", 0)

		doc_inact = NetryxWarehouse.__new__(NetryxWarehouse)
		doc_inact.name = "WH-2"
		doc_inact.warehouse_code = "wh-old"
		doc_inact.warehouse_name = "Old"
		doc_inact.status = "Inactive"
		doc_inact.is_default = 0
		with patch.object(frappe, "db", self._clean_db()):
			doc_inact.validate()

	# ------------------------------------------------------------------
	# stock_ledger.post_stock_entries
	# ------------------------------------------------------------------
	def _sle_entry(self):
		return {
			"item": "ITEM-1",
			"warehouse": "WH-1",
			"voucher_doctype": "Netryx Stock Adjustment",
			"voucher_name": "SAD-2026-00001",
			"voucher_detail_no": "line-1",
			"qty_delta": 5,
			"valuation_rate": 10,
		}

	def test_stock_ledger_blocks_non_reversal_for_inactive_item_or_warehouse(self):
		db_inact_item = self._clean_db(
			exists_map={
				("Netryx Item", "ITEM-1"): True,
				("Netryx Warehouse", "WH-1"): True,
			},
			values_map={
				("Netryx Item", "ITEM-1", ("is_stock_item", "uom", "status")): {"is_stock_item": 1, "uom": "Nos", "status": "Inactive"},
				("Netryx Warehouse", "WH-1", "status"): "Active",
			},
		)
		with patch.object(stock_ledger.frappe, "db", db_inact_item):
			with self.assertRaises(frappe.ValidationError) as ctx:
				stock_ledger.post_stock_entries([self._sle_entry()], is_reversal=False)
			self.assertIn("Inactive Item", str(ctx.exception))

		db_inact_wh = self._clean_db(
			exists_map={
				("Netryx Item", "ITEM-1"): True,
				("Netryx Warehouse", "WH-1"): True,
			},
			values_map={
				("Netryx Item", "ITEM-1", ("is_stock_item", "uom", "status")): {"is_stock_item": 1, "uom": "Nos", "status": "Active"},
				("Netryx Warehouse", "WH-1", "status"): "Inactive",
			},
		)
		with patch.object(stock_ledger.frappe, "db", db_inact_wh):
			with self.assertRaises(frappe.ValidationError) as ctx:
				stock_ledger.post_stock_entries([self._sle_entry()], is_reversal=False)
			self.assertIn("Inactive Warehouse", str(ctx.exception))

	def test_stock_ledger_allows_reversal_even_when_item_and_warehouse_inactive(self):
		db_inact_both = self._clean_db(
			exists_map={
				("Netryx Item", "ITEM-1"): True,
				("Netryx Warehouse", "WH-1"): True,
			},
			values_map={
				("Netryx Item", "ITEM-1", ("is_stock_item", "uom", "status")): {"is_stock_item": 1, "uom": "Nos", "status": "Inactive"},
				("Netryx Warehouse", "WH-1", "status"): "Inactive",
				("Netryx Item", "ITEM-1", "uom"): "Nos",
			},
			sql_handler=lambda q, _p: [(10.0,)] if "SELECT qty_delta" in q else [],
		)
		fake_sle = _FakeDoc("SLE-REV-001")
		with (
			patch.object(stock_ledger.frappe, "db", db_inact_both),
			patch.object(stock_ledger.frappe, "session", SimpleNamespace(user="Administrator")),
			patch.object(stock_ledger.frappe, "flags", frappe._dict()),
			patch.object(stock_ledger.frappe, "get_doc", return_value=fake_sle),
			patch.object(stock_ledger, "now_datetime", return_value="2026-12-22 10:00:00"),
		):
			entry = self._sle_entry()
			entry["qty_delta"] = -5
			posted = stock_ledger.post_stock_entries([entry], is_reversal=True)
			self.assertEqual(posted, ["SLE-REV-001"])
			self.assertTrue(fake_sle.inserted)


if __name__ == "__main__":
	unittest.main()
