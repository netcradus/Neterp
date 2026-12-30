"""Site-independent regression tests for P0.3 Batch 3 security hardening."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx import super_admin_api
from netryx.tenant_api import (
	activity,
	dashboard,
	order_register,
	order_register_policy,
	users,
	workflow_center,
)


def _throw(message, exc_type=frappe.ValidationError, **_kwargs):
	raise exc_type(message)


class TestP033Batch3Hardening(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls._patches = [
			patch("frappe.throw", side_effect=_throw),
			patch("netryx.tenant_api.activity._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.users._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.order_register._", side_effect=lambda m, *a, **k: m),
			patch("netryx.super_admin_api._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.workflow_center._", side_effect=lambda m, *a, **k: m),
		]
		for p in cls._patches:
			p.start()
			cls.addClassCleanup(p.stop)

	# ------------------------------------------------------------------
	# 1. activity.py pagination & input validation
	# ------------------------------------------------------------------

	def test_activity_rejects_malformed_pagination_and_non_string_filters(self):
		with patch.object(activity, "require_tenant_admin", return_value={"user": "a@t.local", "role_mode": "admin"}):
			for bad_limit in (True, False, 1.5, "abc", [], {}):
				with self.subTest(limit=repr(bad_limit)):
					with self.assertRaises(frappe.ValidationError):
						activity.get_activity_logs(limit=bad_limit)
			for bad_offset in (True, False, 0.5, "xyz"):
				with self.subTest(offset=repr(bad_offset)):
					with self.assertRaises(frappe.ValidationError):
						activity.get_activity_logs(offset=bad_offset)
			for kw in ({"category": 123}, {"user_filter": ["u"]}, {"search": {"q": 1}}, {"search": "a" * 121}):
				with self.subTest(kw=repr(kw)):
					with self.assertRaises(frappe.ValidationError):
						activity.get_activity_logs(**kw)

	# ------------------------------------------------------------------
	# 2. users.py list_users pagination, types & LIKE escaping
	# ------------------------------------------------------------------

	def test_list_users_validates_pagination_and_escapes_like(self):
		with patch.object(users, "require_tenant_admin", return_value={"user": "a@t.local", "role_mode": "admin"}):
			for bad in (True, False, 1.5, "abc"):
				with self.assertRaises(frappe.ValidationError):
					users.list_users(limit=bad)
				with self.assertRaises(frappe.ValidationError):
					users.list_users(offset=bad)
			with self.assertRaises(frappe.ValidationError):
				users.list_users(search=123)
			with self.assertRaises(frappe.ValidationError):
				users.list_users(status=["active"])
			with self.assertRaises(frappe.ValidationError):
				users.list_users(role={"r": 1})

		captured: dict = {}

		def _fake_get_all(doctype, filters=None, or_filters=None, pluck=None, **_kw):
			if or_filters:
				captured["or_filters"] = or_filters
			return []

		with (
			patch.object(users, "require_tenant_admin", return_value={"user": "a@t.local", "role_mode": "admin"}),
			patch.object(users, "list_tenant_user_names", return_value=["staff@t.local"]),
			patch.object(users, "get_entitlement_snapshot", return_value={"user_limit": 10, "modules": []}),
			patch.object(users, "get_assignable_tenant_roles", return_value=["Netryx Tenant Staff"]),
			patch.dict(frappe.__dict__, {"db": SimpleNamespace(exists=lambda *_a, **_k: False)}),
			patch.object(users.frappe, "get_all", side_effect=_fake_get_all),
		):
			users.list_users(search="100%_ops", limit="10", offset="0")
		self.assertEqual(captured["or_filters"][0][3], "%100\\%\\_ops%")

	# ------------------------------------------------------------------
	# 3. order_register_policy & order_register LIKE escaping
	# ------------------------------------------------------------------

	def test_order_register_rejects_float_pagination_and_escapes_like(self):
		with self.assertRaises(ValueError):
			order_register_policy.normalize_order_query("purchase", "", 1.5, 0)
		with self.assertRaises(ValueError):
			order_register_policy.normalize_order_query("sales", "", 25, 2.5)

		captured: dict = {}

		def _fake_get_list(doctype, or_filters=None, **_kw):
			captured["or_filters"] = or_filters
			return []

		fake_meta = SimpleNamespace(
			fields=[SimpleNamespace(fieldname="supplier"), SimpleNamespace(fieldname="supplier_name")]
		)
		with (
			patch.object(order_register, "require_tenant_admin", return_value={"user": "a@t.local", "role_mode": "admin"}),
			patch.dict(frappe.__dict__, {"db": SimpleNamespace(exists=lambda *_a, **_k: True)}),
			patch.object(order_register.frappe, "get_meta", return_value=fake_meta),
			patch.object(order_register.frappe, "get_list", side_effect=_fake_get_list),
		):
			order_register.get_order_register("purchase", search="PO_%\\1", limit=10, offset=0)
		self.assertEqual(captured["or_filters"][0][3], "%PO\\_\\%\\\\1%")

	# ------------------------------------------------------------------
	# 4. dashboard.py actor scoping for Tenant Admin vs Super Admin
	# ------------------------------------------------------------------

	def test_dashboard_scopes_approval_counts_for_tenant_admin_and_preserves_super_admin(self):
		def _run_for(ctx, tenant_users):
			count_calls: list[tuple[str, dict]] = []

			def _fake_count(dt, filters=None):
				count_calls.append((dt, dict(filters or {})))
				return 1

			with (
				patch.object(dashboard, "require_tenant_admin", return_value=ctx),
				patch.object(dashboard, "list_tenant_user_names", return_value=tenant_users),
				patch.object(dashboard, "get_entitlement_snapshot", return_value={"plan": "Pro", "status": "Active", "expiry_date": "", "user_limit": 10, "storage_limit_gb": 5, "modules": []}),
				patch.object(dashboard, "get_storage_usage_gb", return_value=0.1),
				patch.object(dashboard, "get_branding_snapshot", return_value={}),
				patch.object(dashboard, "_safe_recent_activity", return_value=[]),
				patch.object(dashboard, "_safe_notifications", return_value=[]),
				patch.object(dashboard, "now_datetime", return_value="2026-12-29 10:00:00"),
				patch.object(dashboard.frappe, "get_all", return_value=[]),
				patch.dict(frappe.__dict__, {"db": SimpleNamespace(table_exists=lambda *_a: True, exists=lambda *_a: False, count=_fake_count)}),
			):
				res = dashboard.get_dashboard_overview()
			return res, dict((dt, f) for dt, f in count_calls)

		# Tenant Admin with tenant users: all 3 approval counts scoped
		_t_res, t_calls = _run_for({"user": "admin@t.local", "role_mode": "admin"}, ["admin@t.local", "staff@t.local"])
		self.assertEqual(t_calls["Netryx Approval Request"]["requested_by"], ["in", ["admin@t.local", "staff@t.local"]])
		self.assertEqual(t_calls["Workflow Action"]["user"], ["in", ["admin@t.local", "staff@t.local"]])
		self.assertEqual(t_calls["Netryx Approval Task"]["assigned_to"], ["in", ["admin@t.local", "staff@t.local"]])

		# Tenant Admin with empty tenant users: 0 counts, no unscoped query
		e_res, e_calls = _run_for({"user": "admin@t.local", "role_mode": "admin"}, [])
		self.assertEqual(e_res["kpis"]["pending_approvals"], 0)
		self.assertEqual(e_res["kpis"]["overdue_approvals"], 0)
		self.assertNotIn("Netryx Approval Request", e_calls)
		self.assertNotIn("Workflow Action", e_calls)
		self.assertNotIn("Netryx Approval Task", e_calls)

		# Super Admin: retains site-wide counts
		_s_res, s_calls = _run_for({"user": "super@t.local", "role_mode": "super"}, ["admin@t.local"])
		self.assertNotIn("requested_by", s_calls["Netryx Approval Request"])
		self.assertNotIn("user", s_calls["Workflow Action"])
		self.assertNotIn("assigned_to", s_calls["Netryx Approval Task"])

	# ------------------------------------------------------------------
	# 5. super_admin_api.list_tenants validation & batched sectors (no N+1)
	# ------------------------------------------------------------------

	def test_list_tenants_validates_inputs_escapes_like_and_batches_sectors(self):
		with patch.object(super_admin_api, "require_super_admin", return_value={"user": "super@t.local"}):
			with self.assertRaises(frappe.ValidationError):
				super_admin_api.list_tenants(status="InvalidStatus")
			with self.assertRaises(frappe.ValidationError):
				super_admin_api.list_tenants(search=123)
			for bad in (True, False, 1.5, "abc"):
				with self.assertRaises(frappe.ValidationError):
					super_admin_api.list_tenants(limit_start=bad)
				with self.assertRaises(frappe.ValidationError):
					super_admin_api.list_tenants(limit_page_length=bad)

		tenant_rows = [
			{"name": "TEN-1", "tenant_name": "Acme", "status": "Active"},
			{"name": "TEN-2", "tenant_name": "Beta", "status": "Active"},
		]
		sector_rows = [
			SimpleNamespace(parent="TEN-1", sector_name="Retail", enabled=1),
			SimpleNamespace(parent="TEN-2", sector_name="Manufacturing", enabled=1),
		]
		captured_calls: list[tuple[str, dict]] = []

		def _fake_get_all(doctype, filters=None, or_filters=None, **_kw):
			captured_calls.append((doctype, {"filters": filters, "or_filters": or_filters}))
			return tenant_rows if doctype == "Netryx Tenant" else sector_rows

		with (
			patch.object(super_admin_api, "require_super_admin", return_value={"user": "super@t.local"}),
			patch.dict(frappe.__dict__, {"db": SimpleNamespace(table_exists=lambda *_a: True)}),
			patch.object(super_admin_api.frappe, "get_all", side_effect=_fake_get_all),
			patch.object(super_admin_api.frappe, "get_doc", MagicMock()) as mock_get_doc,
		):
			resp = super_admin_api.list_tenants(status="Active", search="100%_a", limit_start="0", limit_page_length="50")

		mock_get_doc.assert_not_called()
		self.assertEqual(len(captured_calls), 2)
		self.assertEqual(captured_calls[0][1]["or_filters"][0]["tenant_name"], ["like", "%100\\%\\_a%"])
		self.assertEqual(captured_calls[1][0], "Netryx Tenant Sector")
		self.assertEqual(captured_calls[1][1]["filters"]["parent"], ["in", ["TEN-1", "TEN-2"]])
		self.assertEqual(resp["data"][0]["sectors"], [{"sector_name": "Retail", "enabled": 1}])
		self.assertEqual(resp["data"][1]["sectors"], [{"sector_name": "Manufacturing", "enabled": 1}])

	# ------------------------------------------------------------------
	# 6. workflow_center.py paging, history & delegate candidate validation
	# ------------------------------------------------------------------

	def test_workflow_center_validation_hardening(self):
		for bad in (True, False, 1.5, "abc"):
			with self.assertRaises(frappe.ValidationError):
				workflow_center._paging(bad, 20)
			with self.assertRaises(frappe.ValidationError):
				workflow_center._paging(1, bad)
		self.assertEqual(workflow_center._paging("2", "15"), (2, 15, 15))

		with patch.object(workflow_center, "require_tenant_member", return_value={"user": "staff@t.local", "role_mode": "staff"}):
			for bad_task in ("", "   ", None, 123):
				with self.assertRaises(frappe.ValidationError):
					workflow_center.get_delegate_candidates(bad_task)

		with patch.object(workflow_center, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}):
			with self.assertRaises(frappe.ValidationError):
				workflow_center.get_workflow_history(search=123)
			with patch.object(workflow_center, "getdate", side_effect=ValueError("bad date")):
				with self.assertRaises(frappe.ValidationError):
					workflow_center.get_workflow_history(from_date="not-a-date")

		captured: dict = {}

		def _fake_get_all(_dt, or_filters=None, pluck=None, **_kw):
			if or_filters:
				captured["or_filters"] = or_filters
			return []

		with (
			patch.object(workflow_center, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}),
			patch.object(workflow_center, "list_tenant_user_names", return_value=["admin@t.local", "staff@t.local"]),
			patch.object(workflow_center.frappe, "get_all", side_effect=_fake_get_all),
		):
			workflow_center.get_workflow_history(search="WF_100%")
		self.assertEqual(captured["or_filters"]["workflow_name"], ["like", "%WF\\_100\\%%"])

	def test_workflow_history_tenant_isolation_super_admin_validation_and_count(self):
		# 1. Invalid action / document_type / search / date ranges rejected before DB queries
		with (
			patch.object(workflow_center, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}),
			patch.object(workflow_center.frappe, "get_all") as mock_get_all,
		):
			for kw in (
				{"action": 123},
				{"action": ["Approved"]},
				{"action": "A" * 61},
				{"document_type": 456},
				{"document_type": {"dt": "ToDo"}},
				{"document_type": "D" * 141},
				{"search": "S" * 121},
				{"from_date": 123},
				{"to_date": ["2026-12-01"]},
			):
				with self.subTest(kw=repr(kw)):
					with self.assertRaises(frappe.ValidationError):
						workflow_center.get_workflow_history(**kw)
			with self.assertRaises(frappe.ValidationError):
				workflow_center.get_workflow_history(from_date="2026-12-20", to_date="2026-12-10")
			mock_get_all.assert_not_called()

		# 2. Empty tenant membership returns zero records without querying LOG_DOCTYPE
		with (
			patch.object(workflow_center, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}),
			patch.object(workflow_center, "list_tenant_user_names", return_value=[]),
			patch.object(workflow_center.frappe, "get_all") as mock_get_all,
		):
			res = workflow_center.get_workflow_history(search="anything")
		self.assertEqual(res, {"rows": [], "total": 0, "page": 1, "page_length": 25, "actions": []})
		mock_get_all.assert_not_called()

		# 3. Tenant Admin: actor filter enforced on count, row query (with OR filters), and actions query;
		#    defense-in-depth post-filter drops any unexpected platform actor.
		sample_rows = [
			frappe._dict(name="L1", action="Approved", actor="staff@t.local", target_user=None, creation="2026-12-20 10:00:00"),
			frappe._dict(name="L2", action="Approved", actor="Administrator", target_user=None, creation="2026-12-20 11:00:00"),
		]
		calls: list[dict] = []

		def _tenant_get_all(_dt, filters=None, or_filters=None, fields=None, pluck=None, start=None, page_length=None, **_kw):
			calls.append({"filters": filters, "or_filters": or_filters, "fields": fields, "pluck": pluck, "start": start, "page_length": page_length})
			if fields == [{"COUNT": "name", "as": "total"}]:
				return [{"total": 42}]
			if pluck == "action":
				return ["Approved"]
			return sample_rows

		with (
			patch.object(workflow_center, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}),
			patch.object(workflow_center, "list_tenant_user_names", return_value=["admin@t.local", "staff@t.local"]),
			patch.object(workflow_center, "_user_names", return_value={"staff@t.local": "Staff"}),
			patch.object(workflow_center.frappe, "get_all", side_effect=_tenant_get_all),
		):
			t_res = workflow_center.get_workflow_history(search="PO-1", action="Approved", document_type="Purchase Order", page=2, page_length=10)

		# Count query uses dict COUNT syntax (never pluck="name") and preserves actor + OR filters
		self.assertEqual(calls[0]["fields"], [{"COUNT": "name", "as": "total"}])
		self.assertIn([workflow_center.LOG_DOCTYPE, "actor", "in", ["admin@t.local", "staff@t.local"]], calls[0]["filters"])
		self.assertIsNotNone(calls[0]["or_filters"])
		self.assertEqual(t_res["total"], 42)
		self.assertEqual(t_res["page"], 2)
		self.assertEqual(t_res["page_length"], 10)
		self.assertEqual(calls[1]["start"], 10)
		self.assertEqual(calls[1]["page_length"], 10)
		self.assertIn([workflow_center.LOG_DOCTYPE, "actor", "in", ["admin@t.local", "staff@t.local"]], calls[1]["filters"])
		self.assertEqual([r["actor"] for r in t_res["rows"]], ["staff@t.local"])
		# Actions lookup is also scoped to tenant actors
		self.assertEqual(calls[2]["pluck"], "action")
		self.assertIn([workflow_center.LOG_DOCTYPE, "actor", "in", ["admin@t.local", "staff@t.local"]], calls[2]["filters"])

		# 4. Super Admin retains site-wide visibility (no actor filter injected)
		s_calls: list[dict] = []

		def _super_get_all(_dt, filters=None, or_filters=None, fields=None, pluck=None, **_kw):
			s_calls.append({"filters": filters, "fields": fields, "pluck": pluck})
			if fields == [{"COUNT": "name", "as": "total"}]:
				return [{"total": 2}]
			if pluck == "action":
				return ["Approved"]
			return sample_rows

		with (
			patch.object(workflow_center, "require_tenant_admin", return_value={"user": "super@t.local", "role_mode": "super"}),
			patch.object(workflow_center, "_user_names", return_value={"staff@t.local": "Staff", "Administrator": "Admin"}),
			patch.object(workflow_center.frappe, "get_all", side_effect=_super_get_all),
		):
			s_res = workflow_center.get_workflow_history()

		self.assertEqual(s_calls[0]["filters"], [])
		self.assertEqual(s_calls[1]["filters"], [])
		self.assertEqual(s_calls[2]["filters"], [])
		self.assertEqual([r["actor"] for r in s_res["rows"]], ["staff@t.local", "Administrator"])

	def test_workflow_history_target_user_name_privacy_scoping(self):
		rows = [
			frappe._dict(name="L1", action="Delegated", actor="admin@t.local", target_user="staff@t.local", creation="2026-12-20 10:00:00"),
			frappe._dict(name="L2", action="Delegated", actor="admin@t.local", target_user="disabled@t.local", creation="2026-12-20 10:05:00"),
			frappe._dict(name="L3", action="Reassigned", actor="admin@t.local", target_user="super@platform.local", creation="2026-12-20 10:10:00"),
			frappe._dict(name="L4", action="Reassigned", actor="admin@t.local", target_user="other@tenant-b.local", creation="2026-12-20 10:15:00"),
		]
		full_names = {
			"admin@t.local": "Tenant Admin",
			"staff@t.local": "Active Staff",
			"disabled@t.local": "Former Employee",
			"super@platform.local": "Platform Super Secret Name",
			"other@tenant-b.local": "Other Tenant Secret Name",
		}
		queried_users: list[list[str]] = []

		def _fake_user_names(user_list):
			queried_users.append(list(user_list))
			return {u: full_names[u] for u in user_list if u in full_names}

		def _fake_get_all(_dt, fields=None, pluck=None, **_kw):
			if fields == [{"COUNT": "name", "as": "total"}]:
				return [{"total": len(rows)}]
			if pluck == "action":
				return ["Delegated", "Reassigned"]
			return rows

		# Tenant Admin (tenant list includes deactivated tenant user via enabled_only=False)
		with (
			patch.object(workflow_center, "require_tenant_admin", return_value={"user": "admin@t.local", "role_mode": "admin"}),
			patch.object(workflow_center, "list_tenant_user_names", return_value=["admin@t.local", "staff@t.local", "disabled@t.local"]) as mock_list,
			patch.object(workflow_center, "_user_names", side_effect=_fake_user_names),
			patch.object(workflow_center.frappe, "get_all", side_effect=_fake_get_all),
		):
			t_res = workflow_center.get_workflow_history()

		mock_list.assert_called_once_with(enabled_only=False)
		# Out-of-tenant & platform users are never even passed into _user_names()
		self.assertNotIn("super@platform.local", queried_users[0])
		self.assertNotIn("other@tenant-b.local", queried_users[0])
		by_name = {r["name"]: r for r in t_res["rows"]}
		self.assertEqual(by_name["L1"]["target_user"], "staff@t.local")
		self.assertEqual(by_name["L1"]["target_user_name"], "Active Staff")
		self.assertEqual(by_name["L2"]["target_user"], "disabled@t.local")
		self.assertEqual(by_name["L2"]["target_user_name"], "Former Employee")
		# Neither raw target_user ID (via **r) nor full name may leak for platform/out-of-tenant users
		self.assertIsNone(by_name["L3"]["target_user"])
		self.assertIsNone(by_name["L3"]["target_user_name"])
		self.assertIsNone(by_name["L4"]["target_user"])
		self.assertIsNone(by_name["L4"]["target_user_name"])
		# Source rows are not mutated (redaction happens strictly during serialization)
		self.assertEqual(rows[2].target_user, "super@platform.local")
		self.assertEqual(rows[3].target_user, "other@tenant-b.local")
		# Response keys unchanged
		self.assertEqual(set(t_res.keys()), {"rows", "total", "page", "page_length", "actions"})
		self.assertEqual(set(by_name["L3"].keys()), {"name", "action", "actor", "target_user", "creation", "actor_name", "target_user_name"})

		# Super Admin retains full target_user ID and target_user_name visibility
		with (
			patch.object(workflow_center, "require_tenant_admin", return_value={"user": "super@platform.local", "role_mode": "super"}),
			patch.object(workflow_center, "_user_names", side_effect=_fake_user_names),
			patch.object(workflow_center.frappe, "get_all", side_effect=_fake_get_all),
		):
			s_res = workflow_center.get_workflow_history()

		s_by_name = {r["name"]: r for r in s_res["rows"]}
		self.assertEqual(s_by_name["L1"]["target_user"], "staff@t.local")
		self.assertEqual(s_by_name["L1"]["target_user_name"], "Active Staff")
		self.assertEqual(s_by_name["L2"]["target_user"], "disabled@t.local")
		self.assertEqual(s_by_name["L2"]["target_user_name"], "Former Employee")
		self.assertEqual(s_by_name["L3"]["target_user"], "super@platform.local")
		self.assertEqual(s_by_name["L3"]["target_user_name"], "Platform Super Secret Name")
		self.assertEqual(s_by_name["L4"]["target_user"], "other@tenant-b.local")
		self.assertEqual(s_by_name["L4"]["target_user_name"], "Other Tenant Secret Name")


if __name__ == "__main__":
	unittest.main()
