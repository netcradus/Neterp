"""Site-independent tests for Dynamic Staff Module Access & Sales Department mapping."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import frappe

from netryx.tenant_api import auth, dashboard, guards, inventory, masters, notifications, reports, workspace


def _throw(message, exc_type=frappe.ValidationError, **_kwargs):
	raise exc_type(message)


class TestDynamicStaffModules(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls._patches = [
			patch("frappe.throw", side_effect=_throw),
			patch("netryx.tenant_api.guards._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.reports._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.workspace._", side_effect=lambda m, *a, **k: m),
		]
		for p in cls._patches:
			p.start()
			cls.addClassCleanup(p.stop)

	def test_assigned_modules_intersect_entitlement_and_include_sales_role(self):
		staff_ctx = {"user": "staff@t.local", "role_mode": "staff", "roles": ["Netryx Tenant Staff"]}
		sales_ctx = {"user": "sales@t.local", "role_mode": "staff", "roles": ["sales department"]}
		ent = {"modules": ["Dashboard", "Files", "Reports", "Sales"]}

		fake_db = SimpleNamespace(table_exists=lambda dt: dt == guards.MODULE_ACCESS_DOCTYPE)
		with (
			patch.dict(frappe.__dict__, {"db": fake_db}),
			patch("frappe.get_all", return_value=["Dashboard", "Files", "Chat"]),
		):
			self.assertEqual(
				guards.get_user_assigned_modules(ctx=staff_ctx, entitlement=ent),
				["Dashboard", "Files"],
			)
			self.assertEqual(
				guards.get_user_assigned_modules(ctx=sales_ctx, entitlement=ent),
				["Dashboard", "Files", "Sales"],
			)

	def test_allowed_pages_mapping_and_admin_unrestricted(self):
		self.assertIsNone(guards.get_allowed_pages_for_user(["Dashboard"], "admin"))
		self.assertIsNone(guards.get_allowed_pages_for_user(["Dashboard"], "super"))
		self.assertEqual(
			guards.get_allowed_pages_for_user(["Dashboard", "Files", "Reports"], "staff"),
			["overview", "files", "reports", "notifications", "account"],
		)
		self.assertEqual(
			guards.get_allowed_pages_for_user(["Sales"], "staff"),
			["sales", "notifications", "account"],
		)
		self.assertEqual(guards.get_allowed_pages_for_user([], "staff"), ["notifications", "account"])

	def test_require_module_access_blocks_unassigned_staff_and_allows_admin(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin", "roles": ["Netryx Tenant Admin"]}
		staff_ctx = {"user": "staff@t.local", "role_mode": "staff", "roles": ["Netryx Tenant Staff"]}

		self.assertIs(guards.require_module_access("Reports", ctx=admin_ctx), admin_ctx)

		with patch.object(guards, "get_user_assigned_modules", return_value=["Dashboard", "Files"]):
			self.assertIs(guards.require_module_access("Files", ctx=staff_ctx), staff_ctx)
			with self.assertRaises(frappe.PermissionError):
				guards.require_module_access("Reports", ctx=staff_ctx)

	def test_build_session_context_includes_dynamic_modules_and_empty_when_pw_pending(self):
		staff_ctx = {
			"user": "sales@t.local",
			"account": {"full_name": "Sales User", "email": "sales@t.local", "user_image": ""},
			"role_mode": "staff",
			"role_label": "Staff",
			"roles": ["sales department"],
			"must_change_password": False,
		}
		fake_db = SimpleNamespace(
			exists=lambda *_a, **_k: False,
			table_exists=lambda *_a, **_k: False,
		)
		with (
			patch.dict(frappe.__dict__, {"db": fake_db, "local": SimpleNamespace(site="t.local", session=None)}),
			patch.object(auth, "require_authenticated_tenant_user", return_value=staff_ctx),
			patch.object(auth, "get_branding_snapshot", return_value={"business_name": "Acme", "industry": "ERP"}),
			patch.object(auth, "get_entitlement_snapshot", return_value={"plan": "Pro", "status": "Active", "modules": ["Dashboard", "Sales"]}),
			patch.object(auth, "get_user_assigned_modules", return_value=["Dashboard", "Sales"]),
			patch.object(auth, "get_effective_doctype_permissions", return_value={"read": 1, "write": 1, "create": 1, "delete": 0, "export": 1, "print": 0, "report": 1, "if_owner": 0}),
		):
			out = auth.build_session_context()

		self.assertEqual(out["assigned_modules"], ["Dashboard", "Sales"])
		self.assertEqual(out["allowed_pages"], ["overview", "sales", "notifications", "account"])
		self.assertTrue(out["is_sales_role"])
		self.assertEqual(out["sales_permissions"]["write"], 1)
		self.assertEqual(out["sales_permissions"]["delete"], 0)
		self.assertFalse(out["available_erp_doctypes"]["quotation"])
		self.assertFalse(out["available_erp_doctypes"]["finance"])

	def test_reports_blocks_admin_only_reports_for_staff(self):
		staff_ctx = {"user": "staff@t.local", "role_mode": "staff", "roles": ["Netryx Tenant Staff"]}
		with patch.object(reports, "_authorize_reports_ctx", return_value=staff_ctx):
			with self.assertRaises(frappe.PermissionError):
				reports.run_report("user_directory")
			with self.assertRaises(frappe.PermissionError):
				reports.run_report("subscription_storage")

	def test_sales_overview_does_not_fabricate_missing_erpnext_doctypes(self):
		sales_ctx = {"user": "sales@t.local", "role_mode": "staff", "roles": ["sales department"]}
		perms = {"read": 1, "write": 1, "create": 0, "delete": 0, "export": 0, "print": 0, "report": 1, "if_owner": 0}
		fake_db = SimpleNamespace(
			exists=lambda dt, name: name == "Netryx Customer",
			count=lambda *_a, **_k: 2,
		)
		fake_rows = [{"name": "CUST-1", "customer_code": "C1", "customer_name": "Acme", "credit_limit": 5000, "modified": "2026-12-29"}]
		with (
			patch.dict(frappe.__dict__, {"db": fake_db}),
			patch.object(workspace, "require_module_access", return_value=sales_ctx),
			patch.object(workspace, "require_doctype_permission", return_value=perms),
			patch("frappe.get_all", return_value=fake_rows),
		):
			out = workspace.get_sales_overview()

		self.assertTrue(out["customers"]["available"])
		self.assertEqual(out["kpis"]["total_customers"], 2)
		self.assertEqual(out["permissions"]["write"], 1)
		self.assertEqual(out["permissions"]["create"], 0)
		self.assertFalse(out["quotations"]["available"])
		self.assertEqual(out["quotations"]["rows"], [])
		self.assertIsNone(out["kpis"]["quotations_count"])
		self.assertFalse(out["sales_orders"]["available"])
		self.assertIsNone(out["kpis"]["sales_orders_count"])

	def test_effective_doctype_permissions_live_and_if_owner(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin", "roles": ["Netryx Tenant Admin"]}
		self.assertEqual(guards.get_effective_doctype_permissions("Netryx Customer", ctx=admin_ctx)["delete"], 1)

		staff_ctx = {"user": "sales@t.local", "role_mode": "staff", "roles": ["sales department"]}
		fake_db = SimpleNamespace(
			table_exists=lambda dt: dt == "Custom DocPerm",
			exists=lambda *_a, **_k: True,
		)
		with (
			patch.dict(frappe.__dict__, {"db": fake_db}),
			patch("frappe.get_all", return_value=[{"read": 1, "write": 1, "create": 0, "delete": 0, "export": 1, "print": 0, "report": 1, "if_owner": 1}]),
		):
			perms = guards.get_effective_doctype_permissions("Netryx Customer", ctx=staff_ctx)
		self.assertEqual(perms["read"], 1)
		self.assertEqual(perms["write"], 1)
		self.assertEqual(perms["create"], 0)
		self.assertEqual(perms["if_owner"], 1)
		with (
			patch.object(guards, "get_effective_doctype_permissions", return_value=perms),
		):
			with self.assertRaises(frappe.PermissionError):
				guards.require_doctype_permission("Netryx Customer", "write", ctx=staff_ctx, owner="other@t.local")
			self.assertEqual(
				guards.require_doctype_permission("Netryx Customer", "write", ctx=staff_ctx, owner="sales@t.local")["write"],
				1,
			)

	def test_dashboard_staff_mode_returns_safe_subset(self):
		staff_ctx = {"user": "staff@t.local", "role_mode": "staff", "roles": ["Netryx Tenant Staff"]}
		fake_db = SimpleNamespace(table_exists=lambda *_a, **_k: True, count=lambda *_a, **_k: 3)
		with (
			patch.dict(frappe.__dict__, {"db": fake_db}),
			patch.object(dashboard, "require_tenant_admin", side_effect=frappe.PermissionError("Admin only")),
			patch.object(dashboard, "require_module_access", return_value=staff_ctx),
			patch.object(dashboard, "get_user_assigned_modules", return_value=["Dashboard", "Files"]),
			patch.object(dashboard, "get_branding_snapshot", return_value={"business_name": "Acme"}),
			patch("frappe.get_all", return_value=[]),
		):
			out = dashboard.get_dashboard_overview()

		self.assertTrue(out["staff_mode"])
		self.assertEqual(out["assigned_modules"], ["Dashboard", "Files"])
		self.assertEqual(out["subscription"], {})
		self.assertEqual(out["kpis"]["pending_todos"], 3)

	def test_inventory_and_masters_require_module_for_staff(self):
		with patch.object(inventory, "require_module_access", side_effect=frappe.PermissionError("No Inventory")):
			with self.assertRaises(frappe.PermissionError):
				inventory.get_stock_balances()
		with patch.object(masters, "require_module_access", side_effect=frappe.PermissionError("No Masters")):
			with self.assertRaises(frappe.PermissionError):
				masters.list_masters("item")

	def test_todo_helpers_strip_html_and_enforce_isolation(self):
		subj, body = workspace._split_todo_description("<p><b>Follow up</b></p><p>Call client</p>")
		self.assertEqual(subj, "Follow up")
		self.assertEqual(body, "Call client")

		self.assertEqual(workspace._compose_todo_description("Task A", "Details"), "Task A\nDetails")
		with self.assertRaises(frappe.ValidationError):
			workspace._compose_todo_description("   ", "Details")

		staff_ctx = {"user": "staff@t.local", "role_mode": "staff"}
		own_task = SimpleNamespace(owner="staff@t.local", allocated_to="staff@t.local")
		assigned_task = SimpleNamespace(owner="admin@t.local", allocated_to="staff@t.local")
		other_private = SimpleNamespace(owner="other@t.local", allocated_to="other@t.local")

		self.assertTrue(workspace._can_access_todo_record(own_task, staff_ctx))
		self.assertTrue(workspace._can_access_todo_record(assigned_task, staff_ctx))
		self.assertFalse(workspace._can_access_todo_record(other_private, staff_ctx))

		with (
			patch.object(workspace, "require_module_access", return_value=staff_ctx),
			patch.object(workspace, "require_active_entitlement", return_value=staff_ctx),
			patch.object(workspace, "require_doctype_permission", return_value={"read": 1, "write": 1, "create": 1, "if_owner": 1}),
		):
			with self.assertRaises(frappe.PermissionError):
				workspace.save_todo("Spam", allocated_to="other@t.local")

	def test_sales_and_custom_role_respect_if_owner_assignment_permission(self):
		sales_ctx = {
			"user": "sales@t.local",
			"role_mode": "staff",
			"roles": ["sales department"],
			"account": {"full_name": "Sales User", "email": "sales@t.local"},
		}
		custom_ctx = {
			"user": "lead@t.local",
			"role_mode": "staff",
			"roles": ["Operations Lead"],
			"account": {"full_name": "Ops Lead", "email": "lead@t.local"},
		}
		other_tenant_task = SimpleNamespace(owner="admin@t.local", allocated_to="staff@t.local")
		platform_task = SimpleNamespace(owner="Administrator", allocated_to="Administrator")

		with patch.object(workspace, "list_tenant_user_names", return_value=["admin@t.local", "sales@t.local", "staff@t.local", "lead@t.local"]):
			# if_owner=1 restricts to own/assigned records
			self.assertFalse(workspace._can_access_todo_record(other_tenant_task, sales_ctx, perms={"if_owner": 1}))
			# if_owner=0 allows tenant-scoped tasks, still blocks platform/out-of-tenant
			self.assertTrue(workspace._can_access_todo_record(other_tenant_task, custom_ctx, perms={"if_owner": 0}))
			self.assertFalse(workspace._can_access_todo_record(platform_task, custom_ctx, perms={"if_owner": 0}))

		# Custom role with if_owner=0 can assign to active tenant user (e.g. Sales),
		# but NOT to a platform/out-of-tenant user.
		inserted = {}

		class _FakeDoc:
			def __init__(self, payload):
				self.__dict__.update(payload)
				self.name = "TD-CUST"
				self.owner = "lead@t.local"

			def insert(self, ignore_permissions=False):
				inserted.update(self.__dict__)
				return self

			def as_dict(self):
				return dict(self.__dict__)

		fake_db = SimpleNamespace(commit=lambda: None)
		with (
			patch.dict(frappe.__dict__, {"db": fake_db}),
			patch.object(workspace, "require_module_access", return_value=custom_ctx),
			patch.object(workspace, "require_active_entitlement", return_value=custom_ctx),
			patch.object(workspace, "require_doctype_permission", return_value={"read": 1, "write": 1, "create": 1, "if_owner": 0}),
			patch.object(workspace, "list_tenant_user_names", return_value=["admin@t.local", "sales@t.local", "staff@t.local", "lead@t.local"]),
			patch.object(workspace, "_is_todo_approval_required", return_value=False),
			patch.object(workspace, "_get_todo_approval_map", return_value={}),
			patch("frappe.get_doc", side_effect=lambda payload: _FakeDoc(payload)),
			patch("frappe.get_all", return_value=[SimpleNamespace(name="sales@t.local", full_name="Sales", email="sales@t.local")]),
		):
			out = workspace.save_todo("Follow up quote", allocated_to="sales@t.local")
			self.assertEqual(out["allocated_to"], "sales@t.local")
			self.assertEqual(inserted["status"], "Open")
			with self.assertRaises(frappe.PermissionError):
				workspace.save_todo("Leak", allocated_to="Administrator")

	def test_todo_parse_bool_and_approval_serialization(self):
		self.assertTrue(workspace._parse_bool_flag(1))
		self.assertTrue(workspace._parse_bool_flag("true"))
		self.assertTrue(workspace._parse_bool_flag("Yes"))
		self.assertFalse(workspace._parse_bool_flag(0))
		self.assertFalse(workspace._parse_bool_flag("0"))
		self.assertFalse(workspace._parse_bool_flag(False))
		self.assertFalse(workspace._parse_bool_flag(""))

		row = {
			"name": "TD-1",
			"description": "Review invoice\nCheck totals",
			"status": "Cancelled",
			"priority": "High",
			"date": "2026-12-30",
			"allocated_to": "staff@t.local",
			"owner": "staff@t.local",
			"assigned_by": "staff@t.local",
		}
		ap_map = {
			"TD-1": {
				"name": "APR-001",
				"status": "Pending",
				"requested_on": "2026-12-29 10:00:00",
				"final_comment": "",
			}
		}
		admin_row = workspace._serialize_todo_row(
			row,
			{"staff@t.local": "Staff One"},
			ap_map,
			{"APR-001": "APT-001"},
			can_act_role=True,
		)
		self.assertEqual(admin_row["approval_status"], "Pending Approval")
		self.assertEqual(admin_row["approval_request"], "APR-001")
		self.assertEqual(admin_row["approval_task"], "APT-001")
		self.assertTrue(admin_row["can_decide"])
		self.assertEqual(admin_row["submitted_on"], "2026-12-29 10:00:00")

		staff_row = workspace._serialize_todo_row(
			row,
			{"staff@t.local": "Staff One"},
			ap_map,
			{"APR-001": "APT-001"},
			can_act_role=False,
		)
		self.assertFalse(staff_row["can_decide"])

	def test_get_workspace_items_todo_counts_and_approval_filter(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin", "account": {"full_name": "Admin", "email": "admin@t.local"}}
		todo_rows = [
			{"name": "TD-1", "description": "Pending task", "status": "Cancelled", "priority": "High", "allocated_to": "staff@t.local", "owner": "staff@t.local"},
			{"name": "TD-2", "description": "Open task", "status": "Open", "priority": "Medium", "allocated_to": "staff@t.local", "owner": "staff@t.local"},
			{"name": "TD-3", "description": "Done task", "status": "Closed", "priority": "Low", "allocated_to": "staff@t.local", "owner": "staff@t.local"},
			{"name": "TD-4", "description": "Rejected task", "status": "Cancelled", "priority": "Medium", "allocated_to": "staff@t.local", "owner": "staff@t.local"},
			{"name": "TD-5", "description": "Other tenant", "status": "Open", "priority": "Low", "allocated_to": "other@ext.local", "owner": "other@ext.local"},
		]
		ap_map = {
			"TD-1": {"name": "APR-1", "status": "Pending", "requested_on": "2026-12-29 11:00:00"},
			"TD-4": {"name": "APR-4", "status": "Rejected", "final_comment": "Missing details"},
		}
		fake_db = SimpleNamespace(table_exists=lambda dt: dt == "ToDo", sql=lambda *_a, **_k: [])

		def _fake_get_all(doctype, **_kwargs):
			if doctype == "ToDo":
				return todo_rows
			if doctype == "User":
				return [
					SimpleNamespace(name="admin@t.local", full_name="Admin", email="admin@t.local"),
					SimpleNamespace(name="staff@t.local", full_name="Staff One", email="staff@t.local"),
				]
			return []

		with (
			patch.dict(frappe.__dict__, {"db": fake_db}),
			patch.object(workspace, "require_module_access", return_value=admin_ctx),
			patch.object(workspace, "require_doctype_permission", return_value={"read": 1, "write": 1, "create": 1, "if_owner": 1}),
			patch.object(workspace, "list_tenant_user_names", return_value=["admin@t.local", "staff@t.local"]),
			patch.object(workspace, "_get_todo_approval_map", return_value=ap_map),
			patch.object(workspace, "_get_open_approval_task_map", return_value={"APR-1": "APT-1"}),
			patch("frappe.get_all", side_effect=_fake_get_all),
		):
			out = workspace.get_workspace_items("todo", approval_status="Pending Approval")

		self.assertTrue(out["is_admin"])
		self.assertEqual(out["counts"], {"all": 4, "open": 1, "pending_approval": 1, "approved": 0, "rejected": 1, "completed": 1})
		self.assertEqual(len(out["rows"]), 1)
		self.assertEqual(out["rows"][0]["name"], "TD-1")
		self.assertEqual(out["rows"][0]["approval_task"], "APT-1")
		self.assertTrue(out["rows"][0]["can_decide"])

	def test_save_todo_per_task_approval_when_global_policy_off(self):
		staff_ctx = {"user": "staff@t.local", "role_mode": "staff", "account": {"full_name": "Staff One", "email": "staff@t.local"}}
		inserted = {}

		class _FakeDoc:
			def __init__(self, payload):
				self.__dict__.update(payload)
				self.name = "TD-NEW"
				self.owner = "staff@t.local"

			def insert(self, ignore_permissions=False):
				inserted["status"] = self.status
				inserted["ignore_permissions"] = ignore_permissions
				return self

			def as_dict(self):
				return dict(self.__dict__)

		fake_db = SimpleNamespace(commit=lambda: None)
		with (
			patch.dict(frappe.__dict__, {"db": fake_db}),
			patch.object(workspace, "require_module_access", return_value=staff_ctx),
			patch.object(workspace, "require_active_entitlement", return_value=staff_ctx),
			patch.object(workspace, "require_doctype_permission", return_value={"read": 1, "write": 1, "create": 1, "if_owner": 1}),
			patch.object(workspace, "_is_todo_approval_required", return_value=False),
			patch.object(workspace, "_create_todo_approval_request", return_value={"name": "APR-NEW", "status": "Pending"}) as mock_req,
			patch.object(workspace, "_get_todo_approval_map", return_value={"TD-NEW": {"name": "APR-NEW", "status": "Pending", "requested_on": "2026-12-29 12:00:00"}}),
			patch("frappe.get_doc", side_effect=lambda payload: _FakeDoc(payload)),
			patch("frappe.get_all", return_value=[SimpleNamespace(name="staff@t.local", full_name="Staff One", email="staff@t.local")]),
		):
			out = workspace.save_todo("Submit report", description="Q4", priority="High", status="Closed", allocated_to="staff@t.local", request_approval=1)

		self.assertEqual(inserted["status"], "Cancelled")
		mock_req.assert_called_once()
		self.assertEqual(out["approval_status"], "Pending Approval")
		self.assertFalse(out["can_decide"])

	def test_event_validation_and_tenant_isolation(self):
		self.assertIsNotNone(workspace._parse_event_datetime("2026-12-30T10:30", "Start", required=True))
		with self.assertRaises(frappe.ValidationError):
			workspace._parse_event_datetime("not-a-date", "Start", required=True)
		with self.assertRaises(frappe.ValidationError):
			workspace._parse_event_datetime("", "Start", required=True)

		self.assertTrue(workspace._is_safe_http_url("https://meet.example.com/abc"))
		self.assertFalse(workspace._is_safe_http_url("javascript:alert(1)"))
		with self.assertRaises(frappe.ValidationError):
			workspace._validate_event_location("javascript:alert(1)")

		allowed = {"admin@t.local", "sales@t.local", "staff@t.local"}
		self.assertEqual(
			workspace._parse_event_participants('["sales@t.local", "staff@t.local", "sales@t.local"]', allowed),
			["sales@t.local", "staff@t.local"],
		)
		with self.assertRaises(frappe.PermissionError):
			workspace._parse_event_participants(["Administrator"], allowed)

		tenant_users = {"admin@t.local", "sales@t.local", "staff@t.local", "ops@t.local"}
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		sales_ctx = {"user": "sales@t.local", "role_mode": "staff"}
		staff_ctx = {"user": "staff@t.local", "role_mode": "staff"}

		priv_event = {"owner": "sales@t.local", "event_type": "Private"}
		pub_event = {"owner": "sales@t.local", "event_type": "Public"}
		platform_event = {"owner": "Administrator", "event_type": "Private"}

		self.assertTrue(workspace._event_is_visible(priv_event, ["sales@t.local"], admin_ctx, tenant_users))
		self.assertTrue(workspace._event_is_visible(priv_event, ["sales@t.local"], sales_ctx, tenant_users))
		self.assertFalse(workspace._event_is_visible(priv_event, ["sales@t.local"], staff_ctx, tenant_users))
		self.assertTrue(workspace._event_is_visible(priv_event, ["sales@t.local", "staff@t.local"], staff_ctx, tenant_users))
		self.assertTrue(workspace._event_is_visible(pub_event, [], staff_ctx, tenant_users))
		self.assertFalse(workspace._event_is_visible(platform_event, [], admin_ctx, tenant_users))

		self.assertTrue(workspace._can_modify_event(priv_event, [], sales_ctx, tenant_users))
		self.assertFalse(workspace._can_modify_event(priv_event, ["staff@t.local"], staff_ctx, tenant_users))
		self.assertTrue(workspace._can_modify_event(priv_event, [], admin_ctx, tenant_users))
		self.assertFalse(workspace._can_modify_event(platform_event, [], admin_ctx, tenant_users))

	def test_save_event_rejects_end_before_start_and_missing_delete_perm(self):
		staff_ctx = {"user": "sales@t.local", "role_mode": "staff", "roles": ["sales department"]}
		with (
			patch.object(workspace, "require_module_access", return_value=staff_ctx),
			patch.object(workspace, "require_active_entitlement", return_value=staff_ctx),
			patch.object(workspace, "require_doctype_permission", return_value={"read": 1, "write": 1, "create": 1, "delete": 0}),
		):
			with self.assertRaises(frappe.ValidationError):
				workspace.save_event(
					subject="Backwards meeting",
					starts_on="2026-12-30T14:00",
					ends_on="2026-12-30T13:00",
				)

		with (
			patch.object(workspace, "require_module_access", return_value=staff_ctx),
			patch.object(workspace, "require_active_entitlement", return_value=staff_ctx),
			patch.object(workspace, "require_doctype_permission", side_effect=frappe.PermissionError("No delete perm")),
		):
			with self.assertRaises(frappe.PermissionError):
				workspace.delete_event("EV-1")

	def test_event_notifications_dedup_and_staff_inbox_deeplink(self):
		inserted_docs = []

		class _FakeNotif:
			def __init__(self, payload):
				self.__dict__.update(payload)

			def insert(self, ignore_permissions=False):
				inserted_docs.append(dict(self.__dict__))
				return self

		existing_calls = {"count": 0}

		def _fake_exists(dt, filters=None):
			if dt == "Notification Log":
				existing_calls["count"] += 1
				# First call: does not exist yet; second call: already exists (dedup!).
				return existing_calls["count"] > 1
			return False

		fake_db = SimpleNamespace(
			table_exists=lambda dt: dt == "Notification Log",
			get_value=lambda dt, name, field: "Tenant Admin",
			exists=_fake_exists,
		)
		with (
			patch.dict(frappe.__dict__, {"db": fake_db}),
			patch("frappe.get_doc", side_effect=lambda payload: _FakeNotif(payload)),
		):
			workspace._notify_event_participants(
				["sales@t.local", "admin@t.local"],
				"Q1 Kickoff",
				"EV00010",
				"admin@t.local",
				"Invited",
				starts_on="2027-01-05 10:00:00",
				ends_on="2027-01-05 11:00:00",
				location="Room A",
			)
			# Calling again with identical unread notification must NOT insert duplicate.
			workspace._notify_event_participants(
				["sales@t.local"],
				"Q1 Kickoff",
				"EV00010",
				"admin@t.local",
				"Invited",
				starts_on="2027-01-05 10:00:00",
				ends_on="2027-01-05 11:00:00",
				location="Room A",
			)
		self.assertEqual(len(inserted_docs), 1)
		self.assertEqual(inserted_docs[0]["for_user"], "sales@t.local")
		self.assertIn("Event Invited: Q1 Kickoff", inserted_docs[0]["subject"])
		self.assertIn("Tenant Admin", inserted_docs[0]["description"])

		# Staff/Sales inbox returns personal Event notification with calendar/<name> deep link and no admin alerts.
		staff_ctx = {"user": "sales@t.local", "role_mode": "staff", "roles": ["sales department"]}
		notif_row = SimpleNamespace(
			name="NL-1",
			title=None,
			subject="Event Invited: Q1 Kickoff (2027-01-05 10:00–11:00)",
			description="Event: Q1 Kickoff | Organizer: Tenant Admin",
			type="Alert",
			read=0,
			from_user="admin@t.local",
			document_type="Event",
			document_name="EV00010",
			creation="2026-12-30 10:00:00",
		)
		fake_db_notif = SimpleNamespace(
			table_exists=lambda dt: dt == "Notification Log",
			count=lambda *_a, **_k: 1,
			exists=lambda *_a, **_k: False,
		)

		def _fake_get_all(dt, **_kw):
			if dt == "Notification Log":
				return [notif_row]
			if dt == "User":
				return [SimpleNamespace(name="admin@t.local", full_name="Tenant Admin", email="admin@t.local")]
			return []

		with (
			patch.dict(frappe.__dict__, {"db": fake_db_notif}),
			patch.object(notifications, "require_tenant_member", return_value=staff_ctx),
			patch("frappe.get_all", side_effect=_fake_get_all),
		):
			inbox = notifications.get_notifications()
		self.assertFalse(inbox["is_admin"])
		self.assertEqual(inbox["system_alerts"], [])
		self.assertEqual(inbox["unread_count"], 1)
		self.assertEqual(inbox["notifications"][0]["link"], "calendar/EV00010")
		self.assertEqual(inbox["notifications"][0]["from_user_name"], "Tenant Admin")

	def test_todo_assignment_notifications_dedup_and_deeplink(self):
		inserted_docs = []

		class _FakeNotif:
			def __init__(self, payload):
				self.__dict__.update(payload)

			def insert(self, ignore_permissions=False):
				inserted_docs.append(dict(self.__dict__))
				return self

		seen = {"count": 0}

		def _fake_exists(dt, filters=None):
			if dt == "Notification Log":
				seen["count"] += 1
				return seen["count"] > 1
			return False

		fake_db = SimpleNamespace(
			table_exists=lambda dt: dt == "Notification Log",
			get_value=lambda dt, name, field: "Tenant Admin",
			exists=_fake_exists,
		)
		with (
			patch.dict(frappe.__dict__, {"db": fake_db}),
			patch("frappe.get_doc", side_effect=lambda payload: _FakeNotif(payload)),
		):
			workspace._notify_todo_assignee(
				"sales@t.local", "Call Acme", "TD-99", "admin@t.local", "Assigned",
				due_date="2026-12-31", priority="High", description="Discuss renewal",
			)
			workspace._notify_todo_assignee(
				"sales@t.local", "Call Acme", "TD-99", "admin@t.local", "Assigned",
				due_date="2026-12-31", priority="High", description="Discuss renewal",
			)
			# Self-assignment must not notify self.
			workspace._notify_todo_assignee("admin@t.local", "Self task", "TD-100", "admin@t.local", "Assigned")

		self.assertEqual(len(inserted_docs), 1)
		self.assertEqual(inserted_docs[0]["for_user"], "sales@t.local")
		self.assertIn("Task Assigned: Call Acme", inserted_docs[0]["subject"])
		self.assertIn("Due 2026-12-31", inserted_docs[0]["subject"])
		self.assertIn("High", inserted_docs[0]["subject"])
		self.assertIn("Tenant Admin", inserted_docs[0]["description"])

		# Notification inbox deep-links ToDo directly to todo/<name>
		staff_ctx = {"user": "sales@t.local", "role_mode": "staff", "roles": ["sales department"]}
		todo_notif = SimpleNamespace(
			name="NL-TD",
			title=None,
			subject="Task Assigned: Call Acme (Due 2026-12-31 | High)",
			description="Task: Call Acme | From: Tenant Admin",
			type="Alert",
			read=0,
			from_user="admin@t.local",
			document_type="ToDo",
			document_name="TD-99",
			creation="2026-12-30 10:40:00",
		)
		fake_db_notif = SimpleNamespace(
			table_exists=lambda dt: dt == "Notification Log",
			count=lambda *_a, **_k: 1,
			exists=lambda *_a, **_k: False,
		)
		with (
			patch.dict(frappe.__dict__, {"db": fake_db_notif}),
			patch.object(notifications, "require_tenant_member", return_value=staff_ctx),
			patch("frappe.get_all", side_effect=lambda dt, **_kw: [todo_notif] if dt == "Notification Log" else [SimpleNamespace(name="admin@t.local", full_name="Tenant Admin", email="admin@t.local")]),
		):
			inbox = notifications.get_notifications()
		self.assertEqual(inbox["notifications"][0]["link"], "todo/TD-99")


if __name__ == "__main__":
	unittest.main()
