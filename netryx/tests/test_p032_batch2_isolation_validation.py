"""Site-independent regression tests for P0.3.2 Batch 2 (chat, reports, workflows)."""

from __future__ import annotations

import importlib
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx import chat_api, messaging_api
from netryx.tenant_api import reports, workflows


def _throw(message, exc_type=frappe.ValidationError, **_kwargs):
	raise exc_type(message)


class TestP032Batch2IsolationValidation(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls._patches = [
			patch("frappe.throw", side_effect=_throw),
			patch("netryx.tenant_api.reports._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.workflows._", side_effect=lambda m, *a, **k: m),
		]
		for p in cls._patches:
			p.start()
			cls.addClassCleanup(p.stop)

	# ------------------------------------------------------------------
	# 0. P0.3.2.1 — Legacy backup API modules removed from runtime package
	# ------------------------------------------------------------------

	def test_legacy_backup_api_modules_not_exposed(self):
		legacy_endpoints = [
			"netryx.chat_api_before_backend_work.search_employees",
			"netryx.chat_api_before_type_fix_20261204_070138.search_employees",
			"netryx.messaging_api_before_backend_work.start_direct_chat",
		]
		fake_flags = SimpleNamespace(in_uninstall=False, in_install=False)
		with (
			patch.object(frappe.local, "flags", fake_flags, create=True),
			patch("frappe.get_installed_apps", return_value=["frappe", "netryx"]),
		):
			for dotted_path in legacy_endpoints:
				module_path = dotted_path.rsplit(".", 1)[0]
				with self.subTest(module=module_path):
					with self.assertRaises(ModuleNotFoundError):
						importlib.import_module(module_path)
					with self.assertRaises(ModuleNotFoundError):
						frappe.get_attr(dotted_path)

		# Hardened runtime APIs remain intact
		self.assertTrue(callable(chat_api.search_employees))
		self.assertTrue(callable(messaging_api.start_direct_chat))
		self.assertTrue(callable(messaging_api.send_message))
		self.assertTrue(callable(messaging_api.mark_read))

	# ------------------------------------------------------------------
	# 1. chat_api.search_employees() tenant scoping
	# ------------------------------------------------------------------

	def test_chat_search_employees_excludes_platform_and_non_tenant_users(self):
		captured: dict = {}

		def _fake_get_all(doctype, filters=None, or_filters=None, fields=None, **_kw):
			captured["doctype"] = doctype
			captured["filters"] = filters
			captured["or_filters"] = or_filters
			captured["fields"] = fields
			# Simulate DB unexpectedly returning a platform user too (defense-in-depth check)
			return [
				SimpleNamespace(name="staff2@t.local", full_name="Staff Two", user_image="/files/s2.png"),
				SimpleNamespace(name="super@t.local", full_name="Platform Super", user_image=""),
				SimpleNamespace(name="admin@other-tenant.local", full_name="Other Tenant", user_image=""),
			]

		with (
			patch.object(chat_api, "require_authenticated_tenant_user", return_value={"user": "staff1@t.local", "role_mode": "staff"}),
			patch.object(chat_api, "list_tenant_user_names", return_value=["staff1@t.local", "staff2@t.local"]),
			patch.object(chat_api.frappe, "get_all", side_effect=_fake_get_all),
		):
			rows = chat_api.search_employees("100%_test", limit=10)

		# Server-side query strictly restricts to enabled tenant users minus caller
		self.assertEqual(captured["filters"]["name"], ["in", ["staff2@t.local"]])
		self.assertEqual(captured["fields"], ["name", "full_name", "user_image"])
		# LIKE wildcards escaped
		self.assertEqual(captured["or_filters"][0][3], "%100\\%\\_test%")
		# Defense-in-depth post-filter drops platform & cross-tenant rows
		self.assertEqual([r["email"] for r in rows], ["staff2@t.local"])
		self.assertEqual(set(rows[0].keys()), {"email", "full_name", "user_image"})

	def test_chat_search_employees_empty_tenant_returns_empty_without_query(self):
		with (
			patch.object(chat_api, "require_authenticated_tenant_user", return_value={"user": "staff1@t.local", "role_mode": "staff"}),
			patch.object(chat_api, "list_tenant_user_names", return_value=["staff1@t.local"]),
			patch.object(chat_api.frappe, "get_all") as mock_get_all,
		):
			self.assertEqual(chat_api.search_employees("any"), [])
			mock_get_all.assert_not_called()

	def test_chat_search_employees_rejects_bool_limit_and_handles_invalid_limit(self):
		with (
			patch.object(chat_api, "require_authenticated_tenant_user", return_value={"user": "staff1@t.local", "role_mode": "staff"}),
			patch.object(chat_api, "list_tenant_user_names", return_value=["staff1@t.local", "staff2@t.local"]),
			patch.object(chat_api.frappe, "get_all", return_value=[]) as mock_get_all,
		):
			chat_api.search_employees("", limit=True)
			self.assertEqual(mock_get_all.call_args.kwargs["limit_page_length"], 20)

	# ------------------------------------------------------------------
	# 2. reports._report_workflow_approvals() actor scoping
	# ------------------------------------------------------------------

	def test_reports_workflow_approvals_scopes_tenant_admin_and_preserves_super_admin(self):
		req_rows = [
			SimpleNamespace(
				reference_doctype="Purchase Order", reference_name="PO-1", workflow_name="PO WF",
				current_stage_name="Review", status="Pending", priority="High",
				requested_by="staff@t.local", amount=500, requested_on="2026-12-20 10:00:00", creation="2026-12-20 10:00:00",
			),
			SimpleNamespace(
				reference_doctype="Purchase Order", reference_name="PO-2", workflow_name="PO WF",
				current_stage_name="Review", status="Pending", priority="Normal",
				requested_by="Administrator", amount=999, requested_on="2026-12-20 11:00:00", creation="2026-12-20 11:00:00",
			),
		]
		captured_filters: list[dict] = []

		def _fake_get_all(_dt, filters=None, **_kw):
			captured_filters.append(dict(filters or {}))
			return req_rows

		with (
			patch.dict(frappe.__dict__, {"db": SimpleNamespace(table_exists=lambda dt: dt == "Netryx Approval Request")}),
			patch.object(reports, "list_tenant_user_names", return_value=["admin@t.local", "staff@t.local"]),
			patch.object(reports.frappe, "get_all", side_effect=_fake_get_all),
		):
			# Tenant Admin (default fail-closed): platform actor excluded & query scoped
			t_rep = reports._report_workflow_approvals(None, None, status_filter="Pending")
			self.assertEqual(captured_filters[0]["requested_by"], ["in", ["admin@t.local", "staff@t.local"]])
			self.assertEqual([r["requested_by"] for r in t_rep["rows"]], ["staff@t.local"])
			self.assertFalse(t_rep["pagination"]["truncated"])

			# Super Admin: retains full visibility across platform & tenant actors
			s_rep = reports._report_workflow_approvals(None, None, status_filter="Pending", include_platform_actors=True)
			self.assertNotIn("requested_by", captured_filters[1])
			self.assertEqual([r["requested_by"] for r in s_rep["rows"]], ["staff@t.local", "Administrator"])

	def test_reports_workflow_approvals_empty_tenant_and_truncation_metadata(self):
		with (
			patch.dict(frappe.__dict__, {"db": SimpleNamespace(table_exists=lambda dt: dt == "Netryx Approval Request")}),
			patch.object(reports, "list_tenant_user_names", return_value=[]),
			patch.object(reports.frappe, "get_all") as mock_get_all,
		):
			res = reports._report_workflow_approvals(None, None)
			self.assertEqual(res["rows"], [])
			mock_get_all.assert_not_called()

		many_rows = [
			SimpleNamespace(
				reference_doctype="Purchase Order", reference_name=f"PO-{i}", workflow_name="PO WF",
				current_stage_name="Review", status="Pending", priority="Normal",
				requested_by="staff@t.local", amount=1, requested_on="2026-12-20 10:00:00", creation="2026-12-20 10:00:00",
			)
			for i in range(201)
		]
		with (
			patch.dict(frappe.__dict__, {"db": SimpleNamespace(table_exists=lambda dt: dt == "Netryx Approval Request")}),
			patch.object(reports, "list_tenant_user_names", return_value=["staff@t.local"]),
			patch.object(reports.frappe, "get_all", return_value=many_rows),
			patch.object(reports, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}),
		):
			res = reports.run_report("workflow_approvals")
			self.assertEqual(len(res["rows"]), 200)
			self.assertTrue(res["pagination"]["has_more"])
			self.assertTrue(res["pagination"]["truncated"])
			self.assertFalse(res["pagination"]["is_complete"])
			self.assertEqual(res["csv_scope"], "page")
			self.assertFalse(res["csv_is_complete"])
			self.assertTrue(res["is_truncated"])

		with (
			patch.dict(frappe.__dict__, {"db": SimpleNamespace(table_exists=lambda dt: dt == "Netryx Approval Request")}),
			patch.object(reports, "list_tenant_user_names", return_value=["staff@t.local"]),
			patch.object(reports.frappe, "get_all", return_value=many_rows[:200]),
			patch.object(reports, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}),
		):
			res = reports.run_report("workflow_approvals")
			self.assertEqual(len(res["rows"]), 200)
			self.assertFalse(res["pagination"]["has_more"])
			self.assertFalse(res["pagination"]["truncated"])
			self.assertTrue(res["pagination"]["is_complete"])
			self.assertEqual(res["csv_scope"], "complete")
			self.assertTrue(res["csv_is_complete"])
			self.assertFalse(res["is_truncated"])

		# Inventory and other admin report CSV metadata rules remain intact
		self.assertEqual(reports._resolve_csv_metadata("stock_balances", {"has_more": True, "offset": 0, "truncated": False}), ("page", False, False))
		self.assertEqual(reports._resolve_csv_metadata("stock_balances", {"has_more": False, "offset": 50, "truncated": False}), ("page", False, False))
		self.assertEqual(reports._resolve_csv_metadata("stock_balances", {"has_more": False, "offset": 0, "truncated": False}), ("complete", True, False))
		self.assertEqual(reports._resolve_csv_metadata("user_directory", {"truncated": True}), ("complete", True, False))

	def test_reports_run_report_passes_server_side_role_mode(self):
		with (
			patch.object(reports, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}),
			patch.object(reports, "_report_workflow_approvals", return_value={"columns": [], "rows": [], "summary": {}}) as mock_wf,
		):
			reports.run_report("workflow_approvals", status="Pending")
			self.assertFalse(mock_wf.call_args.kwargs["include_platform_actors"])

		with (
			patch.object(reports, "require_tenant_admin", return_value={"user": "super@t.local", "role_mode": "super"}),
			patch.object(reports, "_report_workflow_approvals", return_value={"columns": [], "rows": [], "summary": {}}) as mock_wf,
		):
			reports.run_report("workflow_approvals", status="Pending")
			self.assertTrue(mock_wf.call_args.kwargs["include_platform_actors"])

	def test_reports_workflow_action_fallback_scopes_to_tenant_users(self):
		wa_rows = [
			SimpleNamespace(reference_doctype="ToDo", reference_name="T-1", workflow_state="Open", status="Open", user="staff@t.local", creation="2026-12-20 10:00:00"),
			SimpleNamespace(reference_doctype="ToDo", reference_name="T-2", workflow_state="Open", status="Open", user="Administrator", creation="2026-12-20 11:00:00"),
		]
		with (
			patch.dict(frappe.__dict__, {"db": SimpleNamespace(table_exists=lambda dt: dt == "Workflow Action")}),
			patch.object(reports, "list_tenant_user_names", return_value=["staff@t.local"]),
			patch.object(reports.frappe, "get_all", return_value=wa_rows) as mock_get_all,
		):
			res = reports._report_workflow_approvals(None, None)
			self.assertEqual(mock_get_all.call_args.kwargs["filters"]["user"], ["in", ["staff@t.local"]])
			self.assertEqual([r["requested_by"] for r in res["rows"]], ["staff@t.local"])

	# ------------------------------------------------------------------
	# 3. workflows.save_workflow() validation-before-DDL ordering
	# ------------------------------------------------------------------

	def test_save_workflow_rejects_invalid_payloads_before_ddl_or_master_writes(self):
		two_states = [{"state": "Draft", "doc_status": "0"}, {"state": "Approved", "doc_status": "1"}]
		bad_cases = [
			("platform_role_in_transition", two_states, [{"state": "Draft", "action": "Approve", "next_state": "Approved", "allowed": "System Manager"}], frappe.PermissionError),
			("platform_role_in_state", [{"state": "Draft", "doc_status": "0", "allow_edit": "Netryx Super Admin"}, {"state": "Approved", "doc_status": "1"}], [{"state": "Draft", "action": "Approve", "next_state": "Approved"}], frappe.PermissionError),
			("non_dict_state", ["bad"], [{"state": "Draft", "action": "Approve", "next_state": "Approved"}], frappe.ValidationError),
			("non_dict_transition", two_states, ["bad"], frappe.ValidationError),
			("invalid_doc_status", [{"state": "Draft", "doc_status": "9"}, {"state": "Approved", "doc_status": "1"}], [{"state": "Draft", "action": "Approve", "next_state": "Approved"}], frappe.ValidationError),
			("oversized_state_name", [{"state": "A" * 141}, {"state": "Approved"}], [{"state": "Draft", "action": "Approve", "next_state": "Approved"}], frappe.ValidationError),
			("missing_action", two_states, [{"state": "Draft", "action": "  ", "next_state": "Approved"}], frappe.ValidationError),
			("bad_allow_self_approval", two_states, [{"state": "Draft", "action": "Approve", "next_state": "Approved", "allow_self_approval": "yes"}], frappe.ValidationError),
			# P0.3.2.1 validation hardening
			("non_string_allow_edit_int", [{"state": "Draft", "allow_edit": 123}, {"state": "Approved"}], [{"state": "Draft", "action": "Approve", "next_state": "Approved"}], frappe.ValidationError),
			("non_string_allow_edit_list", [{"state": "Draft", "allow_edit": ["Netryx Tenant Admin"]}, {"state": "Approved"}], [{"state": "Draft", "action": "Approve", "next_state": "Approved"}], frappe.ValidationError),
			("non_string_allow_edit_bool", [{"state": "Draft", "allow_edit": False}, {"state": "Approved"}], [{"state": "Draft", "action": "Approve", "next_state": "Approved"}], frappe.ValidationError),
			("non_string_allowed_dict", two_states, [{"state": "Draft", "action": "Approve", "next_state": "Approved", "allowed": {"role": "Netryx Tenant Admin"}}], frappe.ValidationError),
			("duplicate_state_exact", [{"state": "Draft"}, {"state": "Draft"}], [{"state": "Draft", "action": "Approve", "next_state": "Draft"}], frappe.ValidationError),
			("duplicate_state_case_insensitive", [{"state": "Draft"}, {"state": "draft"}], [{"state": "Draft", "action": "Approve", "next_state": "Draft"}], frappe.ValidationError),
			("duplicate_transition_exact", two_states, [{"state": "Draft", "action": "Approve", "next_state": "Approved"}, {"state": "Draft", "action": "Approve", "next_state": "Approved"}], frappe.ValidationError),
			("duplicate_transition_case_insensitive", two_states, [{"state": "Draft", "action": "Approve", "next_state": "Approved"}, {"state": "draft", "action": "approve", "next_state": "Approved"}], frappe.ValidationError),
			("transition_unknown_source_state", two_states, [{"state": "Ghost", "action": "Approve", "next_state": "Approved"}], frappe.ValidationError),
			("transition_unknown_next_state", two_states, [{"state": "Draft", "action": "Approve", "next_state": "NonExistent"}], frappe.ValidationError),
		]

		def _fake_validate(roles):
			for r in roles:
				if r in ("System Manager", "Netryx Super Admin"):
					raise frappe.PermissionError(f"Forbidden role {r}")
			return list(roles)

		with (
			patch.object(workflows, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}),
			patch.object(workflows, "require_active_entitlement"),
			patch.object(workflows, "_available_workflow_doctypes", return_value=["ToDo"]),
			patch.object(workflows, "validate_assignable_roles", side_effect=_fake_validate),
			patch.dict(frappe.__dict__, {"db": SimpleNamespace(exists=lambda *_a, **_k: False, commit=MagicMock())}),
			patch.object(workflows, "_ensure_workflow_state_field") as mock_ddl,
			patch.object(workflows, "_ensure_workflow_state") as mock_state,
			patch.object(workflows, "_ensure_workflow_action") as mock_action,
		):
			for label, st, tr, expected_exc in bad_cases:
				with self.subTest(case=label):
					with self.assertRaises(expected_exc):
						workflows.save_workflow("Test WF", "ToDo", states=st, transitions=tr)
			mock_ddl.assert_not_called()
			mock_state.assert_not_called()
			mock_action.assert_not_called()

	def test_save_workflow_valid_payload_defaults_allow_self_approval_zero(self):
		fake_doc = MagicMock()
		fake_doc.name = "ToDo Approval"
		fake_doc.workflow_name = "ToDo Approval"
		fake_doc.document_type = "ToDo"
		fake_doc.workflow_state_field = "workflow_state"
		fake_doc.is_active = 1
		appended = {"states": [], "transitions": []}
		fake_doc.append.side_effect = lambda table, row: appended[table].append(row)

		order: list[str] = []
		with (
			patch.object(workflows, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}),
			patch.object(workflows, "require_active_entitlement"),
			patch.object(workflows, "_available_workflow_doctypes", return_value=["ToDo"]),
			patch.object(workflows, "validate_assignable_roles", side_effect=lambda roles: (order.append("validate_role"), list(roles))[1]),
			patch.object(workflows, "_ensure_workflow_state_field", side_effect=lambda *_a: order.append("ddl_field")),
			patch.object(workflows, "_ensure_workflow_state", side_effect=lambda s: (order.append(f"state:{s}"), s)[1]),
			patch.object(workflows, "_ensure_workflow_action", side_effect=lambda a: (order.append(f"action:{a}"), a)[1]),
			patch.object(workflows.frappe, "new_doc", return_value=fake_doc),
			patch.dict(frappe.__dict__, {"db": SimpleNamespace(exists=lambda *_a, **_k: False, commit=lambda: order.append("commit"))}),
		):
			res = workflows.save_workflow(
				"ToDo Approval",
				"ToDo",
				states=[
					{"state": "Pending", "doc_status": "0", "allow_edit": "Netryx Tenant Admin"},
					{"state": "Approved", "doc_status": "0", "allow_edit": "Netryx Tenant Admin"},
				],
				transitions=[{"state": "Pending", "action": "Approve", "next_state": "Approved", "allowed": "Netryx Tenant Admin"}],
			)

		self.assertEqual(res["name"], "ToDo Approval")
		self.assertEqual(appended["transitions"][0]["allow_self_approval"], 0)
		self.assertLess(order.index("validate_role"), order.index("ddl_field"))
		fake_doc.save.assert_called_once_with(ignore_permissions=True)

	# ------------------------------------------------------------------
	# 4. P0.3.2.2 — existing_name & toggle_workflow validation
	# ------------------------------------------------------------------

	def test_save_workflow_rejects_invalid_existing_name_before_db_or_ddl(self):
		valid_states = [
			{"state": "Draft", "doc_status": "0", "allow_edit": "Netryx Tenant Admin"},
			{"state": "Approved", "doc_status": "1", "allow_edit": "Netryx Tenant Admin"},
		]
		valid_transitions = [
			{"state": "Draft", "action": "Approve", "next_state": "Approved", "allowed": "Netryx Tenant Admin"},
		]
		invalid_existing_names = ["", "   ", 0, 123, True, False, [], ["wf"], {"name": "wf"}, "W" * 141]
		mock_exists = MagicMock(return_value=False)
		mock_commit = MagicMock()
		with (
			patch.object(workflows, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}),
			patch.object(workflows, "require_active_entitlement"),
			patch.object(workflows, "_available_workflow_doctypes", return_value=["ToDo"]),
			patch.object(workflows, "validate_assignable_roles", side_effect=lambda roles: list(roles)),
			patch.dict(frappe.__dict__, {"db": SimpleNamespace(exists=mock_exists, commit=mock_commit)}),
			patch.object(workflows, "_ensure_workflow_state_field") as mock_ddl,
			patch.object(workflows, "_ensure_workflow_state") as mock_state,
			patch.object(workflows, "_ensure_workflow_action") as mock_action,
		):
			for bad_name in invalid_existing_names:
				with self.subTest(existing_name=repr(bad_name)):
					with self.assertRaises(frappe.ValidationError):
						workflows.save_workflow(
							"Test WF",
							"ToDo",
							states=valid_states,
							transitions=valid_transitions,
							existing_name=bad_name,
						)
			mock_exists.assert_not_called()
			mock_ddl.assert_not_called()
			mock_state.assert_not_called()
			mock_action.assert_not_called()
			mock_commit.assert_not_called()

	def test_save_workflow_valid_existing_name_updates_trimmed_record(self):
		fake_doc = MagicMock()
		fake_doc.name = "Existing ToDo WF"
		fake_doc.workflow_name = "Existing ToDo WF"
		fake_doc.document_type = "ToDo"
		fake_doc.workflow_state_field = "workflow_state"
		fake_doc.is_active = 1
		mock_exists = MagicMock(return_value=True)
		mock_get_doc = MagicMock(return_value=fake_doc)
		mock_commit = MagicMock()
		with (
			patch.object(workflows, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}),
			patch.object(workflows, "require_active_entitlement"),
			patch.object(workflows, "_available_workflow_doctypes", return_value=["ToDo"]),
			patch.object(workflows, "validate_assignable_roles", side_effect=lambda roles: list(roles)),
			patch.dict(frappe.__dict__, {"db": SimpleNamespace(exists=mock_exists, commit=mock_commit)}),
			patch.object(workflows.frappe, "get_doc", mock_get_doc),
			patch.object(workflows, "_ensure_workflow_state_field") as mock_ddl,
			patch.object(workflows, "_ensure_workflow_state", side_effect=lambda s: s),
			patch.object(workflows, "_ensure_workflow_action", side_effect=lambda a: a),
		):
			res = workflows.save_workflow(
				"Existing ToDo WF",
				"ToDo",
				states=[
					{"state": "Draft", "doc_status": "0", "allow_edit": "Netryx Tenant Admin"},
					{"state": "Approved", "doc_status": "1", "allow_edit": "Netryx Tenant Admin"},
				],
				transitions=[
					{"state": "Draft", "action": "Approve", "next_state": "Approved", "allowed": "Netryx Tenant Admin"},
				],
				existing_name="  Existing ToDo WF  ",
			)
		self.assertEqual(res["name"], "Existing ToDo WF")
		mock_exists.assert_called_once_with("Workflow", "Existing ToDo WF")
		mock_get_doc.assert_called_once_with("Workflow", "Existing ToDo WF")
		mock_ddl.assert_called_once()
		fake_doc.save.assert_called_once_with(ignore_permissions=True)
		mock_commit.assert_called_once()

	def test_toggle_workflow_rejects_invalid_values_without_db_mutation(self):
		invalid_flags = [True, False, 0.0, 1.0, 1.5, -1, 2, 99, "", "yes", "true", "false", "1.0", "2", None, [], {}]
		invalid_names = ["", "   ", 123, None, ["wf"]]
		mock_exists = MagicMock(return_value=True)
		mock_get_doc = MagicMock()
		mock_commit = MagicMock()
		with (
			patch.object(workflows, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}),
			patch.object(workflows, "require_active_entitlement"),
			patch.dict(frappe.__dict__, {"db": SimpleNamespace(exists=mock_exists, commit=mock_commit)}),
			patch.object(workflows.frappe, "get_doc", mock_get_doc),
		):
			for bad_flag in invalid_flags:
				with self.subTest(is_active=repr(bad_flag)):
					with self.assertRaises(frappe.ValidationError):
						workflows.toggle_workflow("ToDo WF", bad_flag)
			for bad_name in invalid_names:
				with self.subTest(workflow_name=repr(bad_name)):
					with self.assertRaises(frappe.ValidationError):
						workflows.toggle_workflow(bad_name, 1)
			mock_exists.assert_not_called()
			mock_get_doc.assert_not_called()
			mock_commit.assert_not_called()

	def test_toggle_workflow_accepts_valid_binary_values(self):
		for raw_val, expected in ((0, 0), (1, 1), ("0", 0), ("1", 1), (" 1 ", 1)):
			fake_doc = MagicMock(name="ToDo WF", document_type="ToDo", is_active=0)
			fake_doc.name = "ToDo WF"
			mock_commit = MagicMock()
			with (
				patch.object(workflows, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}),
				patch.object(workflows, "require_active_entitlement"),
				patch.object(workflows, "_available_workflow_doctypes", return_value=["ToDo"]),
				patch.dict(frappe.__dict__, {"db": SimpleNamespace(exists=lambda *_a, **_k: True, commit=mock_commit)}),
				patch.object(workflows.frappe, "get_doc", return_value=fake_doc),
			):
				res = workflows.toggle_workflow(" ToDo WF ", raw_val)
			self.assertEqual(res, {"name": "ToDo WF", "is_active": expected})
			self.assertEqual(fake_doc.is_active, expected)
			fake_doc.save.assert_called_once_with(ignore_permissions=True)
			mock_commit.assert_called_once()


if __name__ == "__main__":
	unittest.main()
