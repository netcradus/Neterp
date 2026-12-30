"""Site-independent tests for temporary password setup and mandatory first-login password change."""

from __future__ import annotations

import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx import api as shared_api
from netryx.tenant_api import auth, guards, users


def _throw(message, exc_type=frappe.ValidationError, **_kwargs):
	raise exc_type(message)


class TestTempPasswordFlow(unittest.TestCase):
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

	# ------------------------------------------------------------------
	# Password validation helper
	# ------------------------------------------------------------------

	def test_validate_password_value_rules(self):
		self.assertEqual(
			users._validate_password_value(
				"TempPass123",
				confirm_password="TempPass123",
				require_confirm=True,
				check_strength=True,
			),
			"TempPass123",
		)
		for pwd, confirm in (
			("", ""),
			("Short1", "Short1"),
			("alllowercase1", "alllowercase1"),
			("ALLUPPERCASE1", "ALLUPPERCASE1"),
			("NoDigitsHere", "NoDigitsHere"),
			("TempPass123", "Different123"),
			("A" * 513 + "a1", "A" * 513 + "a1"),
		):
			with self.subTest(pwd=pwd[:12], match=(pwd == confirm)):
				with self.assertRaises(frappe.ValidationError):
					users._validate_password_value(
						pwd,
						confirm_password=confirm,
						require_confirm=True,
						check_strength=True,
					)

	# ------------------------------------------------------------------
	# DefaultValue flag helpers
	# ------------------------------------------------------------------

	def test_flag_helpers_protect_system_accounts(self):
		fake_db = MagicMock()
		with patch.dict(frappe.__dict__, {"db": fake_db}):
			self.assertFalse(guards.is_password_change_required("Administrator"))
			self.assertFalse(guards.is_password_change_required("Guest"))
			self.assertFalse(guards.is_password_change_required(""))
			fake_db.sql.assert_not_called()

		with (
			patch("frappe.defaults.set_default") as mock_set,
			patch("frappe.defaults.clear_default") as mock_clear,
		):
			guards.set_password_change_required("Administrator", True)
			guards.set_password_change_required("Guest", True)
			mock_set.assert_not_called()
			mock_clear.assert_not_called()

			guards.set_password_change_required("staff@t.local", True)
			mock_set.assert_called_once_with(
				guards.MUST_CHANGE_PASSWORD_KEY, "1", parent="staff@t.local", parenttype="User"
			)

			guards.set_password_change_required("staff@t.local", False)
			mock_clear.assert_called_once_with(key=guards.MUST_CHANGE_PASSWORD_KEY, parent="staff@t.local")

	def test_batch_flag_lookup(self):
		fake_db = SimpleNamespace(sql=lambda *_a, **_k: [("staff1@t.local",), ("staff2@t.local",)])
		with patch.dict(frappe.__dict__, {"db": fake_db}):
			res = guards.get_password_change_required_map(["staff1@t.local", "Administrator", "staff2@t.local"])
		self.assertEqual(res, {"staff1@t.local", "staff2@t.local"})

	# ------------------------------------------------------------------
	# set_temporary_password
	# ------------------------------------------------------------------

	def test_set_temporary_password_success_and_no_secret_leak(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		snapshot = (
			{"admin@t.local": 1, "staff@t.local": 1},
			{
				"admin@t.local": {"Netryx Tenant Admin"},
				"staff@t.local": {"Netryx Tenant Staff"},
			},
			[],
		)
		fake_doc = SimpleNamespace(name="staff@t.local", email="staff@t.local")
		fake_db = MagicMock()
		secret = "TempSecret99!"

		with (
			patch.dict(frappe.__dict__, {"db": fake_db}),
			patch.object(users, "require_tenant_admin", return_value=admin_ctx),
			patch.object(users, "require_active_entitlement", return_value=admin_ctx),
			patch.object(users, "assert_manageable_tenant_user"),
			patch.object(users, "acquire_user_management_lock", return_value=nullcontext()),
			patch.object(users, "refresh_user_management_snapshot"),
			patch.object(users, "read_locked_user_role_snapshot", return_value=snapshot),
			patch.object(users, "assert_manageable_tenant_user_from_snapshot"),
			patch.object(users, "get_entitlement_snapshot", return_value={"status": "Active", "modules": ["Dashboard"]}),
			patch.object(users, "set_password_change_required") as mock_flag,
			patch.object(users, "record_admin_audit") as mock_audit,
			patch("frappe.get_doc", return_value=fake_doc),
			patch("frappe.utils.password.update_password") as mock_pw,
			patch("frappe.sessions.clear_sessions") as mock_clear_sessions,
		):
			res = users.set_temporary_password("staff@t.local", secret, secret)

		self.assertEqual(res, {"name": "staff@t.local", "email": "staff@t.local", "must_change_password": 1})
		self.assertNotIn(secret, str(res))
		mock_pw.assert_called_once_with(user="staff@t.local", pwd=secret, logout_all_sessions=False)
		mock_clear_sessions.assert_called_once_with(user="staff@t.local", keep_current=False, force=True)
		mock_flag.assert_called_once_with("staff@t.local", True)
		mock_audit.assert_called_once()
		self.assertNotIn(secret, str(mock_audit.call_args))
		fake_db.commit.assert_called_once()

	def test_set_temporary_password_blocks_self_peer_admin_and_suspended(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		with (
			patch.object(users, "require_tenant_admin", return_value=admin_ctx),
			patch.object(users, "require_active_entitlement", return_value=admin_ctx),
		):
			with self.assertRaises(frappe.ValidationError):
				users.set_temporary_password("admin@t.local", "TempPass123", "TempPass123")

		peer_snapshot = (
			{"admin@t.local": 1, "admin2@t.local": 1},
			{
				"admin@t.local": {"Netryx Tenant Admin"},
				"admin2@t.local": {"Netryx Tenant Admin"},
			},
			[],
		)
		with (
			patch.object(users, "require_tenant_admin", return_value=admin_ctx),
			patch.object(users, "require_active_entitlement", return_value=admin_ctx),
			patch.object(users, "assert_manageable_tenant_user"),
			patch.object(users, "acquire_user_management_lock", return_value=nullcontext()),
			patch.object(users, "refresh_user_management_snapshot"),
			patch.object(users, "read_locked_user_role_snapshot", return_value=peer_snapshot),
			patch.object(users, "assert_manageable_tenant_user_from_snapshot"),
		):
			with self.assertRaises(frappe.PermissionError):
				users.set_temporary_password("admin2@t.local", "TempPass123", "TempPass123")

		with (
			patch.object(users, "require_tenant_admin", return_value=admin_ctx),
			patch.object(
				guards,
				"get_entitlement_snapshot",
				return_value={"status": "Suspended", "entitlement_mode": "restricted"},
			),
		):
			with self.assertRaises(frappe.PermissionError):
				users.set_temporary_password("staff@t.local", "TempPass123", "TempPass123")

	# ------------------------------------------------------------------
	# Access control & auth hook gate
	# ------------------------------------------------------------------

	def test_require_authenticated_tenant_user_enforces_flag_except_super(self):
		account = {
			"name": "staff@t.local",
			"enabled": 1,
			"user_type": "System User",
			"full_name": "Staff",
			"email": "staff@t.local",
		}
		with (
			patch.dict(frappe.__dict__, {"session": SimpleNamespace(user="staff@t.local")}),
			patch.object(guards, "_get_active_user_doc", return_value=account),
			patch.object(guards, "resolve_role_mode", return_value="staff"),
			patch.object(guards, "is_password_change_required", return_value=True),
			patch("frappe.get_roles", return_value=["Netryx Tenant Staff"]),
		):
			with self.assertRaises(guards.PasswordChangeRequiredError):
				guards.require_authenticated_tenant_user()

			ctx = guards.require_authenticated_tenant_user(allow_password_change_pending=True)
			self.assertTrue(ctx["must_change_password"])

		with (
			patch.dict(frappe.__dict__, {"session": SimpleNamespace(user="super@t.local")}),
			patch.object(guards, "_get_active_user_doc", return_value=account),
			patch.object(guards, "resolve_role_mode", return_value="super"),
			patch.object(guards, "is_password_change_required", return_value=True),
			patch("frappe.get_roles", return_value=["Netryx Super Admin"]),
		):
			ctx = guards.require_authenticated_tenant_user()
			self.assertFalse(ctx["must_change_password"])

	def test_auth_hook_gate_blocks_protected_routes_and_allows_password_change(self):
		def run_gate(path: str, method: str = "GET", cmd: str | None = None):
			req = SimpleNamespace(path=path, method=method)
			form = {"cmd": cmd} if cmd else {}
			with (
				patch.dict(
					frappe.__dict__,
					{
						"session": SimpleNamespace(user="staff@t.local"),
						"local": SimpleNamespace(request=req),
						"form_dict": form,
					},
				),
				patch.object(auth, "is_password_change_required", return_value=True),
				patch("frappe.get_roles", return_value=["Netryx Tenant Staff"]),
			):
				auth.enforce_password_change_gate()

		for allowed_path, method in (
			("/tenant", "GET"),
			("/login", "GET"),
			("/assets/netryx/tenant-admin/index.js", "GET"),
			("/api/method/login", "POST"),
			("/api/method/logout", "POST"),
			("/api/method/netryx.tenant_api.auth.get_session_context", "GET"),
			("/api/method/netryx.api.complete_first_login_password_change", "POST"),
		):
			with self.subTest(allowed=allowed_path):
				run_gate(allowed_path, method)

		for blocked_api in (
			"/api/method/netryx.tenant_api.users.list_users",
			"/api/method/frappe.core.doctype.user.user.update_password",
			"/api/resource/User",
			"/private/files/secret.pdf",
			"/backups/site.tar",
		):
			with self.subTest(blocked_api=blocked_api):
				with self.assertRaises(guards.PasswordChangeRequiredError):
					run_gate(blocked_api, "POST")

		with self.assertRaises(guards.PasswordChangeRequiredError):
			run_gate("/", "POST", cmd="frappe.client.get_list")

		for blocked_page in ("/desk", "/app", "/netryx", "/me"):
			with self.subTest(blocked_page=blocked_page):
				with self.assertRaises(auth._PasswordChangeRedirect) as ctx:
					run_gate(blocked_page, "GET")
				resp = ctx.exception.get_response()
				self.assertEqual(resp.status_code, 302)
				self.assertEqual(resp.location, "/tenant")

	def test_auth_hook_gate_ignores_guest_admin_and_super_admin(self):
		for user in ("Guest", "Administrator"):
			with (
				patch.dict(frappe.__dict__, {"session": SimpleNamespace(user=user)}),
				patch.object(auth, "is_password_change_required") as mock_check,
			):
				auth.enforce_password_change_gate()
				mock_check.assert_not_called()

		with (
			patch.dict(
				frappe.__dict__,
				{
					"session": SimpleNamespace(user="super@t.local"),
					"local": SimpleNamespace(request=SimpleNamespace(path="/netryx", method="GET")),
				},
			),
			patch.object(auth, "is_password_change_required", return_value=True),
			patch("frappe.get_roles", return_value=["Netryx Super Admin"]),
		):
			auth.enforce_password_change_gate()

	def test_build_session_context_minimized_when_password_change_pending(self):
		ctx = {
			"user": "staff@t.local",
			"account": {"full_name": "Staff User", "email": "staff@t.local", "user_image": ""},
			"role_mode": "staff",
			"role_label": "Staff",
			"roles": ["Netryx Tenant Staff"],
			"must_change_password": True,
		}
		branding = {"business_name": "Acme", "industry": "ERP"}
		with (
			patch.object(auth, "require_authenticated_tenant_user", return_value=ctx),
			patch.object(auth, "get_branding_snapshot", return_value=branding),
			patch.object(auth, "get_entitlement_snapshot") as mock_ent,
			patch.dict(frappe.__dict__, {"local": SimpleNamespace(site="t.local", session=None)}),
		):
			session_ctx = auth.build_session_context()

		self.assertTrue(session_ctx["must_change_password"])
		self.assertEqual(session_ctx["tenant"]["plan"], "")
		self.assertEqual(session_ctx["unread_notifications"], 0)
		mock_ent.assert_not_called()

	# ------------------------------------------------------------------
	# complete_first_login_password_change
	# ------------------------------------------------------------------

	def test_complete_first_login_password_change_success_and_rejects_reuse(self):
		ctx = {
			"user": "staff@t.local",
			"account": {"first_name": "Staff", "last_name": "User", "email": "staff@t.local"},
			"role_mode": "staff",
			"must_change_password": True,
		}
		fake_db = MagicMock()
		fake_qb = MagicMock()
		fake_qb.from_.return_value.select.return_value.where.return_value.limit.return_value.run.return_value = [
			{"password": "hashed-temp-password"}
		]

		with (
			patch.dict(frappe.__dict__, {"db": fake_db, "qb": fake_qb}),
			patch.object(shared_api, "require_authenticated_tenant_user", return_value=ctx),
			patch.object(shared_api, "set_password_change_required") as mock_flag,
			patch.object(shared_api, "record_admin_audit") as mock_audit,
			patch("frappe.utils.password.passlibctx.verify", return_value=True),
		):
			with self.assertRaises(frappe.ValidationError):
				shared_api.complete_first_login_password_change("NewStrong1", "NewStrong1")

		with (
			patch.dict(frappe.__dict__, {"db": fake_db, "qb": fake_qb}),
			patch.object(shared_api, "require_authenticated_tenant_user", return_value=ctx),
			patch.object(shared_api, "set_password_change_required") as mock_flag,
			patch.object(shared_api, "record_admin_audit") as mock_audit,
			patch.object(shared_api, "today", return_value="2026-12-29"),
			patch("frappe.utils.password.passlibctx.verify", return_value=False),
			patch("frappe.utils.password.update_password") as mock_pw,
		):
			res = shared_api.complete_first_login_password_change("NewStrong1", "NewStrong1")

		self.assertEqual(res, {"success": True, "must_change_password": 0, "home_route": "/tenant"})
		mock_pw.assert_called_once_with(user="staff@t.local", pwd="NewStrong1", logout_all_sessions=1)
		mock_flag.assert_called_once_with("staff@t.local", False)
		mock_audit.assert_called_once()
		self.assertNotIn("NewStrong1", str(mock_audit.call_args))
		fake_db.commit.assert_called_once()


if __name__ == "__main__":
	unittest.main()
