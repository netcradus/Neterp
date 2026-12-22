"""Frappe integration tests for Phase 3 Masters, Immutable Stock Ledger, Transfers & Adjustments.

Run with:
    bench --site netryx.localhost run-tests --skip-before-tests --module netryx.tests.test_phase3_inventory
(requires allow_tests=true temporarily).
"""

from unittest.mock import patch
import uuid

import frappe
from frappe.tests import IntegrationTestCase

from netryx.inventory.stock_ledger import get_stock_balance, post_stock_entries
from netryx.tenant_api.inventory import (
	cancel_stock_adjustment,
	cancel_stock_transfer,
	create_stock_adjustment,
	create_stock_transfer,
	get_stock_balances,
	get_stock_ledger,
)
from netryx.tenant_api.masters import list_masters, save_master
from netryx.workflow_engine import engine


class TestPhase3Inventory(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		# Keep masters.py / inventory.py explicit commits inside IntegrationTestCase rollback.
		commit_patcher = patch("frappe.db.commit", lambda: None)
		commit_patcher.start()
		self.addCleanup(commit_patcher.stop)
		frappe.set_user("Administrator")
		tag = uuid.uuid4().hex[:6].upper()
		self.tag = tag
		self.wh_a = save_master(
			"warehouse",
			{"warehouse_code": f"TWHA-{tag}", "warehouse_name": f"Test WH A {tag}", "is_default": 1},
		)["name"]
		self.wh_b = save_master(
			"warehouse",
			{"warehouse_code": f"TWHB-{tag}", "warehouse_name": f"Test WH B {tag}"},
		)["name"]
		self.item = save_master(
			"item",
			{
				"item_code": f"TSKU-{tag}",
				"item_name": f"Test Widget {tag}",
				"uom": "Nos",
				"is_stock_item": 1,
				"standard_buy_rate": 100,
				"standard_sell_rate": 150,
				"reorder_level": 10,
			},
		)["name"]

	def test_master_crud_and_duplicate_code_prevention(self):
		cust_code = f"TCUST-{self.tag}"
		cust = save_master(
			"customer",
			{"customer_code": cust_code, "customer_name": "Acme Ltd", "credit_limit": 5000},
		)
		self.assertEqual(cust["customer_code"], cust_code)
		with self.assertRaises(frappe.ValidationError):
			save_master(
				"customer",
				{"customer_code": cust_code.lower(), "customer_name": "Duplicate Acme"},
			)

		sup_code = f"TSUP-{self.tag}"
		sup = save_master(
			"supplier",
			{"supplier_code": sup_code, "supplier_name": "Supply Co", "lead_time_days": 5},
		)
		self.assertEqual(sup["supplier_code"], sup_code)
		self.assertGreaterEqual(list_masters("supplier", search=sup_code)["total"], 1)

	def test_stock_ledger_immutability_and_duplicate_guard(self):
		adj = create_stock_adjustment(
			warehouse=self.wh_a,
			adjustment_type="Opening",
			direction="Increase",
			reason="Initial load",
			items=[{"item": self.item, "qty": 50, "valuation_rate": 100}],
			submit=1,
		)
		sle_name = frappe.get_all(
			"Netryx Stock Ledger Entry",
			filters={"item": self.item, "warehouse": self.wh_a},
			pluck="name",
			limit=1,
		)[0]
		sle = frappe.get_doc("Netryx Stock Ledger Entry", sle_name)
		sle.qty_delta = 999
		with self.assertRaises(frappe.PermissionError):
			sle.save(ignore_permissions=True)
		with self.assertRaises(frappe.PermissionError):
			sle.delete(ignore_permissions=True)

		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc({
				"doctype": "Netryx Stock Ledger Entry",
				"posting_datetime": frappe.utils.now_datetime(),
				"item": self.item,
				"warehouse": self.wh_a,
				"voucher_doctype": "Netryx Stock Adjustment",
				"voucher_name": adj["name"],
				"qty_delta": 10,
				"balance_qty_after": 60,
			}).insert(ignore_permissions=True)

	def test_transfer_adjustment_cancellation_and_oversell_prevention(self):
		adj = create_stock_adjustment(
			warehouse=self.wh_a,
			adjustment_type="Opening",
			direction="Increase",
			reason="Opening stock",
			items=[{"item": self.item, "qty": 100, "valuation_rate": 50}],
			submit=1,
		)
		self.assertEqual(get_stock_balance(self.item, self.wh_a), 100.0)

		with self.assertRaises(frappe.ValidationError):
			create_stock_transfer(
				from_warehouse=self.wh_a,
				to_warehouse=self.wh_a,
				items=[{"item": self.item, "qty": 10}],
				submit=1,
			)

		with self.assertRaises(frappe.ValidationError):
			create_stock_transfer(
				from_warehouse=self.wh_a,
				to_warehouse=self.wh_b,
				items=[{"item": self.item, "qty": 150}],
				submit=1,
			)

		tr = create_stock_transfer(
			from_warehouse=self.wh_a,
			to_warehouse=self.wh_b,
			items=[{"item": self.item, "qty": 35}],
			submit=1,
		)
		self.assertEqual(get_stock_balance(self.item, self.wh_a), 65.0)
		self.assertEqual(get_stock_balance(self.item, self.wh_b), 35.0)

		# Cancelling opening adjustment while 35 units moved out would go negative -> blocked
		with self.assertRaises(frappe.ValidationError):
			cancel_stock_adjustment(adj["name"])

		cancel_stock_transfer(tr["name"])
		self.assertEqual(get_stock_balance(self.item, self.wh_a), 100.0)
		self.assertEqual(get_stock_balance(self.item, self.wh_b), 0.0)

		# Ledger retains all movements + reversals immutably
		ledger = get_stock_ledger(item=self.item)
		self.assertEqual(ledger["total"], 5)
		bal = get_stock_balances(item=self.item)
		self.assertEqual(bal["total_skus"], 1)

	def test_duplicate_stock_posting_blocked(self):
		adj = create_stock_adjustment(
			warehouse=self.wh_a,
			adjustment_type="Opening",
			direction="Increase",
			reason="Dup guard test",
			items=[{"item": self.item, "qty": 5, "valuation_rate": 10}],
			submit=1,
		)
		entry = [{
			"item": self.item,
			"warehouse": self.wh_a,
			"voucher_doctype": "Netryx Stock Adjustment",
			"voucher_name": adj["name"],
			"voucher_detail_no": "line-dup-1",
			"qty_delta": 10,
			"valuation_rate": 50,
		}]
		post_stock_entries(entry)
		with self.assertRaises(frappe.DuplicateEntryError):
			post_stock_entries(entry)

	def test_workflow_registry_includes_phase3_doctypes(self):
		allowed = engine.allowed_workflow_doctypes()
		for dt in (
			"Netryx Customer",
			"Netryx Supplier",
			"Netryx Item",
			"Netryx Warehouse",
			"Netryx Stock Transfer",
			"Netryx Stock Adjustment",
		):
			self.assertIn(dt, allowed)
