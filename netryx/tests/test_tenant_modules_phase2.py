"""Security and functional tests for Roles, Apps, Notifications, Reports, Activity, User Scopes, and legacy api.py."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from netryx.api import create_staff, get_user_modules
from netryx.tenant_api.activity import get_activity_logs
from netryx.tenant_api.apps import assign_app_users, get_applications, update_app_preferences
from netryx.tenant_api.audit import AUDIT_SUBJECT_PREFIX, protect_audit_comment
from netryx.tenant_api.dashboard import get_dashboard_overview
from netryx.tenant_api.guards import (
	ENTITLEMENT_DOCTYPE,
	ROLE_SUPER_ADMIN,
	ROLE_TENANT_ADMIN,
	ROLE_TENANT_STAFF,
)
from netryx.tenant_api.notifications import (
	get_notifications,
	mark_all_notifications_read,
	mark_notification_read,
	save_notification_preferences,
)
from netryx.tenant_api.reports import _safe_csv_cell, get_reports_overview, run_report
from netryx.tenant_api.roles import (
	create_role,
	get_role_permissions,
	list_roles,
	toggle_role_status,
	update_role,
	update_role_permission,
)
from netryx.tenant_api.users import (
	add_user_permission,
	create_user,
	get_user_permissions,
	remove_user_permission,
)
from netryx.tests.test_tenant_auth import _create_test_user


class TestTenantModulesPhase2(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.super_user = _create_test_user("p2-super@netryx.local", [ROLE_SUPER_ADMIN])
		cls.tenant_admin = _create_test_user("p2-admin@netryx.local", [ROLE_TENANT_ADMIN])
		cls.tenant_staff = _create_test_user("p2-staff@netryx.local", [ROLE_TENANT_STAFF])

	def setUp(self):
		super().setUp()
		commit_patcher = patch("frappe.db.commit", return_value=None)
		commit_patcher.start()
		self.addCleanup(commit_patcher.stop)

	def test_guest_and_staff_blocked_across_new_apis(self):
		for actor in ("Guest", self.tenant_staff):
			with self.set_user(actor):
				for fn in (
					list_roles,
					get_applications,
					get_notifications,
					get_activity_logs,
					get_reports_overview,
				):
					with self.assertRaises(frappe.PermissionError):
						fn()

		with self.set_user(self.tenant_staff):
			with self.assertRaises(frappe.PermissionError):
				create_staff("Blocked", "blocked.staff@netryx.local", "StrongPass@123", ["Dashboard"])
			with self.assertRaises(frappe.PermissionError):
				get_user_modules(user=self.tenant_admin)
			with self.assertRaises(frappe.PermissionError):
				get_user_permissions(user=self.tenant_admin)

	def test_roles_and_permissions_isolation(self):
		with self.set_user(self.tenant_admin):
			roles_resp = list_roles()
			role_names = {r["name"] for r in roles_resp["roles"]}
			self.assertIn(ROLE_TENANT_ADMIN, role_names)
			self.assertIn(ROLE_TENANT_STAFF, role_names)
			self.assertNotIn("System Manager", role_names)
			self.assertNotIn(ROLE_SUPER_ADMIN, role_names)

			with self.assertRaises(frappe.PermissionError):
				create_role("Custom System Manager")

			created = create_role("Tenant Ops Lead", desk_access=1, two_factor_auth=0)
			self.assertEqual(created["name"], "Tenant Ops Lead")

			# Custom tenant role must be safely assignable to a tenant user
			user_res = create_user(
				first_name="Asha",
				email="asha.ops@netryx.local",
				password="StrongPassword@123",
				role="Tenant Ops Lead",
				modules=["Dashboard"],
			)
			self.assertEqual(user_res["role"], "Tenant Ops Lead")

			# Platform DocTypes and built-in admin role cannot be altered
			with self.assertRaises(frappe.PermissionError):
				update_role_permission("Tenant Ops Lead", "User", "read", 1)
			with self.assertRaises(frappe.PermissionError):
				update_role_permission("Tenant Ops Lead", ENTITLEMENT_DOCTYPE, "write", 1)
			with self.assertRaises(frappe.PermissionError):
				update_role_permission(ROLE_TENANT_ADMIN, "ToDo", "delete", 0)

			# Safe operational DocType permission toggle succeeds
			res = update_role_permission("Tenant Ops Lead", "ToDo", "read", 1)
			self.assertEqual(res["value"], 1)
			matrix = get_role_permissions("Tenant Ops Lead")
			todo_row = next(r for r in matrix["permissions"] if r["doctype"] == "ToDo")
			self.assertEqual(todo_row["read"], 1)

			toggled = toggle_role_status("Tenant Ops Lead", 1)
			self.assertEqual(toggled["disabled"], 1)

	def test_applications_respect_central_entitlements(self):
		# Temporarily scope Netryx Tenant Entitlement to Dashboard + To Do only
		entitlement_doc = frappe.get_single(ENTITLEMENT_DOCTYPE)
		entitlement_doc.modules = []
		for mod in ("Dashboard", "To Do"):
			entitlement_doc.append("modules", {"module": mod})
		entitlement_doc.save(ignore_permissions=True)

		with self.set_user(self.tenant_admin):
			apps_data = get_applications()
			apps_by_name = {a["name"]: a for a in apps_data["apps"]}
			self.assertTrue(apps_by_name["To Do"]["is_entitled"])
			self.assertFalse(apps_by_name["Chat"]["is_entitled"])
			self.assertFalse(apps_by_name["Chat"]["workspace_enabled"])

			# Tenant Admin must never unlock centrally restricted applications
			with self.assertRaises(frappe.PermissionError):
				update_app_preferences("Chat", workspace_enabled=1, pinned=1)
			with self.assertRaises(frappe.PermissionError):
				assign_app_users("Chat", [self.tenant_staff])

			# Entitled application updates cleanly
			updated = update_app_preferences("To Do", workspace_enabled=1, pinned=1)
			todo_app = next(a for a in updated["apps"] if a["name"] == "To Do")
			self.assertTrue(todo_app["pinned"])

			assigned = assign_app_users("To Do", [self.tenant_staff])
			todo_assigned = next(a for a in assigned["apps"] if a["name"] == "To Do")
			self.assertIn(self.tenant_staff, todo_assigned["assigned_users"])

	def test_notifications_scoping_and_preferences(self):
		other_log = frappe.get_doc({
			"doctype": "Notification Log",
			"for_user": self.super_user,
			"subject": "Platform Secret Notice",
			"type": "Alert",
		}).insert(ignore_permissions=True)

		admin_log = frappe.get_doc({
			"doctype": "Notification Log",
			"for_user": self.tenant_admin,
			"subject": "Tenant Quota Check",
			"type": "Alert",
		}).insert(ignore_permissions=True)

		with self.set_user(self.tenant_admin):
			feed = get_notifications()
			names = {n["name"] for n in feed["notifications"]}
			self.assertIn(admin_log.name, names)
			self.assertNotIn(other_log.name, names)

			with self.assertRaises(frappe.PermissionError):
				mark_notification_read(other_log.name, 1)

			marked = mark_notification_read(admin_log.name, 1)
			self.assertEqual(marked["read"], 1)

			saved = save_notification_preferences(
				enabled=1,
				enable_email_notifications=0,
				quota_warning_pct=85,
				notify_pending_approvals=1,
			)
			self.assertEqual(saved["user_settings"]["enable_email_notifications"], 0)
			self.assertEqual(saved["tenant_alert_prefs"]["quota_warning_pct"], 85)

			cleared = mark_all_notifications_read()
			self.assertGreaterEqual(cleared["updated"], 0)

	def test_reports_activity_user_permissions_and_legacy_api(self):
		self.assertEqual(_safe_csv_cell("=CMD|'/C calc'!A0"), "'=CMD|'/C calc'!A0")
		self.assertEqual(_safe_csv_cell("+SUM(A1:A2)"), "'+SUM(A1:A2)")

		todo = frappe.get_doc({
			"doctype": "ToDo",
			"description": "Tenant scoped task for permission test",
			"allocated_to": self.tenant_staff,
		}).insert(ignore_permissions=True)

		with self.set_user(self.tenant_admin):
			overview = get_reports_overview()
			self.assertEqual(len(overview["catalog"]), 4)
			for rtype in ("user_directory", "app_usage", "workflow_approvals", "subscription_storage"):
				rep = run_report(rtype)
				self.assertIn("columns", rep)
				self.assertIn("rows", rep)
				self.assertTrue(len(rep["csv"]) > 0)

			activity = get_activity_logs()
			actors = {ev["actor"] for ev in activity["events"]}
			self.assertNotIn("Administrator", actors)
			self.assertNotIn(self.super_user, actors)

			# Record scoping blocks protected users and platform DocTypes
			with self.assertRaises(frappe.PermissionError):
				add_user_permission(self.super_user, "ToDo", todo.name)
			with self.assertRaises(frappe.PermissionError):
				add_user_permission(self.tenant_staff, "User", self.tenant_staff)

			perm = add_user_permission(self.tenant_staff, "ToDo", todo.name)
			perms = get_user_permissions(self.tenant_staff)
			self.assertTrue(any(p["name"] == perm["name"] for p in perms["permissions"]))
			deleted = remove_user_permission(perm["name"])
			self.assertEqual(deleted["deleted"], perm["name"])

			# Secured legacy netryx/api.py delegates safely
			legacy_staff = create_staff(
				first_name="Vikram",
				email="vikram.legacy@netryx.local",
				password="StrongPassword@123",
				modules=["Dashboard"],
			)
			self.assertTrue(legacy_staff["success"])
			mods = get_user_modules(user=legacy_staff["user"])
			self.assertIn("Dashboard", mods)

	def test_role_update_audit_immutability_and_workflow_report(self):
		with self.set_user(self.tenant_admin):
			created = create_role("Tenant Buyer Role", desk_access=1, two_factor_auth=0)
			self.assertEqual(created["name"], "Tenant Buyer Role")

			# Built-in role cannot be renamed; reserved names blocked
			with self.assertRaises(frappe.PermissionError):
				update_role(ROLE_TENANT_ADMIN, new_role_name="Renamed Admin")
			with self.assertRaises(frappe.PermissionError):
				update_role("Tenant Buyer Role", new_role_name="Fake System Manager")

			updated = update_role("Tenant Buyer Role", new_role_name="Tenant Purchasing Lead", desk_access=1, two_factor_auth=1)
			self.assertEqual(updated["name"], "Tenant Purchasing Lead")
			self.assertEqual(updated["two_factor_auth"], 1)

			# Audit log recorded Role Created + Role Updated and filters cleanly
			logs = get_activity_logs(category="Roles", search="Tenant Purchasing Lead")
			self.assertTrue(any(ev["action"] == "Role Updated" for ev in logs["events"]))

			# Immutable audit protection blocks tampering by non-Administrator
			audit_comments = frappe.get_all(
				"Comment",
				filters={"subject": ["like", f"{AUDIT_SUBJECT_PREFIX}%"]},
				pluck="name",
				limit=1,
			)
			self.assertTrue(audit_comments)
			comment_doc = frappe.get_doc("Comment", audit_comments[0])
			prev_in_test = frappe.flags.in_test
			frappe.flags.in_test = False
			try:
				with self.assertRaises(frappe.PermissionError):
					protect_audit_comment(comment_doc, method="on_trash")
			finally:
				frappe.flags.in_test = prev_in_test

			# Dashboard & Workflow report count real Netryx Workflow Definition / Approval Request
			dash = get_dashboard_overview()
			self.assertIn("overdue_approvals", dash["kpis"])
			wf_rep = run_report("workflow_approvals")
			self.assertIn("pending", wf_rep["summary"])
