"""Site-independent regression tests for Phase P0 Tenant Admin security & stability hardening."""

from __future__ import annotations

import io
import json
import threading
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx import api as shared_api
from netryx.customization import persistence
from netryx.tenant_api import (
	apps,
	branding,
	dashboard,
	guards,
	inventory,
	masters,
	notifications,
	roles,
	settings,
	users,
	workflow_center,
	workflows,
)
from netryx.tenant_api.entitlement_policy import is_write_allowed


def _throw(message, exc_type=frappe.ValidationError, **_kwargs):
	raise exc_type(message)


class _FakeLock:
	def __init__(self, acquire_result: bool = True, log: list[str] | None = None, key: str = ""):
		self._result = acquire_result
		self.log = log if log is not None else []
		self.key = key
		self.acquired = False
		self.released = False

	def acquire(self, blocking: bool = True):
		self.log.append(f"acquire:{self.key}")
		self.acquired = self._result
		return self._result

	def release(self):
		self.log.append(f"release:{self.key}")
		self.released = True


class TestP0SecurityHardening(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls._patches = [
			patch("frappe.throw", side_effect=_throw),
			patch("netryx.tenant_api.guards._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.branding._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.roles._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.users._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.masters._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.inventory._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.settings._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.apps._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.notifications._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.workflow_center._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.workflows._", side_effect=lambda m, *a, **k: m),
			patch("netryx.customization.persistence._", side_effect=lambda m, *a, **k: m),
		]
		for p in cls._patches:
			p.start()
			cls.addClassCleanup(p.stop)

	# ------------------------------------------------------------------
	# Group A: Runtime entitlement enforcement
	# ------------------------------------------------------------------

	def test_is_write_allowed_policy(self):
		self.assertTrue(is_write_allowed("Active"))
		self.assertTrue(is_write_allowed("Not Configured"))
		for blocked in ("Suspended", "Expired", "Pending", "", None, 123):
			with self.subTest(status=blocked):
				self.assertFalse(is_write_allowed(blocked))

	def test_require_active_entitlement_rules(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		super_ctx = {"user": "super@t.local", "role_mode": "super"}

		with patch.object(
			guards,
			"get_entitlement_snapshot",
			return_value={"status": "Suspended", "entitlement_mode": "restricted"},
		):
			self.assertIs(guards.require_active_entitlement(super_ctx, action="edit"), super_ctx)
			with self.assertRaises(frappe.PermissionError):
				guards.require_active_entitlement(admin_ctx, action="edit")

		with patch.object(
			guards,
			"get_entitlement_snapshot",
			return_value={"status": "Expired", "entitlement_mode": "restricted"},
		):
			with self.assertRaises(frappe.PermissionError):
				guards.require_active_entitlement(admin_ctx, action="edit")

		with patch.object(
			guards,
			"get_entitlement_snapshot",
			return_value={"status": "Unknown", "entitlement_mode": "invalid_status"},
		):
			with self.assertRaises(frappe.PermissionError):
				guards.require_active_entitlement(admin_ctx, action="edit")

		for mode, status in (
			("missing", "Not Configured"),
			("default_unconfigured", "Not Configured"),
			("all_included", "Active"),
			("explicit", "Active"),
		):
			with patch.object(
				guards,
				"get_entitlement_snapshot",
				return_value={"status": status, "entitlement_mode": mode},
			):
				self.assertIs(guards.require_active_entitlement(admin_ctx, action="edit"), admin_ctx)

	def test_write_endpoints_block_suspended_tenant(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		staff_ctx = {"user": "staff@t.local", "role_mode": "staff"}
		suspended = {"status": "Suspended", "entitlement_mode": "restricted"}

		calls = [
			(masters, "require_tenant_admin", admin_ctx, lambda: masters.save_master("customer", {})),
			(masters, "require_tenant_admin", admin_ctx, lambda: masters.set_master_status("customer", "C-1", "Inactive")),
			(inventory, "require_tenant_admin", admin_ctx, lambda: inventory.create_stock_transfer("W1", "W2", [])),
			(inventory, "require_tenant_admin", admin_ctx, lambda: inventory.submit_stock_transfer("ST-1")),
			(inventory, "require_tenant_admin", admin_ctx, lambda: inventory.cancel_stock_transfer("ST-1")),
			(inventory, "require_tenant_admin", admin_ctx, lambda: inventory.create_stock_adjustment("W1", "Count", "Increase", "r", [])),
			(inventory, "require_tenant_admin", admin_ctx, lambda: inventory.submit_stock_adjustment("SA-1")),
			(inventory, "require_tenant_admin", admin_ctx, lambda: inventory.cancel_stock_adjustment("SA-1")),
			(workflow_center, "require_tenant_admin", admin_ctx, lambda: workflow_center.create_workflow({})),
			(workflow_center, "require_tenant_admin", admin_ctx, lambda: workflow_center.update_workflow("WF-1", {})),
			(workflow_center, "require_tenant_admin", admin_ctx, lambda: workflow_center.activate_workflow("WF-1")),
			(workflow_center, "require_tenant_admin", admin_ctx, lambda: workflow_center.deactivate_workflow("WF-1")),
			(workflow_center, "require_tenant_admin", admin_ctx, lambda: workflow_center.duplicate_workflow("WF-1")),
			(workflow_center, "require_tenant_admin", admin_ctx, lambda: workflow_center.delete_workflow("WF-1")),
			(workflow_center, "require_tenant_admin", admin_ctx, lambda: workflow_center.update_approval_matrix("Sales Order", [])),
			(workflow_center, "require_tenant_member", staff_ctx, lambda: workflow_center.approve_workflow("T-1")),
			(workflow_center, "require_tenant_admin", admin_ctx, lambda: workflow_center.reassign_approval("u@t.local", "reason", task="T-1")),
			(workflow_center, "require_tenant_admin", admin_ctx, lambda: workflow_center.run_escalation_check()),
			(workflows, "require_tenant_admin", admin_ctx, lambda: workflows.save_workflow("W", "ToDo")),
			(workflows, "require_tenant_admin", admin_ctx, lambda: workflows.toggle_workflow("W", 1)),
			(workflows, "require_tenant_admin", admin_ctx, lambda: workflows.perform_workflow_action("WA-1", "Approve")),
			(roles, "require_tenant_admin", admin_ctx, lambda: roles.create_role("Buyer")),
			(roles, "require_tenant_admin", admin_ctx, lambda: roles.update_role("Buyer")),
			(roles, "require_tenant_admin", admin_ctx, lambda: roles.toggle_role_status("Buyer", 1)),
			(roles, "require_tenant_admin", admin_ctx, lambda: roles.update_role_permission("Buyer", "ToDo", "read", 1)),
			(settings, "require_tenant_admin", admin_ctx, lambda: settings.save_settings({"business_name": "X"})),
			(branding, "require_tenant_admin", admin_ctx, lambda: branding.save_branding(business_name="X")),
			(branding, "require_tenant_admin", admin_ctx, lambda: branding.upload_branding_asset("logo")),
			(apps, "require_tenant_admin", admin_ctx, lambda: apps.update_app_preferences("Dashboard", 1, 0)),
			(apps, "require_tenant_admin", admin_ctx, lambda: apps.assign_app_users("Dashboard", [])),
			(notifications, "require_tenant_member", admin_ctx, lambda: notifications.save_notification_preferences()),
			(users, "require_tenant_admin", admin_ctx, lambda: users.create_user("A", "a@t.local", "password123")),
			(users, "require_tenant_admin", admin_ctx, lambda: users.update_user("a@t.local", first_name="B")),
			(users, "require_tenant_admin", admin_ctx, lambda: users.set_user_status("a@t.local", 0)),
			(users, "require_tenant_admin", admin_ctx, lambda: users.add_user_permission("a@t.local", "Company", "C")),
			(users, "require_tenant_admin", admin_ctx, lambda: users.remove_user_permission("UP-1")),
			(persistence, "require_customization_admin", admin_ctx, lambda: persistence.save_form_customization({}, expected_version=0, change_summary="test")),
			(persistence, "require_customization_admin", admin_ctx, lambda: persistence.restore_customization_version("Netryx Customer", 1, expected_version=0)),
		]

		with patch.object(guards, "get_entitlement_snapshot", return_value=suspended):
			for mod, guard_name, ctx_val, fn in calls:
				with self.subTest(call=f"{mod.__name__}.{guard_name}"):
					with patch.object(mod, guard_name, return_value=ctx_val):
						with self.assertRaises(frappe.PermissionError):
							fn()

	# ------------------------------------------------------------------
	# Group B & E: Last Tenant Admin protection & user seat-quota lock
	# ------------------------------------------------------------------

	def test_assert_not_last_active_tenant_admin(self):
		# Non-admin user is never blocked
		with patch.object(guards.frappe, "get_roles", return_value=["Netryx Tenant Staff"]):
			guards.assert_not_last_active_tenant_admin("staff@t.local")

		# Sole active Tenant Admin is blocked
		with (
			patch.object(guards.frappe, "get_roles", return_value=["Netryx Tenant Admin"]),
			patch.object(guards, "list_tenant_user_names", return_value=["admin1@t.local", "staff@t.local"]),
			patch.object(guards.frappe, "get_all", return_value=[]),
		):
			with self.assertRaises(frappe.ValidationError):
				guards.assert_not_last_active_tenant_admin("admin1@t.local")

		# Allowed when another active Tenant Admin exists
		with (
			patch.object(guards.frappe, "get_roles", return_value=["Netryx Tenant Admin"]),
			patch.object(guards, "list_tenant_user_names", return_value=["admin1@t.local", "admin2@t.local"]),
			patch.object(guards.frappe, "get_all", return_value=["admin2@t.local"]),
		):
			guards.assert_not_last_active_tenant_admin("admin1@t.local")

	def test_delete_my_account_blocks_last_active_tenant_admin(self):
		lock_log: list[str] = []
		fake_lock = _FakeLock(True, lock_log, "netryx:create-user:t.local")
		locked_snap = (
			{"admin1@t.local": 1, "staff@t.local": 1},
			{"admin1@t.local": {"Netryx Tenant Admin"}, "staff@t.local": {"Netryx Tenant Staff"}},
			[],
		)
		with (
			patch.object(shared_api, "_current_user_doc"),
			patch.dict(
				frappe.__dict__,
				{
					"session": SimpleNamespace(user="admin1@t.local"),
					"local": SimpleNamespace(site="t.local", login_manager=MagicMock()),
					"cache": SimpleNamespace(lock=lambda key, **_kw: fake_lock),
				},
			),
			patch.object(shared_api, "refresh_user_management_snapshot"),
			patch.object(shared_api, "read_locked_user_role_snapshot", return_value=locked_snap) as mock_snap,
			patch.object(guards.frappe, "get_roles", side_effect=AssertionError("must not read cached roles")),
			patch.object(shared_api.frappe, "delete_doc") as mock_delete,
		):
			with self.assertRaises(frappe.ValidationError):
				shared_api.delete_my_account("secret123", "DELETE MY ACCOUNT")
			mock_snap.assert_called_once_with(include_admin=True)
			mock_delete.assert_not_called()
		self.assertEqual(lock_log, ["acquire:netryx:create-user:t.local", "release:netryx:create-user:t.local"])

	def test_set_user_status_uses_shared_lock_and_blocks_quota_overflow_and_last_admin(self):
		lock_keys: list[str] = []
		events: list[str] = []

		def _make_lock(key, **_kw):
			lock_keys.append(key)
			return _FakeLock(True, events, key)

		disabled_doc = SimpleNamespace(name="staff@t.local", email="staff@t.local", enabled=0, save=MagicMock())
		snap_disabled = (
			{"admin1@t.local": 1, "staff@t.local": 0},
			{"admin1@t.local": {"Netryx Tenant Admin"}, "staff@t.local": {"Netryx Tenant Staff"}},
			[],
		)
		active_ent = {"status": "Active", "entitlement_mode": "all_included", "user_limit": 10, "modules": []}
		with (
			patch.object(users, "require_tenant_admin", return_value={"user": "admin1@t.local", "role_mode": "admin"}),
			patch.object(users, "require_active_entitlement"),
			patch.object(users, "assert_manageable_tenant_user"),
			patch.dict(
				frappe.__dict__,
				{
					"local": SimpleNamespace(site="t.local"),
					"cache": SimpleNamespace(lock=_make_lock),
				},
			),
			patch.object(users, "refresh_user_management_snapshot"),
			patch.object(users, "read_locked_user_role_snapshot", return_value=snap_disabled),
			patch.object(users, "get_entitlement_snapshot", return_value=active_ent),
			patch.object(users.frappe, "get_doc", return_value=disabled_doc),
			patch.object(users, "_enforce_active_user_limit", side_effect=frappe.ValidationError("Limit reached")) as mock_quota,
		):
			with self.assertRaises(frappe.ValidationError):
				users.set_user_status("staff@t.local", 1)
			mock_quota.assert_called_once_with(for_update=True, snapshot=snap_disabled, entitlement=active_ent)
			disabled_doc.save.assert_not_called()
		self.assertEqual(lock_keys, ["netryx:create-user:t.local"])
		self.assertEqual(events, ["acquire:netryx:create-user:t.local", "release:netryx:create-user:t.local"])

		# Deactivating last active Tenant Admin by Super Admin is also blocked under lock
		admin_doc = SimpleNamespace(name="admin1@t.local", email="admin1@t.local", enabled=1, save=MagicMock())
		snap_admin = (
			{"admin1@t.local": 1},
			{"admin1@t.local": {"Netryx Tenant Admin"}},
			[],
		)
		with (
			patch.object(users, "require_tenant_admin", return_value={"user": "Administrator", "role_mode": "super"}),
			patch.object(users, "require_active_entitlement"),
			patch.object(users, "assert_manageable_tenant_user"),
			patch.object(users, "acquire_user_management_lock", return_value=nullcontext()),
			patch.object(users, "refresh_user_management_snapshot"),
			patch.object(users, "read_locked_user_role_snapshot", return_value=snap_admin),
			patch.object(users, "get_entitlement_snapshot", return_value=active_ent),
			patch.object(users, "validate_assignable_roles", return_value=["Netryx Tenant Staff"]),
			patch.object(users.frappe, "db", SimpleNamespace(exists=lambda *_a, **_kw: True)),
			patch.object(users.frappe, "get_doc", return_value=admin_doc),
			patch.object(users, "assert_not_last_active_tenant_admin", side_effect=frappe.ValidationError("Last admin")) as mock_last,
		):
			with self.assertRaises(frappe.ValidationError):
				users.set_user_status("admin1@t.local", 0)
			mock_last.assert_called_once_with("admin1@t.local", for_update=True, snapshot=snap_admin)
			admin_doc.save.assert_not_called()

	def test_concurrent_reactivation_respects_seat_quota_under_lock(self):
		mutex = threading.Lock()
		active_state = {"count": 1}
		results: list[str] = []

		class _RealMutexLock:
			def acquire(self, blocking=True):
				return mutex.acquire(blocking=blocking)

			def release(self):
				mutex.release()

		def _fake_quota(**_kw):
			if active_state["count"] >= 2:
				raise frappe.ValidationError("Active user limit reached")

		def _worker(user_name: str):
			doc = SimpleNamespace(name=user_name, email=user_name, enabled=0)
			def _save(**_kw):
				doc.enabled = 1
				active_state["count"] += 1
			doc.save = _save
			snap = (
				{"admin@t.local": 1, user_name: 0},
				{"admin@t.local": {"Netryx Tenant Admin"}, user_name: {"Netryx Tenant Staff"}},
				[],
			)
			with (
				patch.object(users, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}),
				patch.object(users, "require_active_entitlement"),
				patch.object(users, "assert_manageable_tenant_user"),
				patch.dict(
					frappe.__dict__,
					{
						"local": SimpleNamespace(site="t.local"),
						"cache": SimpleNamespace(lock=lambda *_a, **_kw: _RealMutexLock()),
						"db": SimpleNamespace(commit=lambda: None),
					},
				),
				patch.object(users, "refresh_user_management_snapshot"),
				patch.object(users, "read_locked_user_role_snapshot", return_value=snap),
				patch.object(users, "get_entitlement_snapshot", return_value={"status": "Active", "entitlement_mode": "all_included", "user_limit": 2, "modules": []}),
				patch.object(users.frappe, "get_doc", return_value=doc),
				patch.object(users, "_enforce_active_user_limit", side_effect=_fake_quota),
				patch.object(users, "record_admin_audit"),
			):
				try:
					users.set_user_status(user_name, 1)
					results.append("ok")
				except frappe.ValidationError:
					results.append("blocked")

		t1 = threading.Thread(target=_worker, args=("u1@t.local",))
		t2 = threading.Thread(target=_worker, args=("u2@t.local",))
		t1.start()
		t2.start()
		t1.join()
		t2.join()
		self.assertEqual(sorted(results), ["blocked", "ok"])
		self.assertEqual(active_state["count"], 2)

	def test_update_user_blocks_demoting_last_active_tenant_admin(self):
		admin_doc = SimpleNamespace(
			name="admin1@t.local",
			email="admin1@t.local",
			enabled=1,
			roles=[SimpleNamespace(role="Netryx Tenant Admin")],
			save=MagicMock(),
		)
		snap_admin = (
			{"admin1@t.local": 1},
			{"admin1@t.local": {"Netryx Tenant Admin"}},
			[],
		)
		active_ent = {"status": "Active", "entitlement_mode": "all_included", "user_limit": 10, "modules": []}
		with (
			patch.object(users, "require_tenant_admin", return_value={"user": "Administrator", "role_mode": "super"}),
			patch.object(users, "require_active_entitlement"),
			patch.object(users, "assert_manageable_tenant_user"),
			patch.object(users, "acquire_user_management_lock", return_value=nullcontext()),
			patch.object(users, "refresh_user_management_snapshot"),
			patch.object(users, "read_locked_user_role_snapshot", return_value=snap_admin),
			patch.object(users, "get_entitlement_snapshot", return_value=active_ent),
			patch.object(users, "validate_assignable_roles", return_value=["Netryx Tenant Staff"]),
			patch.object(users.frappe, "db", SimpleNamespace(exists=lambda *_a, **_kw: True)),
			patch.object(users.frappe, "get_doc", return_value=admin_doc),
			patch.object(users, "assert_not_last_active_tenant_admin", side_effect=frappe.ValidationError("Last admin")) as mock_last,
		):
			with self.assertRaises(frappe.ValidationError):
				users.update_user("admin1@t.local", role="Netryx Tenant Staff")
			mock_last.assert_called_once_with("admin1@t.local", for_update=True, snapshot=snap_admin)
			admin_doc.save.assert_not_called()

	def test_locked_snapshot_uses_canonical_order_and_bypasses_role_cache(self):
		sql_calls: list[str] = []

		def _fake_sql(query, values=None, as_dict=False, pluck=False):
			sql_calls.append(" ".join(query.split()))
			if "`tabRole`" in query:
				return ["Buyer"]
			if "`tabUser`" in query:
				return [
					{"name": "admin1@t.local", "enabled": 1},
					{"name": "admin2@t.local", "enabled": 0},
				]
			if "`tabHas Role`" in query:
				return [
					{"parent": "admin1@t.local", "role": "Netryx Tenant Admin"},
					{"parent": "admin2@t.local", "role": "Netryx Tenant Admin"},
				]
			raise AssertionError(f"Unexpected SQL: {query}")

		fake_db = SimpleNamespace(table_exists=lambda _t: True, sql=_fake_sql)
		with (
			patch.dict(frappe.__dict__, {"db": fake_db}),
			patch.object(guards.frappe, "get_roles", side_effect=AssertionError("must bypass role cache")),
		):
			snap = guards.read_locked_user_role_snapshot()
			with self.assertRaises(frappe.ValidationError):
				guards.assert_not_last_active_tenant_admin("admin1@t.local", for_update=True, snapshot=snap)

		self.assertEqual(len(sql_calls), 3)
		self.assertIn("`tabRole`", sql_calls[0])
		self.assertIn("FOR UPDATE", sql_calls[0])
		self.assertIn("`tabUser`", sql_calls[1])
		self.assertIn("ORDER BY name FOR UPDATE", sql_calls[1])
		self.assertIn("`tabHas Role`", sql_calls[2])
		self.assertIn("ORDER BY parent, name FOR UPDATE", sql_calls[2])

	def test_acquire_user_management_lock_does_not_commit(self):
		fake_lock = _FakeLock(True, [], "netryx:create-user:t.local")
		mock_commit = MagicMock()
		with patch.dict(
			frappe.__dict__,
			{
				"local": SimpleNamespace(site="t.local"),
				"cache": SimpleNamespace(lock=lambda *_a, **_kw: fake_lock),
				"db": SimpleNamespace(commit=mock_commit),
			},
		):
			with self.assertRaises(RuntimeError):
				with guards.acquire_user_management_lock():
					raise RuntimeError("boom")
		mock_commit.assert_not_called()
		self.assertTrue(fake_lock.acquired)
		self.assertTrue(fake_lock.released)

	def test_toctou_suspension_after_prelock_check_blocks_user_mutations(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		active_ent = {"status": "Active", "entitlement_mode": "all_included", "user_limit": 10, "modules": []}
		suspended_ent = {"status": "Suspended", "entitlement_mode": "restricted", "user_limit": 10, "modules": []}
		snap = (
			{"admin@t.local": 1, "staff@t.local": 1},
			{"admin@t.local": {"Netryx Tenant Admin"}, "staff@t.local": {"Netryx Tenant Staff"}},
			[],
		)

		def _ent_seq(*, for_update=False):
			# Pre-lock check (for_update=False) sees Active; locked revalidation sees Suspended!
			return suspended_ent if for_update else active_ent

		with (
			patch.object(users, "require_tenant_admin", return_value=admin_ctx),
			patch.object(guards, "get_entitlement_snapshot", side_effect=_ent_seq),
			patch.object(users, "get_entitlement_snapshot", side_effect=_ent_seq),
			patch.object(users, "assert_manageable_tenant_user"),
			patch.object(users, "acquire_user_management_lock", return_value=nullcontext()),
			patch.object(users, "refresh_user_management_snapshot"),
			patch.object(users, "read_locked_user_role_snapshot", return_value=snap),
			patch.object(users, "validate_assignable_roles", return_value=["Netryx Tenant Staff"]),
			patch.object(users, "validate_email_address"),
			patch.object(users.frappe, "db", SimpleNamespace(exists=lambda dt, *_a: dt == "Role", sql=lambda *_a, **_k: [])),
			patch.object(users.frappe, "get_doc") as mock_get_doc,
		):
			with self.subTest(op="create_user"):
				with self.assertRaises(frappe.PermissionError):
					users.create_user("New", "new@t.local", "password123")
			with self.subTest(op="update_user"):
				with self.assertRaises(frappe.PermissionError):
					users.update_user("staff@t.local", first_name="Renamed")
			with self.subTest(op="set_user_status"):
				with self.assertRaises(frappe.PermissionError):
					users.set_user_status("staff@t.local", 0)
			mock_get_doc.assert_not_called()

	def test_toctou_platform_promotion_after_prelock_check_blocks_mutations(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		active_ent = {"status": "Active", "entitlement_mode": "all_included", "user_limit": 10, "modules": []}
		for platform_role in ("System Manager", "Netryx Super Admin"):
			promoted_snap = (
				{"admin@t.local": 1, "staff@t.local": 1},
				{"admin@t.local": {"Netryx Tenant Admin"}, "staff@t.local": {"Netryx Tenant Staff", platform_role}},
				[],
			)
			with (
				self.subTest(platform_role=platform_role),
				patch.object(users, "require_tenant_admin", return_value=admin_ctx),
				patch.object(guards, "get_entitlement_snapshot", return_value=active_ent),
				patch.object(users, "get_entitlement_snapshot", return_value=active_ent),
				# Pre-lock check passed before concurrent promotion occurred
				patch.object(users, "assert_manageable_tenant_user"),
				patch.object(users, "acquire_user_management_lock", return_value=nullcontext()),
				patch.object(users, "refresh_user_management_snapshot"),
				patch.object(users, "read_locked_user_role_snapshot", return_value=promoted_snap),
				patch.object(users.frappe, "get_doc") as mock_get_doc,
			):
				with self.assertRaises(frappe.PermissionError):
					users.update_user("staff@t.local", first_name="Hacked")
				with self.assertRaises(frappe.PermissionError):
					users.set_user_status("staff@t.local", 0)
				mock_get_doc.assert_not_called()

	# ------------------------------------------------------------------
	# Group C: Branding upload security
	# ------------------------------------------------------------------

	def test_branding_asset_url_rejects_traversal_and_unsafe_paths(self):
		for good in ("", "/files/logo.png", "/assets/netryx/images/icon.png", "/files/my%20brand.webp", "/files/fav.ico"):
			with self.subTest(good=good):
				self.assertTrue(branding._is_safe_asset_url(good))

		for bad in (
			"/files/../secret.png",
			"/files/%2e%2e/secret.png",
			"/files/%252e%252e/secret.png",
			"/files/sub\\evil.png",
			"/files/evil.svg",
			"/files/logo.png?x=1",
			"/files/logo.png#frag",
			"/files//logo.png",
			"/files/logo.png\x00.jpg",
			"https://evil.example/logo.png",
			"/private/files/logo.png",
		):
			with self.subTest(bad=bad):
				self.assertFalse(branding._is_safe_asset_url(bad))

	def test_branding_content_signature_and_mime_validation(self):
		from PIL import Image

		def _real_img_bytes(fmt: str) -> bytes:
			buf = io.BytesIO()
			img = Image.new("RGBA", (8, 8), (253, 112, 4, 255))
			if fmt == "ICO":
				img.save(buf, format="ICO", sizes=[(8, 8)])
			elif fmt == "JPEG":
				img.convert("RGB").save(buf, format="JPEG")
			else:
				img.save(buf, format=fmt)
			return buf.getvalue()

		branding._validate_image_content(_real_img_bytes("PNG"), ".png", "image/png", "logo")
		branding._validate_image_content(_real_img_bytes("JPEG"), ".jpg", "image/jpeg", "logo")
		branding._validate_image_content(_real_img_bytes("WEBP"), ".webp", "image/webp", "logo")
		branding._validate_image_content(_real_img_bytes("ICO"), ".ico", "image/x-icon", "favicon")

		# Spoofed SVG / HTML / wrong bytes / wrong MIME
		for content, ext, mime, kind in (
			(b"<svg xmlns='http://www.w3.org/2000/svg'></svg>", ".png", "image/png", "logo"),
			(b"<?xml version='1.0'?><svg></svg>", ".ico", "image/x-icon", "favicon"),
			(b"\x89PNG\r\n\x1a\n<script>alert(1)</script>", ".png", "image/png", "logo"),
			(b"not a real png file", ".png", "image/png", "logo"),
			(b"\x89PNG\r\n\x1a\n" + b"\x00" * 16, ".png", "image/svg+xml", "logo"),
		):
			with self.subTest(ext=ext, mime=mime):
				with self.assertRaises(frappe.ValidationError):
					branding._validate_image_content(content, ext, mime, kind)

	def test_upload_branding_asset_rejects_traversal_filename(self):
		fake_upload = SimpleNamespace(
			filename="../evil.png",
			mimetype="image/png",
			stream=io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"\x00" * 16),
		)
		with (
			patch.object(branding, "require_tenant_admin", return_value={"user": "a@t.local", "role_mode": "admin"}),
			patch.object(branding, "require_active_entitlement"),
			patch.dict(
				frappe.__dict__,
				{
					"db": SimpleNamespace(exists=lambda *_a: True),
					"request": SimpleNamespace(files={"file": fake_upload}),
				},
			),
		):
			with self.assertRaises(frappe.ValidationError):
				branding.upload_branding_asset("logo")

	# ------------------------------------------------------------------
	# Group D: Immutable Stock Ledger permissions
	# ------------------------------------------------------------------

	def test_roles_blocks_granting_mutation_perms_on_stock_ledger_entry(self):
		with (
			patch.object(roles, "require_tenant_admin", return_value={"user": "a@t.local", "role_mode": "admin"}),
			patch.object(roles, "require_active_entitlement"),
			patch.object(roles, "_assert_tenant_manageable_role", return_value="Netryx Tenant Staff"),
			patch.object(roles, "_allowed_permission_doctypes", return_value=["Netryx Stock Ledger Entry"]),
			patch.object(roles, "setup_custom_perms") as mock_setup,
		):
			for ptype in ("write", "create", "delete", "if_owner"):
				with self.subTest(ptype=ptype):
					with self.assertRaises(frappe.PermissionError):
						roles.update_role_permission("Netryx Tenant Staff", "Netryx Stock Ledger Entry", ptype, 1)
			mock_setup.assert_not_called()

		# Read/export allowed & revoking stale write=0 allowed
		with (
			patch.object(roles, "require_tenant_admin", return_value={"user": "a@t.local", "role_mode": "admin"}),
			patch.object(roles, "require_active_entitlement"),
			patch.object(roles, "_assert_tenant_manageable_role", return_value="Netryx Tenant Staff"),
			patch.object(roles, "_allowed_permission_doctypes", return_value=["Netryx Stock Ledger Entry"]),
			patch.object(roles, "setup_custom_perms"),
			patch.object(roles.frappe, "db", SimpleNamespace(get_value=lambda *_a, **_k: "CDP-1", commit=lambda: None)),
			patch.object(roles, "update_permission_property") as mock_upd,
			patch.object(roles.frappe, "clear_cache"),
			patch.object(roles, "record_admin_audit"),
		):
			res_read = roles.update_role_permission("Netryx Tenant Staff", "Netryx Stock Ledger Entry", "read", 1)
			res_revoke = roles.update_role_permission("Netryx Tenant Staff", "Netryx Stock Ledger Entry", "write", 0)
			self.assertEqual(res_read["value"], 1)
			self.assertEqual(res_revoke["value"], 0)
			self.assertEqual(mock_upd.call_count, 2)

	def test_get_role_permissions_marks_stock_ledger_immutable(self):
		with (
			patch.object(roles, "require_tenant_admin", return_value={"user": "a@t.local", "role_mode": "admin"}),
			patch.object(roles, "_assert_tenant_manageable_role", return_value="Netryx Tenant Staff"),
			patch.object(roles, "_allowed_permission_doctypes", return_value=["Netryx Stock Ledger Entry", "Netryx Customer"]),
			patch.object(roles, "get_all_perms", return_value=[]),
		):
			result = roles.get_role_permissions("Netryx Tenant Staff")
		by_dt = {row["doctype"]: row for row in result["permissions"]}
		self.assertTrue(by_dt["Netryx Stock Ledger Entry"]["immutable"])
		self.assertNotIn("write", by_dt["Netryx Stock Ledger Entry"]["editable_ptypes"])
		self.assertNotIn("delete", by_dt["Netryx Stock Ledger Entry"]["editable_ptypes"])
		self.assertFalse(by_dt["Netryx Customer"]["immutable"])

	# ------------------------------------------------------------------
	# Group F: Dashboard activity actor scope
	# ------------------------------------------------------------------

	def test_dashboard_recent_activity_hides_platform_actors(self):
		comment_rows = [
			SimpleNamespace(
				name="C-1",
				subject="netryx_audit:Users",
				content=json.dumps({"category": "Users", "action": "User Created", "details": "Tenant actor", "actor": "admin@t.local"}),
				comment_email="admin@t.local",
				owner="admin@t.local",
				creation="2026-12-24 10:00:00",
			),
			SimpleNamespace(
				name="C-2",
				subject="netryx_audit:Settings",
				content=json.dumps({"category": "Settings", "action": "Platform Edit", "details": "Hidden", "actor": "Administrator"}),
				comment_email="Administrator",
				owner="Administrator",
				creation="2026-12-24 11:00:00",
			),
		]
		wf_rows = [
			SimpleNamespace(
				name="WL-1", action="Approved", actor="staff@t.local",
				reference_doctype="Purchase Order", reference_name="PO-1", workflow_name="PO", creation="2026-12-24 10:30:00",
			),
			SimpleNamespace(
				name="WL-2", action="Escalated", actor="Administrator",
				reference_doctype="Purchase Order", reference_name="PO-2", workflow_name="PO", creation="2026-12-24 11:30:00",
			),
			SimpleNamespace(
				name="WL-3", action="Reminder", actor="",
				reference_doctype="Purchase Order", reference_name="PO-3", workflow_name="PO", creation="2026-12-24 09:30:00",
			),
		]

		def _fake_get_all(doctype, **_kw):
			if doctype == "Comment":
				return comment_rows
			if doctype == "Netryx Approval Log":
				return wf_rows
			return []

		with (
			patch.object(
				dashboard.frappe,
				"db",
				SimpleNamespace(
					table_exists=lambda dt: dt in ("Comment", "Netryx Approval Log"),
					exists=lambda *_a, **_k: False,
				),
			),
			patch.object(dashboard.frappe, "get_all", side_effect=_fake_get_all),
		):
			items = dashboard._safe_recent_activity(["admin@t.local", "staff@t.local"])

		actors = [item["actor"] for item in items]
		self.assertNotIn("Administrator", actors)
		self.assertIn("admin@t.local", actors)
		self.assertIn("staff@t.local", actors)
		self.assertIn("Workflow Engine", actors)


if __name__ == "__main__":
	unittest.main()
