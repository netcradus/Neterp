"""Site-independent regression tests for Phase 1 Tenant Admin security & stability fixes."""

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx.chat_api import search_employees
from netryx.tenant_admin.constants import MODULES
from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.guards import ALL_MODULES, DEFAULT_UNCONFIGURED_MODULES, get_entitlement_snapshot
from netryx.tenant_api.workflows import perform_workflow_action
from netryx.workflow_engine.engine import _lock


def _throw(message, exc_type=frappe.ValidationError):
	raise exc_type(message)


class TestPhase1SecurityFixes(unittest.TestCase):
	def _snapshot_for(self, status, modules):
		fake_doc = SimpleNamespace(
			get=lambda key, default=None: {
				"tenant_id": "t.local",
				"plan": "Test Plan",
				"status": status,
				"start_date": None,
				"expiry_date": None,
				"user_limit": 5,
				"storage_limit_gb": 2.0,
				"modules": [SimpleNamespace(module=m) for m in modules],
				"last_synced_at": None,
			}.get(key, default)
		)
		with (
			patch.dict(
				frappe.__dict__,
				{
					"db": SimpleNamespace(exists=lambda *_args, **_kwargs: True),
					"local": SimpleNamespace(site="t.local"),
				},
			),
			patch("netryx.tenant_api.guards.frappe.get_single", return_value=fake_doc),
		):
			return get_entitlement_snapshot()

	def test_entitlement_suspended_and_expired_fail_closed(self):
		for st in ("Suspended", "Expired"):
			snap = self._snapshot_for(st, ["Dashboard", "Chat"])
			self.assertEqual(snap["modules"], [])
			self.assertEqual(snap["entitlement_mode"], "restricted")

	def test_entitlement_explicit_modules_only(self):
		snap = self._snapshot_for("Active", ["Dashboard", "To Do"])
		self.assertEqual(snap["modules"], ["Dashboard", "To Do"])
		self.assertEqual(snap["entitlement_mode"], "explicit")

	def test_entitlement_active_empty_allows_all_per_schema(self):
		snap = self._snapshot_for("Active", [])
		self.assertEqual(snap["modules"], list(ALL_MODULES))
		self.assertEqual(snap["entitlement_mode"], "all_included")

	def test_entitlement_unconfigured_empty_uses_explicit_baseline_only(self):
		snap = self._snapshot_for("Not Configured", [])
		self.assertEqual(snap["modules"], list(DEFAULT_UNCONFIGURED_MODULES))
		self.assertNotIn("Chat", snap["modules"])
		self.assertEqual(snap["entitlement_mode"], "default_unconfigured")

	def test_chat_search_employees_requires_tenant_user_guard(self):
		with patch(
			"netryx.chat_api.require_authenticated_tenant_user",
			side_effect=frappe.PermissionError("Only internal system users can access Netryx."),
		):
			with self.assertRaises(frappe.PermissionError):
				search_employees("test")

	def test_audit_write_failure_is_logged_not_swallowed(self):
		fake_doc = MagicMock()
		fake_doc.insert.side_effect = RuntimeError("DB down")
		with (
			patch.dict(
				frappe.__dict__,
				{
					"db": SimpleNamespace(
						table_exists=lambda *_a, **_k: True,
						exists=lambda *_a, **_k: True,
					),
					"session": SimpleNamespace(user="admin@t.local"),
					"flags": SimpleNamespace(get=lambda *_a, **_k: None, netryx_audit_write=None),
				},
			),
			patch("netryx.tenant_api.audit.frappe.get_doc", return_value=fake_doc),
			patch("netryx.tenant_api.audit.frappe.log_error") as mock_log,
		):
			record_admin_audit("Users", "User Created", "test")
			mock_log.assert_called_once()

	def test_module_routes_fixed(self):
		self.assertNotEqual(MODULES["Chat"]["route"], "/netryx")
		self.assertEqual(MODULES["Chat"]["route"], "/desk/chatroom")
		self.assertEqual(MODULES["Workflow & Approvals"]["route"], "/tenant#workflows")

	def test_engine_lock_rejects_non_engine_doctype(self):
		fake_sql = MagicMock()
		with (
			patch.dict(frappe.__dict__, {"db": SimpleNamespace(sql=fake_sql)}),
			patch("netryx.workflow_engine.engine._", side_effect=lambda m: m),
			patch("netryx.workflow_engine.engine.frappe.throw", side_effect=_throw),
		):
			with self.assertRaises(frappe.PermissionError):
				_lock("User", "Administrator")
			fake_sql.assert_not_called()

	def test_legacy_perform_workflow_action_rejects_disallowed_action(self):
		fake_wa = SimpleNamespace(
			status="Open",
			reference_doctype="ToDo",
			reference_name="TODO-001",
		)
		fake_ref = SimpleNamespace(doctype="ToDo", name="TODO-001")
		with (
			patch("netryx.tenant_api.workflows.require_tenant_admin"),
			patch("netryx.tenant_api.workflows.require_active_entitlement"),
			patch("netryx.tenant_api.workflows._available_workflow_doctypes", return_value=["ToDo"]),
			patch("netryx.tenant_api.workflows._", side_effect=lambda m: m),
			patch("netryx.tenant_api.workflows.frappe.throw", side_effect=_throw),
			patch.dict(frappe.__dict__, {"db": SimpleNamespace(exists=lambda *_a, **_k: True)}),
			patch(
				"netryx.tenant_api.workflows.frappe.get_doc",
				side_effect=lambda dt, _name: fake_wa if dt == "Workflow Action" else fake_ref,
			),
			patch("netryx.tenant_api.workflows.get_transitions", return_value=[{"action": "Approve"}]),
			patch("netryx.tenant_api.workflows.apply_workflow") as mock_apply,
		):
			with self.assertRaises(frappe.PermissionError):
				perform_workflow_action("WA-001", "ForceDelete")
			mock_apply.assert_not_called()


if __name__ == "__main__":
	unittest.main()
