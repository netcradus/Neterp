"""Site-independent regression tests for P0.2 safe snapshot refresh and create_user races."""

from __future__ import annotations

import unittest
from collections import deque
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx import api as shared_api
from netryx.tenant_api import guards, users


def _throw(message, exc_type=frappe.ValidationError, **_kwargs):
	raise exc_type(message)


class _AlwaysTruthyCallbackManager:
	"""Matches Frappe 16 CallbackManager: __bool__ is always True even when empty."""

	def __init__(self, items=()):
		self._items = deque(items)

	def __len__(self) -> int:
		return len(self._items)

	def __bool__(self) -> bool:
		return True


def _make_db(**overrides):
	base = {
		"transaction_writes": 0,
		"before_commit": _AlwaysTruthyCallbackManager(),
		"after_commit": _AlwaysTruthyCallbackManager(),
		"before_rollback": _AlwaysTruthyCallbackManager(),
		"after_rollback": _AlwaysTruthyCallbackManager(),
		"_disable_transaction_control": 0,
		"in_read_only_transaction": False,
		"rollback": MagicMock(),
	}
	base.update(overrides)
	return SimpleNamespace(**base)


class TestP02SnapshotRefreshAndCreateUser(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls._patches = [
			patch("frappe.throw", side_effect=_throw),
			patch("netryx.tenant_api.guards._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.users._", side_effect=lambda m, *a, **k: m),
		]
		for p in cls._patches:
			p.start()
			cls.addClassCleanup(p.stop)

	def test_clean_transaction_refreshes_snapshot_via_rollback(self):
		db = _make_db()
		flags = SimpleNamespace(in_test=False)
		with patch.dict(frappe.__dict__, {"db": db, "flags": flags}):
			guards.refresh_user_management_snapshot()
		db.rollback.assert_called_once_with()

	def test_dirty_transaction_skips_rollback_and_raises(self):
		db = _make_db(transaction_writes=1)
		flags = SimpleNamespace(in_test=False)
		with patch.dict(frappe.__dict__, {"db": db, "flags": flags}):
			with self.assertRaises(frappe.ValidationError):
				guards.refresh_user_management_snapshot()
		db.rollback.assert_not_called()

	def test_pending_commit_or_rollback_callbacks_prevent_rollback(self):
		flags = SimpleNamespace(in_test=False)
		for cb_name in ("before_commit", "after_commit", "before_rollback", "after_rollback"):
			with self.subTest(callback=cb_name):
				db = _make_db(**{cb_name: _AlwaysTruthyCallbackManager([lambda: None])})
				with patch.dict(frappe.__dict__, {"db": db, "flags": flags}):
					with self.assertRaises(frappe.ValidationError):
						guards.refresh_user_management_snapshot()
				db.rollback.assert_not_called()

	def test_disabled_transaction_control_prevents_rollback(self):
		db = _make_db(_disable_transaction_control=1)
		flags = SimpleNamespace(in_test=False)
		with patch.dict(frappe.__dict__, {"db": db, "flags": flags}):
			with self.assertRaises(frappe.ValidationError):
				guards.refresh_user_management_snapshot()
		db.rollback.assert_not_called()

	def test_read_only_transaction_prevents_rollback(self):
		db = _make_db(in_read_only_transaction=True)
		flags = SimpleNamespace(in_test=False)
		with patch.dict(frappe.__dict__, {"db": db, "flags": flags}):
			with self.assertRaises(frappe.ValidationError):
				guards.refresh_user_management_snapshot()
		db.rollback.assert_not_called()

	def test_active_savepoint_prevents_rollback(self):
		db = _make_db(active_savepoints=["sp_1"])
		flags = SimpleNamespace(in_test=False)
		with patch.dict(frappe.__dict__, {"db": db, "flags": flags}):
			with self.assertRaises(frappe.ValidationError):
				guards.refresh_user_management_snapshot()
		db.rollback.assert_not_called()

	def test_in_test_context_never_rolls_back_and_raises(self):
		db = _make_db()
		flags = SimpleNamespace(in_test=True)
		with patch.dict(frappe.__dict__, {"db": db, "flags": flags}):
			with self.assertRaises(frappe.ValidationError):
				guards.refresh_user_management_snapshot()
		db.rollback.assert_not_called()

	def test_missing_db_state_attrs_fail_closed(self):
		db = SimpleNamespace(rollback=MagicMock())
		flags = SimpleNamespace(in_test=False)
		with patch.dict(frappe.__dict__, {"db": db, "flags": flags}):
			with self.assertRaises(frappe.ValidationError):
				guards.refresh_user_management_snapshot()
		db.rollback.assert_not_called()

	def test_unsafe_refresh_never_proceeds_with_stale_snapshot_in_all_four_ops(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		active_ent = {"status": "Active", "entitlement_mode": "all_included", "user_limit": 10, "modules": []}
		dirty_db = _make_db(transaction_writes=1, exists=lambda dt, *_a: dt == "Role")
		flags = SimpleNamespace(in_test=False)

		with (
			patch.dict(frappe.__dict__, {"db": dirty_db, "flags": flags, "session": SimpleNamespace(user="staff@t.local"), "local": SimpleNamespace(site="t.local", login_manager=MagicMock())}),
			patch.object(users, "require_tenant_admin", return_value=admin_ctx),
			patch.object(users, "require_active_entitlement"),
			patch.object(users, "assert_manageable_tenant_user"),
			patch.object(users, "acquire_user_management_lock", return_value=nullcontext()),
			patch.object(users, "validate_assignable_roles", return_value=["Netryx Tenant Staff"]),
			patch.object(users, "validate_email_address"),
			patch.object(users, "get_entitlement_snapshot", return_value=active_ent),
			patch.object(users, "read_locked_user_role_snapshot", side_effect=AssertionError("stale snapshot must not be read")) as mock_u_snap,
			patch.object(shared_api, "_current_user_doc"),
			patch.object(shared_api, "acquire_user_management_lock", return_value=nullcontext()),
			patch.object(shared_api, "read_locked_user_role_snapshot", side_effect=AssertionError("stale snapshot must not be read")) as mock_a_snap,
		):
			for label, fn in (
				("create_user", lambda: users.create_user("New", "new@t.local", "password123")),
				("update_user", lambda: users.update_user("staff@t.local", first_name="Renamed")),
				("set_user_status", lambda: users.set_user_status("staff@t.local", 0)),
				("delete_my_account", lambda: shared_api.delete_my_account("oldpass!1", "DELETE MY ACCOUNT")),
			):
				with self.subTest(op=label):
					with self.assertRaises(frappe.ValidationError):
						fn()
			mock_u_snap.assert_not_called()
			mock_a_snap.assert_not_called()
			dirty_db.rollback.assert_not_called()

	def test_create_user_rechecks_duplicate_email_for_system_and_website_users_inside_lock(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		active_ent = {"status": "Active", "entitlement_mode": "all_included", "user_limit": 10, "modules": []}

		for user_label, target_email in (
			("system_user", "dup.sys@t.local"),
			("website_user", "dup.web@t.local"),
		):
			with self.subTest(collision=user_label):
				sql_calls: list[tuple[str, tuple]] = []
				call_order: list[str] = []

				def _fake_sql(query, values=None):
					sql_calls.append((query, values))
					call_order.append("dup_sql")
					return [(target_email,)]

				snap = (
					{"admin@t.local": 1} if user_label == "website_user" else {"admin@t.local": 1, target_email: 1},
					{"admin@t.local": {"Netryx Tenant Admin"}},
					[],
				)
				fake_db = SimpleNamespace(
					exists=lambda dt, *_a: dt == "Role",
					sql=_fake_sql,
				)
				with (
					patch.object(users, "require_tenant_admin", return_value=admin_ctx),
					patch.object(users, "require_active_entitlement"),
					patch.object(users, "validate_email_address"),
					patch.object(users, "validate_assignable_roles", return_value=["Netryx Tenant Staff"]),
					patch.object(users, "acquire_user_management_lock", return_value=nullcontext()),
					patch.object(users, "refresh_user_management_snapshot", side_effect=lambda: call_order.append("refresh")),
					patch.object(users, "read_locked_user_role_snapshot", side_effect=lambda: (call_order.append("snapshot"), snap)[1]),
					patch.object(users, "get_entitlement_snapshot", side_effect=lambda **_kw: (call_order.append("entitlement"), active_ent)[1]),
					patch.object(users.frappe, "db", fake_db),
					patch.object(users.frappe, "get_doc") as mock_get_doc,
				):
					with self.assertRaisesRegex(frappe.ValidationError, "already exists"):
						users.create_user("Dup", target_email, "password123")
					mock_get_doc.assert_not_called()

				# Refresh -> snapshot -> locked tabUser duplicate check (before entitlement lock)
				self.assertEqual(call_order, ["refresh", "snapshot", "dup_sql"])
				self.assertEqual(len(sql_calls), 1)
				self.assertIn("FOR UPDATE", sql_calls[0][0])
				self.assertEqual(sql_calls[0][1], (target_email, target_email))

	def test_create_user_revalidates_assigned_role_against_locked_snapshot(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		active_ent = {"status": "Active", "entitlement_mode": "all_included", "user_limit": 10, "modules": []}
		# Locked snapshot shows custom role "Buyer" is NO LONGER active.
		snap = (
			{"admin@t.local": 1},
			{"admin@t.local": {"Netryx Tenant Admin"}},
			[],
		)
		fake_db = SimpleNamespace(exists=lambda dt, *_a: dt == "Role", sql=lambda *_a, **_k: [])

		with (
			patch.object(users, "require_tenant_admin", return_value=admin_ctx),
			patch.object(users, "require_active_entitlement"),
			patch.object(users, "validate_email_address"),
			patch.object(users, "acquire_user_management_lock", return_value=nullcontext()),
			patch.object(users, "refresh_user_management_snapshot"),
			patch.object(users, "read_locked_user_role_snapshot", return_value=snap),
			patch.object(users, "get_entitlement_snapshot", return_value=active_ent),
			patch.object(users.frappe, "db", fake_db),
			# Pre-lock check allows "Buyer"; locked snapshot check (custom_roles=[]) must reject!
			patch.object(guards, "get_custom_tenant_roles", return_value=["Buyer"]),
			patch.object(users.frappe, "get_doc") as mock_get_doc,
		):
			with self.assertRaises(frappe.PermissionError):
				users.create_user("BuyerUser", "buyer@t.local", "password123", role="Buyer")
			mock_get_doc.assert_not_called()

	def test_create_user_preserves_canonical_lock_order_with_entitlement(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		active_ent = {"status": "Active", "entitlement_mode": "all_included", "user_limit": 10, "modules": []}
		snap = ({"admin@t.local": 1}, {"admin@t.local": {"Netryx Tenant Admin"}}, [])
		order: list[str] = []
		fake_db = SimpleNamespace(
			exists=lambda dt, *_a: dt == "Role",
			sql=lambda *_a, **_k: (order.append("dup_sql_for_update"), [])[1],
			commit=lambda: order.append("commit"),
		)
		fake_doc = MagicMock(name="new@t.local", email="new@t.local", full_name="New User")
		fake_doc.name = "new@t.local"
		fake_doc.email = "new@t.local"
		fake_doc.full_name = "New User"

		with (
			patch.object(users, "require_tenant_admin", return_value=admin_ctx),
			patch.object(users, "require_active_entitlement"),
			patch.object(users, "validate_email_address"),
			patch.object(users, "validate_assignable_roles", side_effect=lambda roles, custom_roles=None: (order.append(f"validate_role:locked={custom_roles is not None}"), ["Netryx Tenant Staff"])[1]),
			patch.object(users, "acquire_user_management_lock", return_value=nullcontext()),
			patch.object(users, "refresh_user_management_snapshot", side_effect=lambda: order.append("refresh")),
			patch.object(users, "read_locked_user_role_snapshot", side_effect=lambda: (order.append("snapshot"), snap)[1]),
			patch.object(users, "get_entitlement_snapshot", side_effect=lambda **_kw: (order.append("entitlement"), active_ent)[1]),
			patch.object(users, "_enforce_active_user_limit", side_effect=lambda **_kw: order.append("quota")),
			patch.object(users, "_sync_user_modules", return_value=[]),
			patch.object(users, "record_admin_audit"),
			patch.object(users.frappe, "db", fake_db),
			patch.object(users.frappe, "get_doc", return_value=fake_doc),
		):
			res = users.create_user("New", "new@t.local", "password123")

		self.assertEqual(res["name"], "new@t.local")
		self.assertEqual(
			order,
			[
				"validate_role:locked=False",
				"refresh",
				"snapshot",
				"validate_role:locked=True",
				"dup_sql_for_update",
				"entitlement",
				"quota",
				"commit",
			],
		)


if __name__ == "__main__":
	unittest.main()
