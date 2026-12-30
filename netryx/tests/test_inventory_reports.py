"""Site-independent unit tests for Phase 4A SQL-bounded ERP Inventory Reports."""

import ast
import pathlib
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import frappe

from netryx.tenant_api import reports


def _throw(message, exc_type=frappe.ValidationError):
	raise exc_type(message)


def _fake_flt(val, precision=None):
	num = float(val or 0)
	return round(num, precision) if precision is not None else num


class _AttrDict(dict):
	def __getattr__(self, key):
		return self.get(key)


class TestInventoryReports(unittest.TestCase):
	def _patch_frappe_db(self, *, tables=None, get_all_handler=None, sql_handler=None):
		existing = set(tables or [])
		fake_db = SimpleNamespace(
			table_exists=lambda dt: dt in existing,
			sql=sql_handler or (lambda *_args, **_kwargs: []),
		)
		return patch.dict(
			frappe.__dict__,
			{
				"db": fake_db,
				"get_all": get_all_handler or (lambda *_args, **_kwargs: []),
				"throw": _throw,
			},
		)

	def _patch_site_helpers(self):
		return patch.multiple(reports, flt=_fake_flt, _=lambda msg: msg)

	def test_date_and_range_validation(self):
		self.assertEqual(reports._validate_date_range(None, ""), (None, None))
		self.assertEqual(reports._validate_date_range("2026-12-01", "2026-12-31"), ("2026-12-01", "2026-12-31"))
		self.assertEqual(reports._next_day_start("2026-12-22"), "2026-12-23 00:00:00")
		self.assertEqual(reports._next_day_start("2026-12-31"), "2027-01-01 00:00:00")
		self.assertEqual(reports._next_day_start("2024-02-29"), "2024-03-01 00:00:00")
		for bad in (
			("2026-13-01", None),
			("2026-02-30", None),
			("01-12-2026", None),
			(12345, None),
			("2026-12-20", "2026-12-10"),
		):
			with self.subTest(bad=bad), self.assertRaises(ValueError):
				reports._validate_date_range(*bad)

	def test_text_filter_and_pagination_validation(self):
		self.assertIsNone(reports._validate_text_filter("   ", "Item"))
		self.assertEqual(reports._validate_text_filter(" WH-01 ", "Warehouse"), "WH-01")
		with self.assertRaises(ValueError):
			reports._validate_text_filter(object(), "Search")
		with self.assertRaises(ValueError):
			reports._validate_text_filter("x" * 121, "Search")

		self.assertEqual(reports._validate_pagination(None, ""), (50, 0))
		self.assertEqual(reports._validate_pagination("25", "50"), (25, 50))
		for limit, offset in ((True, 0), (0, 0), (201, 0), (10, -1), (10, 1_000_001), ("abc", 0)):
			with self.subTest(limit=limit, offset=offset), self.assertRaises(ValueError):
				reports._validate_pagination(limit, offset)

	def test_stock_balances_uses_sql_totals_and_bounded_limit_offset(self):
		sql_calls = []

		def fake_sql(query, params=(), as_dict=False):
			self.assertTrue(as_dict)
			sql_calls.append((query, params))
			if "COUNT(*) AS total_rows" in query:
				return [{"total_rows": 2, "total_skus": 2, "total_value": 310.5, "low_stock_count": 1}]
			return [
				{
					"item": "ITEM-00001",
					"item_code": "SKU-1",
					"item_name": "=Formula Item",
					"warehouse": "WH-00001",
					"warehouse_code": "MAIN",
					"warehouse_name": "Main WH",
					"uom": "Nos",
					"qty_on_hand": 10.0,
					"stock_value": 250.5,
					"reorder_level": 5.0,
					"last_movement": "2026-12-20 10:15:00",
				},
				{
					"item": "ITEM-00002",
					"item_code": "SKU-2",
					"item_name": "Bolts",
					"warehouse": "WH-00001",
					"warehouse_code": "MAIN",
					"warehouse_name": "Main WH",
					"uom": "Box",
					"qty_on_hand": 3.0,
					"stock_value": 60.0,
					"reorder_level": 10.0,
					"last_movement": "2026-12-21 09:00:00",
				},
			]

		tables = ("Netryx Stock Ledger Entry", "Netryx Item", "Netryx Warehouse")
		with (
			patch.object(reports, "require_tenant_admin", return_value={"user": "ta@test.local"}),
			self._patch_site_helpers(),
			self._patch_frappe_db(tables=tables, sql_handler=fake_sql),
		):
			rep = reports.run_report("stock_balances", warehouse="WH-00001", search="SKU", limit=50, offset=0)

		self.assertEqual(len(sql_calls), 2)
		self.assertIn("LIMIT %s OFFSET %s", sql_calls[1][0])
		self.assertEqual(sql_calls[1][1][-2:], (51, 0))
		self.assertIn("sle.warehouse = %s", sql_calls[0][0])
		self.assertIn("ROUND(COALESCE(SUM(sle.qty_delta), 0), 6)", sql_calls[0][0])
		self.assertTrue(rep["available"])
		self.assertEqual(rep["csv_scope"], "complete")
		self.assertTrue(rep["csv_is_complete"])
		self.assertFalse(rep["is_truncated"])
		self.assertEqual(
			rep["pagination"],
			{
				"limit": 50,
				"offset": 0,
				"returned": 2,
				"total": 2,
				"has_more": False,
				"strategy": "sql_limit_offset",
				"is_complete": True,
				"truncated": False,
			},
		)
		self.assertEqual(rep["summary"]["total_value"], 310.5)
		self.assertEqual(rep["rows"][0]["stock_status"], "Healthy")
		self.assertEqual(rep["rows"][1]["stock_status"], "Low Stock")
		self.assertIn("'=Formula Item", rep["csv"])

	def test_stock_balances_truncation_metadata_and_page_csv(self):
		sql_calls = []

		def fake_sql(query, params=(), as_dict=False):
			sql_calls.append((query, params))
			if "COUNT(*) AS total_rows" in query:
				return [{"total_rows": 3, "total_skus": 3, "total_value": 60.0, "low_stock_count": 2}]
			_limit_plus_1, offset = params[-2], params[-1]
			if offset == 0:
				return [
					{"item": "ITEM-1", "item_code": "SKU-1", "item_name": "One", "warehouse": "WH-1", "warehouse_code": "MAIN", "warehouse_name": "Main", "uom": "Nos", "qty_on_hand": 1.0, "stock_value": 10.0, "reorder_level": 2.0, "last_movement": "2026-12-20 10:00:00"},
					{"item": "ITEM-2", "item_code": "SKU-2", "item_name": "Two", "warehouse": "WH-1", "warehouse_code": "MAIN", "warehouse_name": "Main", "uom": "Nos", "qty_on_hand": 2.0, "stock_value": 20.0, "reorder_level": 2.0, "last_movement": "2026-12-20 10:00:00"},
					{"item": "ITEM-3", "item_code": "SKU-3", "item_name": "Three", "warehouse": "WH-1", "warehouse_code": "MAIN", "warehouse_name": "Main", "uom": "Nos", "qty_on_hand": 3.0, "stock_value": 30.0, "reorder_level": 2.0, "last_movement": "2026-12-20 10:00:00"},
				]
			return [
				{"item": "ITEM-3", "item_code": "SKU-3", "item_name": "Three", "warehouse": "WH-1", "warehouse_code": "MAIN", "warehouse_name": "Main", "uom": "Nos", "qty_on_hand": 3.0, "stock_value": 30.0, "reorder_level": 2.0, "last_movement": "2026-12-20 10:00:00"},
			]

		tables = ("Netryx Stock Ledger Entry", "Netryx Item", "Netryx Warehouse")
		with (
			patch.object(reports, "require_tenant_admin", return_value={"user": "ta@test.local"}),
			self._patch_site_helpers(),
			self._patch_frappe_db(tables=tables, sql_handler=fake_sql),
		):
			page1 = reports.run_report("stock_balances", limit=2, offset=0)
			page2 = reports.run_report("stock_balances", limit=2, offset=2)

		self.assertEqual(page1["csv_scope"], "page")
		self.assertFalse(page1["csv_is_complete"])
		self.assertTrue(page1["is_truncated"])
		self.assertTrue(page1["pagination"]["has_more"])
		self.assertEqual(page1["pagination"]["total"], 3)
		self.assertEqual(page1["summary"]["total_value"], 60.0)
		self.assertEqual([r["item_code"] for r in page1["rows"]], ["SKU-1", "SKU-2"])
		self.assertNotIn("SKU-3", page1["csv"])

		# Subsequent page is still marked non-complete because offset > 0.
		self.assertEqual(page2["csv_scope"], "page")
		self.assertFalse(page2["csv_is_complete"])
		self.assertTrue(page2["is_truncated"])
		self.assertFalse(page2["pagination"]["has_more"])
		self.assertEqual([r["item_code"] for r in page2["rows"]], ["SKU-3"])
		self.assertIn("SKU-3", page2["csv"])

	def test_low_stock_uses_bounded_union_sql_and_filters_inactive_non_stock(self):
		sql_calls = []

		def fake_sql(query, params=(), as_dict=False):
			sql_calls.append((query, params))
			if "COUNT(*) AS low_stock_rows" in query:
				return [{"low_stock_rows": 2, "affected_skus": 2, "total_shortage_qty": 18.0}]
			return [
				{
					"item": "ITEM-00003",
					"item_code": "SKU-3",
					"item_name": "Gloves",
					"warehouse_code": "MAIN",
					"uom": "Pair",
					"qty_on_hand": 0.0,
					"reorder_level": 12.0,
					"shortage_qty": 12.0,
					"last_movement": None,
				},
				{
					"item": "ITEM-00001",
					"item_code": "SKU-1",
					"item_name": "Wrench",
					"warehouse_code": "MAIN",
					"uom": "Nos",
					"qty_on_hand": 4.0,
					"reorder_level": 10.0,
					"shortage_qty": 6.0,
					"last_movement": "2026-12-20 08:00:00",
				},
			]

		tables = ("Netryx Stock Ledger Entry", "Netryx Item", "Netryx Warehouse")
		with (
			patch.object(reports, "require_tenant_admin", return_value={"user": "ta@test.local"}),
			self._patch_site_helpers(),
			self._patch_frappe_db(tables=tables, sql_handler=fake_sql),
		):
			rep = reports.run_report("low_stock_items", warehouse="WH-00001", limit=1, offset=0)

		self.assertEqual(len(sql_calls), 2)
		union_sql, union_params = sql_calls[1]
		self.assertIn("INNER JOIN `tabNetryx Item` it ON it.name = sle.item", union_sql)
		self.assertIn("it.status = 'Active'", union_sql)
		self.assertIn("it.is_stock_item = 1", union_sql)
		self.assertIn("UNION ALL", union_sql)
		self.assertIn("NOT EXISTS (SELECT 1 FROM `tabNetryx Stock Ledger Entry` sle2", union_sql)
		self.assertIn("it.default_warehouse = %s", union_sql)
		self.assertIn("sle2.warehouse = %s", union_sql)
		self.assertIn("LIMIT %s OFFSET %s", union_sql)
		self.assertEqual(union_params, ("WH-00001", "WH-00001", "WH-00001", 2, 0))
		self.assertEqual(rep["csv_scope"], "page")
		self.assertFalse(rep["csv_is_complete"])
		self.assertTrue(rep["is_truncated"])
		self.assertEqual([r["item_code"] for r in rep["rows"]], ["SKU-3"])
		self.assertEqual(rep["summary"]["low_stock_rows"], 2)
		self.assertEqual(rep["summary"]["total_shortage_qty"], 18.0)

	def test_stock_ledger_filters_pagination_and_reversals(self):
		captured_kwargs = {}
		captured_lookup_filters = {}
		raw_entries = [
			_AttrDict(
				name="SLE-2",
				posting_datetime="2026-12-22 23:59:59.500000",
				item="ITEM-00001",
				warehouse="WH-00001",
				uom="Nos",
				voucher_doctype="Netryx Stock Adjustment",
				voucher_name="SAD-2026-00001",
				qty_delta=-2.0,
				balance_qty_after=8.0,
				valuation_rate=25.0,
				stock_value_delta=-50.0,
				is_reversal=1,
				reversal_of="SLE-1",
				posted_by="ta@test.local",
				remarks="Reversal entry",
			),
			_AttrDict(
				name="SLE-1",
				posting_datetime="2026-12-21 09:00:00",
				item="ITEM-00001",
				warehouse="WH-00001",
				uom="Nos",
				voucher_doctype="Netryx Stock Adjustment",
				voucher_name="SAD-2026-00001",
				qty_delta=10.0,
				balance_qty_after=10.0,
				valuation_rate=25.0,
				stock_value_delta=250.0,
				is_reversal=0,
				reversal_of=None,
				posted_by="ta@test.local",
				remarks="Opening",
			),
		]

		def fake_get_all(doctype, **kwargs):
			if doctype == "Netryx Stock Ledger Entry":
				captured_kwargs.update(kwargs)
				return raw_entries
			if doctype == "Netryx Item":
				captured_lookup_filters["item"] = kwargs.get("filters")
				return [_AttrDict(name="ITEM-00001", item_code="SKU-1")]
			if doctype == "Netryx Warehouse":
				captured_lookup_filters["warehouse"] = kwargs.get("filters")
				return [_AttrDict(name="WH-00001", warehouse_code="MAIN")]
			return []

		tables = ("Netryx Stock Ledger Entry", "Netryx Item", "Netryx Warehouse")
		with (
			patch.object(reports, "require_tenant_admin", return_value={"user": "ta@test.local"}),
			self._patch_site_helpers(),
			self._patch_frappe_db(tables=tables, get_all_handler=fake_get_all),
		):
			rep = reports.run_report(
				"stock_ledger",
				from_date="2026-12-20",
				to_date="2026-12-22",
				item="ITEM-00001",
				warehouse="WH-00001",
				search="SAD-2026",
				limit=1,
				offset=0,
			)

		self.assertIn(["posting_datetime", ">=", "2026-12-20 00:00:00"], captured_kwargs["filters"])
		self.assertIn(["posting_datetime", "<", "2026-12-23 00:00:00"], captured_kwargs["filters"])
		self.assertIn(["item", "=", "ITEM-00001"], captured_kwargs["filters"])
		self.assertIn(["warehouse", "=", "WH-00001"], captured_kwargs["filters"])
		self.assertEqual(captured_lookup_filters["item"], {"name": ["in", ["ITEM-00001"]]})
		self.assertEqual(captured_lookup_filters["warehouse"], {"name": ["in", ["WH-00001"]]})
		self.assertEqual(captured_kwargs["limit_page_length"], 2)
		self.assertTrue(captured_kwargs["or_filters"])
		self.assertEqual(rep["csv_scope"], "page")
		self.assertFalse(rep["csv_is_complete"])
		self.assertTrue(rep["is_truncated"])
		self.assertEqual(rep["pagination"]["strategy"], "sql_limit_offset")
		self.assertEqual(len(rep["rows"]), 1)
		self.assertEqual(rep["rows"][0]["item_code"], "SKU-1")
		self.assertEqual(rep["rows"][0]["warehouse_code"], "MAIN")
		self.assertEqual(rep["rows"][0]["is_reversal"], "Yes")
		self.assertEqual(rep["summary"]["reversals"], 1)
		self.assertEqual(rep["summary"]["outward_qty"], 2.0)

	def test_unavailable_tables_and_permission_enforcement(self):
		with (
			patch.object(reports, "require_tenant_admin", return_value={"user": "ta@test.local"}),
			self._patch_frappe_db(tables=()),
		):
			for rtype in reports.INVENTORY_REPORT_TYPES:
				rep = reports.run_report(rtype)
				self.assertFalse(rep["available"])
				self.assertEqual(rep["rows"], [])

		def fail_sql(*_args, **_kwargs):
			raise AssertionError("SQL must not run when unauthorized")

		with (
			patch.object(reports, "require_tenant_admin", side_effect=frappe.PermissionError("Denied")),
			self._patch_frappe_db(
				tables=("Netryx Stock Ledger Entry", "Netryx Item", "Netryx Warehouse"),
				sql_handler=fail_sql,
			),
		):
			with self.assertRaises(frappe.PermissionError):
				reports.run_report("stock_balances")
			with self.assertRaises(frappe.PermissionError):
				reports.get_reports_overview()

	def test_overview_uses_summary_only_queries_and_preserves_catalogs(self):
		sql_calls = []

		def fake_sql(query, params=(), as_dict=False):
			sql_calls.append((query, params))
			if "COUNT(*) AS total_rows" in query:
				return [{"total_rows": 5, "total_skus": 4, "total_value": 100.0, "low_stock_count": 1}]
			if "COUNT(*) AS low_stock_rows" in query:
				return [{"low_stock_rows": 1, "affected_skus": 1, "total_shortage_qty": 3.0}]
			raise AssertionError("Overview must not execute LIMIT/OFFSET page queries for balances/low stock")

		stub_admin = {"columns": [], "rows": [], "summary": {}}
		tables = ("Netryx Stock Ledger Entry", "Netryx Item", "Netryx Warehouse")
		with (
			patch.object(reports, "require_tenant_admin", return_value={"user": "ta@test.local"}),
			patch.object(reports, "_report_user_directory", return_value=stub_admin),
			patch.object(reports, "_report_app_usage", return_value=stub_admin),
			patch.object(reports, "_report_workflow_approvals", return_value=stub_admin),
			patch.object(reports, "_report_subscription_storage", return_value=stub_admin),
			self._patch_site_helpers(),
			self._patch_frappe_db(tables=tables, sql_handler=fake_sql),
		):
			overview = reports.get_reports_overview()

		self.assertEqual(len(sql_calls), 2)
		self.assertEqual(len(overview["catalog"]), 4)
		self.assertEqual(len(overview["inventory_catalog"]), 3)
		self.assertEqual(
			[c["id"] for c in overview["inventory_catalog"]],
			["stock_balances", "low_stock_items", "stock_ledger"],
		)

	def test_run_report_rejects_invalid_date_range_and_pagination(self):
		with (
			patch.object(reports, "require_tenant_admin", return_value={"user": "ta@test.local"}),
			self._patch_site_helpers(),
			self._patch_frappe_db(tables=()),
		):
			with self.assertRaises(frappe.ValidationError):
				reports.run_report("stock_ledger", from_date="2026-12-30", to_date="2026-12-01")
			with self.assertRaises(frappe.ValidationError):
				reports.run_report("stock_ledger", limit=500)
			with self.assertRaises(frappe.ValidationError):
				reports.run_report("stock_balances", offset=1_000_001)

	def test_csv_metadata_rules_for_page_and_complete_results(self):
		cases = (
			(
				"first_page_has_more_without_truncated",
				{"offset": 0, "has_more": True, "truncated": False},
				("page", False, False),
			),
			(
				"final_page_nonzero_offset_no_more",
				{"offset": 50, "has_more": False, "truncated": False},
				("page", False, False),
			),
			(
				"first_and_only_page_complete",
				{"offset": 0, "has_more": False, "truncated": False},
				("complete", True, False),
			),
			(
				"truncated_result",
				{"offset": 0, "has_more": False, "truncated": True},
				("page", False, True),
			),
		)
		for name, pagination, expected in cases:
			with self.subTest(case=name):
				self.assertEqual(reports._resolve_csv_metadata("stock_ledger", pagination), expected)
				stub_result = {
					"columns": [{"key": "item_code", "label": "Item Code"}],
					"rows": [{"item_code": "SKU-1"}],
					"available": True,
					"pagination": pagination,
					"summary": {},
				}
				with (
					patch.object(reports, "require_tenant_admin", return_value={"user": "ta@test.local"}),
					patch.object(reports, "_report_stock_ledger", return_value=stub_result),
					self._patch_site_helpers(),
				):
					rep = reports.run_report("stock_ledger", offset=pagination["offset"])
				self.assertEqual(
					(rep["csv_scope"], rep["csv_is_complete"], rep["is_truncated"]),
					expected,
				)

	def test_reports_module_is_strictly_read_only(self):
		source_path = pathlib.Path(reports.__file__)
		source = source_path.read_text(encoding="utf-8")
		tree = ast.parse(source)
		forbidden_calls = {
			"insert",
			"save",
			"submit",
			"cancel",
			"delete",
			"commit",
			"post_stock_entries",
			"reverse_stock_entries",
		}
		found = set()
		for node in ast.walk(tree):
			if isinstance(node, ast.Call):
				if isinstance(node.func, ast.Attribute) and node.func.attr in forbidden_calls:
					found.add(node.func.attr)
				elif isinstance(node.func, ast.Name) and node.func.id in forbidden_calls:
					found.add(node.func.id)
		self.assertEqual(found, set())
		for sql_kw in ("INSERT INTO", "UPDATE ", "DELETE FROM", "DROP TABLE", "ALTER TABLE", "TRUNCATE "):
			self.assertNotIn(sql_kw, source.upper())


if __name__ == "__main__":
	unittest.main()
