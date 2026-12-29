"""Regression tests for Phase 1 Security Hardening on main (010a023).

Zero database writes — uses isolated unit mocks covering Tenant Admin,
Tenant Staff, Website User, Super Admin, and Guest permission paths.
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx import chat_api
from netryx.tenant_admin.constants import MODULES
from netryx.tenant_api import audit, guards
from netryx.workflow_engine import engine
from netryx.workflow_engine.constants import REQUEST_DOCTYPE, TASK_DOCTYPE


class TestPhase1SecurityHardening(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if getattr(frappe, "cache", None) is None:
			def throw(message, exception=frappe.ValidationError, **_kwargs):
				raise exception(message)

			cls.patches = [
				patch("netryx.tenant_api.guards._", side_effect=lambda m, *a, **k: m),
				patch("netryx.tenant_api.audit._", side_effect=lambda m, *a, **k: m),
				patch("netryx.workflow_engine.engine._", side_effect=lambda m, *a, **k: m),
				patch("frappe.throw", side_effect=throw),
			]
			for p in cls.patches:
				p.start()
				cls.addClassCleanup(p.stop)

	# ------------------------------------------------------------------
	# Fix 1: guards.py — empty-entitlement fail-closed policy
	# ------------------------------------------------------------------
	def test_entitlement_missing_doctype_fails_closed(self):
		fake_db = SimpleNamespace(exists=lambda *_a: False)
		with patch.object(guards.frappe, "db", fake_db), patch.object(guards.frappe, "local", SimpleNamespace(site="t.localhost")):
			snap = guards.get_entitlement_snapshot()
		self.assertEqual(snap["modules"], [])
		self.assertEqual(snap["entitlement_mode"], "missing")
		self.assertEqual(snap["plan"], "Not Configured")

	def test_entitlement_suspended_and_expired_fail_closed(self):
		fake_db = SimpleNamespace(exists=lambda *_a: True)
		for bad_status in ("Suspended", "Expired"):
			doc = SimpleNamespace(get=lambda k, d=None, s=bad_status: {
				"status": s,
				"modules": [SimpleNamespace(module="Dashboard")],
				"plan": "Pro",
			}.get(k, d))
			with (
				patch.object(guards.frappe, "db", fake_db),
				patch.object(guards.frappe, "local", SimpleNamespace(site="t.localhost")),
				patch.object(guards.frappe, "get_single", return_value=doc),
			):
				snap = guards.get_entitlement_snapshot()
			self.assertEqual(snap["modules"], [])
			self.assertEqual(snap["entitlement_mode"], "restricted")

	def test_entitlement_active_empty_grants_all_modules_per_schema(self):
		"""Option B schema-aligned policy: Active + empty module table includes all 11 modules.

		Matches Netryx Tenant Entitlement DocType schema description for `modules`:
		"Leave empty to allow every module." (and Shagun-Dev canonical entitlement_policy.py).
		"""
		fake_db = SimpleNamespace(exists=lambda *_a: True)
		doc = SimpleNamespace(get=lambda k, d=None: {
			"status": "Active",
			"modules": [],
			"plan": "Enterprise",
		}.get(k, d))
		with (
			patch.object(guards.frappe, "db", fake_db),
			patch.object(guards.frappe, "local", SimpleNamespace(site="t.localhost")),
			patch.object(guards.frappe, "get_single", return_value=doc),
		):
			snap = guards.get_entitlement_snapshot()
		self.assertEqual(len(snap["modules"]), 11)
		self.assertEqual(snap["modules"], list(guards.ALL_MODULES))
		self.assertEqual(snap["entitlement_mode"], "all_included")

	def test_entitlement_unknown_and_blank_status_fail_closed(self):
		fake_db = SimpleNamespace(exists=lambda *_a: True)
		for bad_status in ("Pending", "Unknown", "", None):
			with self.subTest(status=repr(bad_status)):
				doc = SimpleNamespace(get=lambda k, d=None, s=bad_status: {
					"status": s,
					"modules": [SimpleNamespace(module="Dashboard")],
					"plan": "Pro",
				}.get(k, d))
				with (
					patch.object(guards.frappe, "db", fake_db),
					patch.object(guards.frappe, "local", SimpleNamespace(site="t.localhost")),
					patch.object(guards.frappe, "get_single", return_value=doc),
				):
					snap = guards.get_entitlement_snapshot()
				self.assertEqual(snap["modules"], [])
				self.assertEqual(snap["entitlement_mode"], "invalid_status")

	def test_entitlement_not_configured_explicit_modules_respected(self):
		fake_db = SimpleNamespace(exists=lambda *_a: True)
		doc = SimpleNamespace(get=lambda k, d=None: {
			"status": "Not Configured",
			"modules": [SimpleNamespace(module="Reports")],
		}.get(k, d))
		with (
			patch.object(guards.frappe, "db", fake_db),
			patch.object(guards.frappe, "local", SimpleNamespace(site="t.localhost")),
			patch.object(guards.frappe, "get_single", return_value=doc),
		):
			snap = guards.get_entitlement_snapshot()
		self.assertEqual(snap["modules"], ["Reports"])
		self.assertEqual(snap["entitlement_mode"], "explicit")

	def test_entitlement_not_configured_uses_explicit_baseline_not_all(self):
		fake_db = SimpleNamespace(exists=lambda *_a: True)
		doc = SimpleNamespace(get=lambda k, d=None: {"status": "Not Configured", "modules": []}.get(k, d))
		with (
			patch.object(guards.frappe, "db", fake_db),
			patch.object(guards.frappe, "local", SimpleNamespace(site="t.localhost")),
			patch.object(guards.frappe, "get_single", return_value=doc),
		):
			snap = guards.get_entitlement_snapshot()
		self.assertEqual(snap["modules"], list(guards.DEFAULT_UNCONFIGURED_MODULES))
		self.assertEqual(snap["entitlement_mode"], "default_unconfigured")
		self.assertLess(len(snap["modules"]), len(guards.ALL_MODULES))

	def test_entitlement_explicit_modules_respected(self):
		fake_db = SimpleNamespace(exists=lambda *_a: True)
		doc = SimpleNamespace(get=lambda k, d=None: {
			"status": "Active",
			"modules": [SimpleNamespace(module="Dashboard"), SimpleNamespace(module="To Do")],
			"plan": "Starter",
		}.get(k, d))
		with (
			patch.object(guards.frappe, "db", fake_db),
			patch.object(guards.frappe, "local", SimpleNamespace(site="t.localhost")),
			patch.object(guards.frappe, "get_single", return_value=doc),
		):
			snap = guards.get_entitlement_snapshot()
		self.assertEqual(snap["modules"], ["Dashboard", "To Do"])
		self.assertEqual(snap["entitlement_mode"], "explicit")

	# ------------------------------------------------------------------
	# Fix 2: chat_api.py — role & user_type enforcement
	# ------------------------------------------------------------------
	def _mock_user_env(self, user: str, *, enabled: int, user_type: str, roles: list[str]):
		fake_db = SimpleNamespace(
			get_value=lambda _dt, _name, _fields, as_dict=False: frappe._dict(
				name=user,
				enabled=enabled,
				user_type=user_type,
				full_name=user,
				first_name=user,
				last_name="",
				email=user,
				user_image="",
			),
			table_exists=lambda *_a: False,
		)
		return (
			patch.object(guards.frappe, "session", SimpleNamespace(user=user)),
			patch.object(guards.frappe, "db", fake_db),
			patch.object(guards.frappe, "get_roles", return_value=roles),
			patch.object(chat_api.frappe, "get_all", return_value=[frappe._dict(name="emp@example.com", full_name="Emp", user_image="")]),
		)

	def test_chat_blocks_guest_website_user_and_disabled_user(self):
		# Guest
		with (
			patch.object(guards.frappe, "session", SimpleNamespace(user="Guest")),
			patch.object(chat_api.frappe, "get_all") as mock_get_all,
		):
			with self.assertRaises(frappe.PermissionError):
				chat_api.search_employees()
			mock_get_all.assert_not_called()

		# Website User attempting System User enumeration
		p1, p2, p3, p4 = self._mock_user_env("web@example.com", enabled=1, user_type="Website User", roles=["Netryx Tenant Staff"])
		with p1, p2, p3, p4 as mock_get_all:
			with self.assertRaises(frappe.PermissionError):
				chat_api.search_employees()
			mock_get_all.assert_not_called()

		# Disabled System User
		p1, p2, p3, p4 = self._mock_user_env("disabled@example.com", enabled=0, user_type="System User", roles=["Netryx Tenant Admin"])
		with p1, p2, p3, p4 as mock_get_all:
			with self.assertRaises(frappe.PermissionError):
				chat_api.search_employees()
			mock_get_all.assert_not_called()

	def test_chat_allows_tenant_admin_staff_and_super_admin(self):
		personas = [
			("admin@example.com", ["Netryx Tenant Admin"]),
			("staff@example.com", ["Netryx Tenant Staff"]),
			("super@example.com", ["Netryx Super Admin"]),
		]
		for email, roles in personas:
			p1, p2, p3, p4 = self._mock_user_env(email, enabled=1, user_type="System User", roles=roles)
			with p1, p2, p3, p4:
				res = chat_api.search_employees("emp")
			self.assertEqual(len(res), 1)
			self.assertEqual(res[0]["email"], "emp@example.com")

	# ------------------------------------------------------------------
	# Fix 3: audit.py — non-silent failure logging with safe return
	# ------------------------------------------------------------------
	def test_audit_logs_errors_instead_of_silently_swallowing(self):
		fake_db = SimpleNamespace(
			table_exists=lambda _dt: True,
			exists=lambda *_a: True,
		)
		failing_doc = MagicMock()
		failing_doc.insert.side_effect = RuntimeError("DB write error")
		with (
			patch.object(audit.frappe, "db", fake_db),
			patch.object(audit.frappe, "session", SimpleNamespace(user="admin@example.com")),
			patch.object(audit.frappe, "flags", frappe._dict()),
			patch.object(audit.frappe, "get_doc", return_value=failing_doc),
			patch.object(audit.frappe, "log_error") as mock_log,
			patch.object(audit.frappe, "get_traceback", return_value="tb"),
		):
			ok = audit.record_admin_audit("Users", "User Created", "test")
		self.assertFalse(ok)
		mock_log.assert_called_once()

	def test_audit_returns_true_on_success_and_false_when_table_missing(self):
		fake_db_ok = SimpleNamespace(table_exists=lambda _dt: True, exists=lambda *_a: True)
		good_doc = MagicMock()
		with (
			patch.object(audit.frappe, "db", fake_db_ok),
			patch.object(audit.frappe, "session", SimpleNamespace(user="admin@example.com")),
			patch.object(audit.frappe, "flags", frappe._dict()),
			patch.object(audit.frappe, "get_doc", return_value=good_doc),
		):
			self.assertTrue(audit.record_admin_audit("Users", "User Created", "ok"))
			good_doc.insert.assert_called_once_with(ignore_permissions=True)

		fake_db_missing = SimpleNamespace(table_exists=lambda _dt: False)
		with patch.object(audit.frappe, "db", fake_db_missing):
			self.assertFalse(audit.record_admin_audit("Users", "User Created", "no table"))

	# ------------------------------------------------------------------
	# Fix 4: tenant_admin/constants.py — corrected navigation routes
	# ------------------------------------------------------------------
	def test_constants_chat_and_workflow_routes(self):
		self.assertEqual(MODULES["Chat"]["route"], "/desk/chatroom")
		self.assertNotEqual(MODULES["Chat"]["route"], "/netryx")
		self.assertEqual(MODULES["Workflow & Approvals"]["route"], "/tenant#workflows")
		self.assertNotEqual(MODULES["Workflow & Approvals"]["route"], "/tenant#approvals")

	# ------------------------------------------------------------------
	# Fix 5: workflow_engine/engine.py — _lock() allowlist validation
	# ------------------------------------------------------------------
	def test_workflow_lock_rejects_unallowlisted_doctypes_and_allows_engine_doctypes(self):
		fake_sql = MagicMock()
		with patch.object(engine.frappe, "db", SimpleNamespace(sql=fake_sql)):
			for bad_dt in ("User", "Netryx Customer", "Netryx Approval Request` WHERE 1=1; --"):
				with self.assertRaises(frappe.PermissionError):
					engine._lock(bad_dt, "DOC-1")
			fake_sql.assert_not_called()

			engine._lock(REQUEST_DOCTYPE, "REQ-1")
			engine._lock(TASK_DOCTYPE, "TSK-1")
			self.assertEqual(fake_sql.call_count, 2)


if __name__ == "__main__":
	unittest.main()
