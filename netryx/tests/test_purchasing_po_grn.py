"""Site-independent unit tests for Netryx Purchasing Batch 1 (PO, GRN, Stock Ledger, Security)."""

from __future__ import annotations

import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx.netryx.doctype.netryx_purchase_order.netryx_purchase_order import (
	NetryxPurchaseOrder,
	compute_purchase_line_totals,
)
from netryx.netryx.doctype.netryx_purchase_receipt.netryx_purchase_receipt import (
	NetryxPurchaseReceipt,
)
from netryx.tenant_api import guards, purchasing


def _throw(message, exc_type=frappe.ValidationError, **_kwargs):
	raise exc_type(message)


def _make_po(**overrides):
	doc = NetryxPurchaseOrder.__new__(NetryxPurchaseOrder)
	defaults = {
		"name": "PO-2026-00001",
		"doctype": "Netryx Purchase Order",
		"company": "COMP-00001",
		"branch": "BR-00001",
		"supplier": "SUP-00001",
		"warehouse": "WH-00001",
		"price_list": None,
		"currency": "INR",
		"order_date": "2026-12-29",
		"expected_delivery_date": "2027-01-05",
		"status": "Draft",
		"remarks": "",
		"items": [
			frappe._dict(item="ITM-00001", qty=10, unit_rate=100, tax_rule="TAX-00001", line_note=""),
		],
		"__islocal": 1,
	}
	defaults.update(overrides)
	doc.__dict__.update(defaults)
	doc.is_new = lambda: bool(defaults.get("__islocal"))
	doc.get_doc_before_save = lambda: None
	return doc


def _make_pr(**overrides):
	doc = NetryxPurchaseReceipt.__new__(NetryxPurchaseReceipt)
	defaults = {
		"name": "PR-2026-00001",
		"doctype": "Netryx Purchase Receipt",
		"purchase_order": "PO-2026-00001",
		"warehouse": "WH-00001",
		"posting_date": "2026-12-29",
		"status": "Draft",
		"remarks": "",
		"items": [
			frappe._dict(source_line_ref="PL-1", qty=4, line_note=""),
		],
		"__islocal": 1,
	}
	defaults.update(overrides)
	doc.__dict__.update(defaults)
	doc.is_new = lambda: bool(defaults.get("__islocal"))
	doc.get_doc_before_save = lambda: None
	return doc


class TestPurchasingBatch1(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls._patches = [
			patch("frappe.throw", side_effect=_throw),
			patch("netryx.tenant_api.purchasing._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.guards._", side_effect=lambda m, *a, **k: m),
			patch("netryx.netryx.doctype.netryx_purchase_order.netryx_purchase_order._", side_effect=lambda m, *a, **k: m),
			patch("netryx.netryx.doctype.netryx_purchase_receipt.netryx_purchase_receipt._", side_effect=lambda m, *a, **k: m),
		]
		for p in cls._patches:
			p.start()
			cls.addClassCleanup(p.stop)

	def _master_getter(self, overrides=None):
		base = {
			("Netryx Company", "COMP-00001"): {"status": "Active", "default_currency": "INR"},
			("Netryx Branch", "BR-00001"): {"status": "Active", "company": "COMP-00001"},
			("Netryx Supplier", "SUP-00001"): {"status": "Active", "supplier_name": "Acme Supply"},
			("Netryx Warehouse", "WH-00001"): {"status": "Active"},
			("Netryx Price List", "PL-BUY"): {"is_active": 1, "classification": "Buying", "currency": "INR"},
			("Netryx Price List", "PL-SELL"): {"is_active": 1, "classification": "Selling", "currency": "INR"},
			("Netryx Item", "ITM-00001"): {"status": "Active", "item_code": "LAP-01", "item_name": "Laptop", "uom": "Each", "is_stock_item": 1},
			("Netryx Item", "ITM-KG"): {"status": "Active", "item_code": "SUG-01", "item_name": "Sugar", "uom": "Kilogram", "is_stock_item": 1},
			("Netryx Item", "ITM-SVC"): {"status": "Active", "item_code": "SVC-01", "item_name": "Service", "uom": "Each", "is_stock_item": 0},
			("Netryx Tax Rule", "TAX-00001"): {"is_active": 1, "tax_code": "GST18", "tax_rate": 18.0, "effective_from": "2026-01-01", "effective_to": "2027-12-31"},
			("Netryx Tax Rule", "TAX-EXP"): {"is_active": 1, "tax_code": "OLD", "tax_rate": 5.0, "effective_from": "2020-01-01", "effective_to": "2020-12-31"},
		}
		if overrides:
			base.update(overrides)

		def get_value(dt, name, fields=None, as_dict=False):
			row = base.get((dt, name))
			if row is None:
				return None
			if isinstance(fields, str):
				return row.get(fields)
			return frappe._dict(row) if as_dict else tuple(row.get(f) for f in (fields or []))

		return SimpleNamespace(get_value=get_value, exists=lambda dt, nm: (dt, nm) in base, table_exists=lambda _t: False)

	def test_compute_purchase_line_totals_decimal_accuracy(self):
		sub, tax, tot = compute_purchase_line_totals(Decimal("10"), Decimal("100.50"), Decimal("18"), 2)
		self.assertEqual((sub, tax, tot), (Decimal("1005.00"), Decimal("180.90"), Decimal("1185.90")))
		sub0, tax0, tot0 = compute_purchase_line_totals(Decimal("3"), Decimal("1000"), Decimal("10"), 0)
		self.assertEqual((sub0, tax0, tot0), (Decimal("3000"), Decimal("300"), Decimal("3300")))

	def test_po_validate_computes_server_totals_and_uom_precision(self):
		po = _make_po()
		with (
			patch.object(frappe, "db", self._master_getter()),
			patch("netryx.netryx.doctype.netryx_purchase_order.netryx_purchase_order.load_uom_precision_overrides", return_value={}),
		):
			po.validate()
		self.assertEqual(po.subtotal, 1000.0)
		self.assertEqual(po.tax_total, 180.0)
		self.assertEqual(po.grand_total, 1180.0)
		self.assertEqual(po.total_qty, 10)
		self.assertEqual(po.supplier_name, "Acme Supply")

		# Fractional qty for whole-number UOM rejected
		bad_po = _make_po(items=[frappe._dict(item="ITM-00001", qty=10.5, unit_rate=100, tax_rule=None, line_note="")])
		with (
			patch.object(frappe, "db", self._master_getter()),
			patch("netryx.netryx.doctype.netryx_purchase_order.netryx_purchase_order.load_uom_precision_overrides", return_value={}),
		):
			with self.assertRaises(frappe.ValidationError):
				bad_po.validate()

		# Fractional qty for KG accepted
		kg_po = _make_po(items=[frappe._dict(item="ITM-KG", qty=1.25, unit_rate=40, tax_rule=None, line_note="")])
		with (
			patch.object(frappe, "db", self._master_getter()),
			patch("netryx.netryx.doctype.netryx_purchase_order.netryx_purchase_order.load_uom_precision_overrides", return_value={}),
		):
			kg_po.validate()
		self.assertEqual(kg_po.grand_total, 50.0)

	def test_po_rejects_inactive_masters_wrong_branch_selling_pl_and_expired_tax(self):
		cases = [
			(_make_po(company="COMP-00001"), {("Netryx Company", "COMP-00001"): {"status": "Inactive", "default_currency": "INR"}}),
			(_make_po(branch="BR-00001"), {("Netryx Branch", "BR-00001"): {"status": "Active", "company": "COMP-OTHER"}}),
			(_make_po(supplier="SUP-00001"), {("Netryx Supplier", "SUP-00001"): {"status": "On Hold", "supplier_name": "Hold"}}),
			(_make_po(warehouse="WH-00001"), {("Netryx Warehouse", "WH-00001"): {"status": "Inactive"}}),
			(_make_po(price_list="PL-SELL"), None),
			(_make_po(items=[frappe._dict(item="ITM-00001", qty=1, unit_rate=10, tax_rule="TAX-EXP", line_note="")]), None),
			(_make_po(expected_delivery_date="2026-12-01"), None),
			(_make_po(items=[frappe._dict(item="ITM-00001", qty=1, unit_rate=-5, tax_rule=None, line_note="")]), None),
		]
		for po, ov in cases:
			with self.subTest(po_company=po.company, pl=po.price_list, exp=po.expected_delivery_date):
				with (
					patch.object(frappe, "db", self._master_getter(ov)),
					patch("netryx.netryx.doctype.netryx_purchase_order.netryx_purchase_order.load_uom_precision_overrides", return_value={}),
				):
					with self.assertRaises(frappe.ValidationError):
						po.validate()

	def test_pr_validate_blocks_over_receipt_duplicates_and_non_stock_items(self):
		po_meta = {
			"company": "COMP-00001", "branch": "BR-00001", "supplier": "SUP-00001",
			"supplier_name": "Acme Supply", "warehouse": "WH-00001", "currency": "INR",
			"status": "Partially Received",
		}
		po_lines = {
			"PL-1": {
				"name": "PL-1", "item": "ITM-00001", "item_code": "LAP-01", "item_name": "Laptop",
				"uom": "Each", "qty": 10, "received_qty": 6, "unit_rate": 100,
				"tax_rule": "TAX-00001", "tax_code": "GST18", "tax_rate": 18.0,
			},
			"PL-SVC": {
				"name": "PL-SVC", "item": "ITM-SVC", "item_code": "SVC-01", "item_name": "Service",
				"uom": "Each", "qty": 1, "received_qty": 0, "unit_rate": 500,
				"tax_rule": None, "tax_code": "", "tax_rate": 0.0,
			},
		}

		# Valid remaining receipt of 4
		pr_ok = _make_pr(items=[frappe._dict(source_line_ref="PL-1", qty=4, line_note="")])
		with (
			patch.object(frappe, "db", self._master_getter()),
			patch("netryx.netryx.doctype.netryx_purchase_receipt.netryx_purchase_receipt._lock_po_and_lines", return_value=(po_meta, po_lines)),
			patch("netryx.netryx.doctype.netryx_purchase_receipt.netryx_purchase_receipt.load_uom_precision_overrides", return_value={}),
		):
			pr_ok.validate()
		self.assertEqual(pr_ok.subtotal, 400.0)
		self.assertEqual(pr_ok.tax_total, 72.0)
		self.assertEqual(pr_ok.grand_total, 472.0)

		# Over-receipt of 5 when only 4 remain -> blocked
		pr_over = _make_pr(items=[frappe._dict(source_line_ref="PL-1", qty=5, line_note="")])
		with (
			patch.object(frappe, "db", self._master_getter()),
			patch("netryx.netryx.doctype.netryx_purchase_receipt.netryx_purchase_receipt._lock_po_and_lines", return_value=(po_meta, po_lines)),
			patch("netryx.netryx.doctype.netryx_purchase_receipt.netryx_purchase_receipt.load_uom_precision_overrides", return_value={}),
		):
			with self.assertRaises(frappe.ValidationError):
				pr_over.validate()

		# Duplicate source_line_ref in same GRN -> blocked
		pr_dup = _make_pr(items=[
			frappe._dict(source_line_ref="PL-1", qty=1, line_note=""),
			frappe._dict(source_line_ref="PL-1", qty=1, line_note=""),
		])
		with (
			patch.object(frappe, "db", self._master_getter()),
			patch("netryx.netryx.doctype.netryx_purchase_receipt.netryx_purchase_receipt._lock_po_and_lines", return_value=(po_meta, po_lines)),
			patch("netryx.netryx.doctype.netryx_purchase_receipt.netryx_purchase_receipt.load_uom_precision_overrides", return_value={}),
		):
			with self.assertRaises(frappe.ValidationError):
				pr_dup.validate()

		# Non-stock item -> blocked
		pr_svc = _make_pr(items=[frappe._dict(source_line_ref="PL-SVC", qty=1, line_note="")])
		with (
			patch.object(frappe, "db", self._master_getter()),
			patch("netryx.netryx.doctype.netryx_purchase_receipt.netryx_purchase_receipt._lock_po_and_lines", return_value=(po_meta, po_lines)),
			patch("netryx.netryx.doctype.netryx_purchase_receipt.netryx_purchase_receipt.load_uom_precision_overrides", return_value={}),
		):
			with self.assertRaises(frappe.ValidationError):
				pr_svc.validate()

		# Unapproved PO -> blocked
		draft_po = {**po_meta, "status": "Draft"}
		with (
			patch.object(frappe, "db", self._master_getter()),
			patch("netryx.netryx.doctype.netryx_purchase_receipt.netryx_purchase_receipt._lock_po_and_lines", return_value=(draft_po, po_lines)),
			patch("netryx.netryx.doctype.netryx_purchase_receipt.netryx_purchase_receipt.load_uom_precision_overrides", return_value={}),
		):
			with self.assertRaises(frappe.ValidationError):
				pr_ok.validate()

	def test_pr_post_receipt_blocks_duplicate_posting(self):
		po_meta = {
			"company": "COMP-00001", "branch": "BR-00001", "supplier": "SUP-00001",
			"supplier_name": "Acme Supply", "warehouse": "WH-00001", "currency": "INR",
			"status": "Approved",
		}
		po_lines = {"PL-1": {"name": "PL-1", "item": "ITM-00001", "item_code": "LAP-01", "uom": "Each", "qty": 10, "received_qty": 0, "unit_rate": 100}}
		pr = _make_pr(status="Draft", items=[frappe._dict(source_line_ref="PL-1", item="ITM-00001", item_code="LAP-01", uom="Each", qty=4)])
		fake_db = SimpleNamespace(get_value=lambda *_a: "Posted", exists=lambda *_a: False)
		with (
			patch.object(frappe, "db", fake_db),
			patch("netryx.netryx.doctype.netryx_purchase_receipt.netryx_purchase_receipt._lock_po_and_lines", return_value=(po_meta, po_lines)),
		):
			with self.assertRaises(frappe.DuplicateEntryError):
				pr.post_receipt_atomically()

	def test_api_entitlement_and_role_guards_on_all_four_write_endpoints(self):
		endpoints = [
			("save_purchase_order", lambda: purchasing.save_purchase_order({"company": "C", "supplier": "S", "warehouse": "W", "items": [{"item": "I", "qty": 1, "unit_rate": 1}]})),
			("transition_purchase_order", lambda: purchasing.transition_purchase_order("PO-1", "approve")),
			("create_purchase_receipt", lambda: purchasing.create_purchase_receipt({"purchase_order": "PO-1", "items": [{"source_line_ref": "PL-1", "qty": 1}]})),
			("post_purchase_receipt", lambda: purchasing.post_purchase_receipt("PR-1")),
		]
		# Staff / Guest blocked
		for label, fn in endpoints:
			with self.subTest(role_check=label):
				with (
					patch.object(purchasing, "require_tenant_admin", side_effect=frappe.PermissionError("Admin required")),
					patch.object(purchasing, "record_admin_audit") as mock_audit,
				):
					with self.assertRaises(frappe.PermissionError):
						fn()
					mock_audit.assert_not_called()

		# Suspended / Expired / Unknown / blank blocked
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		for status in ("Suspended", "Expired", "Unknown", ""):
			for label, fn in endpoints:
				with self.subTest(ent_check=label, status=repr(status)):
					with (
						patch.object(purchasing, "require_tenant_admin", return_value=admin_ctx),
						patch.object(guards, "get_entitlement_snapshot", return_value={"status": status, "entitlement_mode": "restricted"}),
						patch.object(purchasing, "record_admin_audit") as mock_audit,
					):
						with self.assertRaises(frappe.PermissionError):
							fn()
						mock_audit.assert_not_called()

	def test_api_rejects_spoofed_totals_tenant_id_and_float_pagination(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		with (
			patch.object(purchasing, "require_tenant_admin", return_value=admin_ctx),
			patch.object(purchasing, "require_active_entitlement", return_value=admin_ctx),
		):
			for bad_key in ("grand_total", "subtotal", "tax_total", "status", "tenant_id", "approved_by"):
				with self.assertRaises(frappe.ValidationError):
					purchasing.save_purchase_order({
						"company": "COMP-1",
						"supplier": "SUP-1",
						"warehouse": "WH-1",
						bad_key: 999,
						"items": [{"item": "ITM-1", "qty": 1, "unit_rate": 10}],
					})
			with self.assertRaises(frappe.ValidationError):
				purchasing.create_purchase_receipt({
					"purchase_order": "PO-1",
					"tenant_id": "other",
					"items": [{"source_line_ref": "PL-1", "qty": 1}],
				})
		with patch.object(purchasing, "require_tenant_member", return_value=admin_ctx):
			with self.assertRaises(frappe.ValidationError):
				purchasing.list_purchase_orders(limit=1.5)
			with self.assertRaises(frappe.ValidationError):
				purchasing.list_purchase_receipts(offset=True)

	def test_list_purchase_orders_escapes_sql_like_wildcards(self):
		captured = {}
		fake_db = SimpleNamespace(table_exists=lambda _t: True)

		def fake_get_all(_dt, filters=None, or_filters=None, fields=None, **_kwargs):
			captured["or_filters"] = or_filters
			return [{"total": 0}] if fields and isinstance(fields[0], dict) else []

		with (
			patch.object(purchasing, "require_tenant_member", return_value={"user": "u@t.local", "role_mode": "admin"}),
			patch.object(purchasing.frappe, "db", fake_db),
			patch.object(purchasing.frappe, "get_all", side_effect=fake_get_all),
		):
			purchasing.list_purchase_orders(search="PO_%\\1")
		self.assertEqual(captured["or_filters"][0][3], "%PO\\_\\%\\\\1%")

	def test_snapshot_conflict_error_detection_is_strict(self):
		real_1020 = frappe.QueryDeadlockError(
			1020, "Record has changed since last read in table 'tabNetryx Purchase Order'; try restarting transaction"
		)
		other_1213 = frappe.QueryDeadlockError(1213, "Deadlock found when trying to get lock")
		runtime_err = RuntimeError("Connection lost")
		self.assertTrue(purchasing._is_snapshot_conflict_error(real_1020))
		self.assertFalse(purchasing._is_snapshot_conflict_error(other_1213))
		self.assertFalse(purchasing._is_snapshot_conflict_error(runtime_err))

	def test_post_and_create_grn_convert_1020_to_409_and_rollback(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		conflict_exc = frappe.QueryDeadlockError(
			1020, "Record has changed since last read in table 'tabNetryx Purchase Order'; try restarting transaction"
		)
		unrelated_exc = frappe.QueryDeadlockError(1213, "Deadlock found")
		fake_rollback = MagicMock()
		fake_db = SimpleNamespace(exists=lambda *_a: True, rollback=fake_rollback)
		fake_doc = MagicMock()
		fake_doc.post_receipt_atomically.side_effect = conflict_exc

		with (
			patch.object(purchasing, "require_tenant_admin", return_value=admin_ctx),
			patch.object(purchasing, "require_active_entitlement", return_value=admin_ctx),
			patch.object(purchasing.frappe, "db", fake_db),
			patch.object(purchasing.frappe, "get_doc", return_value=fake_doc),
			patch.object(purchasing, "record_admin_audit") as mock_audit,
		):
			with self.assertRaises(purchasing.ConcurrencyConflictError) as ctx:
				purchasing.post_purchase_receipt("PR-1")
			self.assertEqual(ctx.exception.http_status_code, 409)
			self.assertIsInstance(ctx.exception, frappe.ValidationError)
			fake_rollback.assert_called_once()
			mock_audit.assert_not_called()

		# Non-1020 error MUST NOT be swallowed or converted
		fake_rollback.reset_mock()
		fake_doc.post_receipt_atomically.side_effect = unrelated_exc
		with (
			patch.object(purchasing, "require_tenant_admin", return_value=admin_ctx),
			patch.object(purchasing, "require_active_entitlement", return_value=admin_ctx),
			patch.object(purchasing.frappe, "db", fake_db),
			patch.object(purchasing.frappe, "get_doc", return_value=fake_doc),
		):
			with self.assertRaises(frappe.QueryDeadlockError):
				purchasing.post_purchase_receipt("PR-1")
			fake_rollback.assert_not_called()

		# create_purchase_receipt also converts tabSeries 1020 conflict to 409 + rollback
		fake_rollback.reset_mock()
		new_doc = MagicMock()
		new_doc.insert.side_effect = frappe.QueryDeadlockError(
			1020, "Record has changed since last read in table 'tabSeries'; try restarting transaction"
		)
		with (
			patch.object(purchasing, "require_tenant_admin", return_value=admin_ctx),
			patch.object(purchasing, "require_active_entitlement", return_value=admin_ctx),
			patch.object(purchasing.frappe, "db", fake_db),
			patch.object(purchasing.frappe, "new_doc", return_value=new_doc),
			patch.object(purchasing, "record_admin_audit") as mock_audit,
		):
			with self.assertRaises(purchasing.ConcurrencyConflictError) as ctx:
				purchasing.create_purchase_receipt({
					"purchase_order": "PO-1",
					"posting_date": "2026-12-29",
					"items": [{"source_line_ref": "PL-1", "qty": 1}],
				})
			self.assertEqual(ctx.exception.http_status_code, 409)
			fake_rollback.assert_called_once()
			mock_audit.assert_not_called()

	def test_po_on_trash_uses_locked_status(self):
		po = _make_po(status="Draft", __islocal=0)
		fake_db = SimpleNamespace(
			sql=lambda *_a, **_k: [("Approved",)],
			table_exists=lambda _t: False,
		)
		with patch.object(frappe, "db", fake_db):
			with self.assertRaises(frappe.ValidationError):
				po.on_trash()


if __name__ == "__main__":
	unittest.main()
