"""Site-independent tests for Tenant Admin PDF report export (P0.3.2.3)."""

from __future__ import annotations

import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import frappe
import pypdf

from netryx.tenant_api import report_pdf, reports


def _throw(message, exc_type=frappe.ValidationError, **_kwargs):
	raise exc_type(message)


def _sample_report(report_type: str, row_count: int = 3, *, extra_meta: dict | None = None) -> dict:
	col_specs = {
		"stock_balances": [
			("item_code", "Item Code"), ("item_name", "Item Name"), ("warehouse", "Warehouse"),
			("uom", "UOM"), ("qty", "Balance Qty"), ("valuation_rate", "Rate"),
		],
		"low_stock_items": [
			("item_code", "Item Code"), ("item_name", "Item Name"), ("warehouse", "Warehouse"),
			("uom", "UOM"), ("qty", "Qty"), ("reorder_level", "Reorder Level"),
		],
		"stock_ledger": [
			("posting_date", "Posting Date"), ("voucher_type", "Voucher Type"), ("voucher_no", "Voucher"),
			("item_code", "Item"), ("warehouse", "Warehouse"), ("qty_change", "Qty Change"), ("balance_qty", "Balance"),
		],
		"workflow_approvals": [
			("reference_doctype", "Document Type"), ("reference_name", "Record"), ("workflow_name", "Workflow"),
			("current_stage_name", "Stage"), ("status", "Status"), ("requested_by", "Requested By"),
		],
		"user_directory": [
			("full_name", "Full Name"), ("email", "Email"), ("role", "Role"),
			("status", "Status"), ("module_count", "Modules"), ("last_active", "Last Active"),
		],
		"app_usage": [
			("module", "Application"), ("enabled", "Enabled"), ("active_users", "Active Users"),
			("adoption_pct", "Adoption"),
		],
		"subscription_storage": [
			("resource", "Resource"), ("count", "Records"), ("usage", "Used"),
			("limit", "Limit"), ("utilization", "Utilization"),
		],
	}
	cols = [{"key": k, "label": label} for k, label in col_specs[report_type]]
	rows = []
	for i in range(row_count):
		r = {col["key"]: f"{report_type}-{col['key']}-{i + 1}" for col in cols}
		r["_hidden_secret"] = "MUST_NOT_APPEAR"
		rows.append(r)
	payload = {"columns": cols, "rows": rows, "summary": {"total": row_count}}
	if extra_meta:
		payload.update(extra_meta)
	return payload


class TestReportPdfExport(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls._patches = [
			patch("frappe.throw", side_effect=_throw),
			patch("netryx.tenant_api.reports._", side_effect=lambda m, *a, **k: m),
		]
		for p in cls._patches:
			p.start()
			cls.addClassCleanup(p.stop)

	def test_all_seven_report_types_render_valid_pdf_with_expected_orientation(self):
		expected_orientation = {
			"stock_balances": "landscape",
			"low_stock_items": "landscape",
			"stock_ledger": "landscape",
			"workflow_approvals": "landscape",
			"user_directory": "landscape",
			"app_usage": "portrait",
			"subscription_storage": "portrait",
		}
		for rt, orientation in expected_orientation.items():
			with self.subTest(report_type=rt):
				data = _sample_report(rt, row_count=2)
				html_doc, meta = report_pdf.build_report_pdf_html(
					rt,
					data,
					filters={"Warehouse": "DEMO-MAIN", "Empty": ""},
					generated_at="2026-12-29 09:45 UTC",
				)
				self.assertEqual(meta["orientation"], orientation)
				self.assertEqual(meta["filename"], f"netryx-{rt}.pdf")
				self.assertFalse(meta["is_partial"])
				self.assertNotIn("MUST_NOT_APPEAR", html_doc)
				self.assertNotIn("Empty:", html_doc)
				self.assertIn("DEMO-MAIN", html_doc)

				pdf_bytes = report_pdf.render_report_pdf_bytes(html_doc)
				self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
				reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
				self.assertGreaterEqual(len(reader.pages), 1)
				text = reader.pages[0].extract_text() or ""
				self.assertIn(report_pdf.REPORT_TITLES[rt], text)
				self.assertIn("2026-12-29 09:45 UTC", text)
				self.assertNotIn("MUST_NOT_APPEAR", text)

	def test_partial_and_truncated_exports_show_warning_and_page_filename(self):
		data = _sample_report(
			"workflow_approvals",
			row_count=5,
			extra_meta={
				"csv_scope": "page",
				"csv_is_complete": False,
				"is_truncated": True,
				"pagination": {"offset": 0, "limit": 200, "returned": 5, "has_more": True, "truncated": True},
			},
		)
		html_doc, meta = report_pdf.build_report_pdf_html("workflow_approvals", data)
		self.assertTrue(meta["is_partial"])
		self.assertTrue(meta["is_truncated"])
		self.assertEqual(meta["filename"], "netryx-workflow_approvals-page-1.pdf")
		self.assertIn("PARTIAL / CURRENT PAGE ONLY", html_doc)
		self.assertIn("does not contain the complete report", html_doc)

		pdf_bytes = report_pdf.render_report_pdf_bytes(html_doc)
		text = pypdf.PdfReader(io.BytesIO(pdf_bytes)).pages[0].extract_text() or ""
		self.assertIn("PARTIAL", text)
		self.assertIn("does not contain the complete report", text)

	def test_empty_data_long_text_and_multipage_repeated_headers(self):
		# Empty data
		empty_html, empty_meta = report_pdf.build_report_pdf_html(
			"stock_balances",
			{"columns": [{"key": "item_code", "label": "Item Code"}], "rows": []},
		)
		self.assertEqual(empty_meta["row_count"], 0)
		empty_pdf = report_pdf.render_report_pdf_bytes(empty_html)
		self.assertIn("No records match", pypdf.PdfReader(io.BytesIO(empty_pdf)).pages[0].extract_text() or "")

		# Long unbroken text + multi-page (80 rows)
		data = _sample_report("stock_ledger", row_count=80)
		data["rows"][0]["voucher_no"] = "LONGTOKEN_" * 20
		mp_html, _ = report_pdf.build_report_pdf_html("stock_ledger", data)
		mp_pdf = report_pdf.render_report_pdf_bytes(mp_html)
		reader = pypdf.PdfReader(io.BytesIO(mp_pdf))
		self.assertGreater(len(reader.pages), 1)
		page2_text = reader.pages[1].extract_text() or ""
		self.assertIn("Posting Date", page2_text)
		self.assertIn("Page 2 of", page2_text)

	def test_malformed_metadata_and_xss_external_fetch_are_safe(self):
		# Malformed pagination & conflicting flags fail closed as partial when incomplete
		comp = report_pdf.resolve_pdf_completeness(
			"stock_balances",
			{
				"rows": [{"item_code": "A"}],
				"csv_scope": "complete",
				"csv_is_complete": True,
				"pagination": {"offset": "not-an-int", "limit": -5, "is_complete": False},
			},
		)
		self.assertTrue(comp["is_partial"])
		self.assertEqual(comp["page_number"], 1)
		self.assertEqual(report_pdf.build_report_pdf_filename("../../evil", is_partial=True, page_number=-2), "netryx-report-page-1.pdf")

		# Row cap protects PDF generation on unbounded datasets
		capped = report_pdf.resolve_pdf_completeness(
			"user_directory",
			{"rows": [{"full_name": f"U{i}"} for i in range(report_pdf.MAX_PDF_ROWS + 5)]},
		)
		self.assertTrue(capped["is_partial"])
		self.assertTrue(capped["row_cap_applied"])
		self.assertEqual(len(capped["display_rows"]), report_pdf.MAX_PDF_ROWS)

		# XSS payloads escaped and external resources blocked
		xss_html, _ = report_pdf.build_report_pdf_html(
			"user_directory",
			{
				"columns": [{"key": "full_name", "label": "Full Name"}],
				"rows": [{"full_name": "<script>alert(1)</script><img src='http://evil.invalid/x'>"}],
			},
		)
		self.assertNotIn("<script>", xss_html)
		self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", xss_html)
		import weasyprint.urls as weasyprint_urls

		with self.assertRaises(weasyprint_urls.FatalURLFetchingError):
			report_pdf.render_report_pdf_bytes("<html><body><img src='http://evil.invalid/pixel.png'></body></html>")

	def test_export_report_pdf_endpoint_enforces_auth_and_reuses_report_pipeline(self):
		fake_resp = SimpleNamespace()
		sample = _sample_report("workflow_approvals", row_count=2)
		with (
			patch.object(reports, "require_tenant_admin", side_effect=frappe.PermissionError("Tenant Admin required")),
		):
			with self.assertRaises(frappe.PermissionError):
				reports.export_report_pdf(report_type="workflow_approvals")

		with (
			patch.object(reports, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}),
			patch.object(reports, "_report_workflow_approvals", return_value=sample) as mock_wf,
			patch.object(frappe.local, "response", fake_resp, create=True),
		):
			reports.export_report_pdf(report_type="workflow_approvals", status="Pending")
			self.assertFalse(mock_wf.call_args.kwargs["include_platform_actors"])
			self.assertEqual(fake_resp.type, "pdf")
			self.assertEqual(fake_resp.filename, "netryx-workflow_approvals.pdf")
			self.assertTrue(fake_resp.filecontent.startswith(b"%PDF-"))

		# Existing run_report() JSON/CSV contract remains intact
		with (
			patch.object(reports, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}),
			patch.object(reports, "_report_workflow_approvals", return_value=sample),
		):
			out = reports.run_report(report_type="workflow_approvals")
			self.assertIn("csv", out)
			self.assertIn("csv_scope", out)
			self.assertIn("csv_is_complete", out)
			self.assertIn("is_truncated", out)
			self.assertEqual(out["report_type"], "workflow_approvals")


if __name__ == "__main__":
	unittest.main()
