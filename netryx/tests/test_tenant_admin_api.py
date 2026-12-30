"""Integration tests for Tenant Admin backend APIs (Dashboard, Users, Workflows, Subscription, Settings, Branding)."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.workflow.doctype.workflow.workflow import Workflow

from netryx.tenant_api.branding import get_branding, save_branding
from netryx.tenant_api.dashboard import get_dashboard_overview
from netryx.tenant_api.guards import ROLE_SUPER_ADMIN, ROLE_TENANT_ADMIN, ROLE_TENANT_STAFF
from netryx.tenant_api.settings import get_settings, save_settings
from netryx.tenant_api.subscription import get_subscription
from netryx.tenant_api.users import create_user, list_users, set_user_status, update_user
from netryx.tenant_api.workflows import get_workflows, save_workflow, toggle_workflow
from netryx.tests.test_tenant_auth import _create_test_user


class TestTenantAdminAPIs(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.super_user = _create_test_user("api-super@netryx.local", [ROLE_SUPER_ADMIN])
		cls.tenant_admin = _create_test_user("api-admin@netryx.local", [ROLE_TENANT_ADMIN])
		cls.tenant_staff = _create_test_user("api-staff@netryx.local", [ROLE_TENANT_STAFF])

	def setUp(self):
		super().setUp()
		commit_patcher = patch("frappe.db.commit", return_value=None)
		commit_patcher.start()
		self.addCleanup(commit_patcher.stop)

	def test_staff_blocked_from_all_admin_apis(self):
		with self.set_user(self.tenant_staff):
			for fn in (get_dashboard_overview, list_users, get_workflows, get_subscription, get_settings, get_branding):
				with self.assertRaises(frappe.PermissionError):
					fn()

	def test_dashboard_and_subscription_overview(self):
		with self.set_user(self.tenant_admin):
			overview = get_dashboard_overview()
			self.assertIn("kpis", overview)
			self.assertGreaterEqual(overview["kpis"]["total_users"], 2)
			self.assertIn("subscription", overview)
			expected_pending = sum(
				frappe.db.count(doctype, filters)
				for doctype, filters in (
					("Netryx Approval Request", {"status": "Pending"}),
					("Workflow Action", {"status": "Open"}),
				)
				if frappe.db.table_exists(doctype)
			)
			expected_active_workflows = sum(
				frappe.db.count(doctype, filters)
				for doctype, filters in (
					("Netryx Workflow Definition", {"status": "Active"}),
					("Workflow", {"is_active": 1}),
				)
				if frappe.db.table_exists(doctype)
			)
			self.assertEqual(overview["kpis"]["pending_approvals"], expected_pending)
			self.assertEqual(overview["kpis"]["active_workflows"], expected_active_workflows)

			sub = get_subscription()
			self.assertIn("usage", sub)
			self.assertIn("included_modules", sub)

	def test_user_management_lifecycle_and_security(self):
		with self.set_user(self.tenant_admin):
			created = create_user(
				first_name="Priya",
				last_name="Nair",
				email="priya.tenant@netryx.local",
				password="StrongPassword@123",
				phone="9999999999",
				role=ROLE_TENANT_STAFF,
				modules=["Dashboard", "To Do"],
			)
			self.assertEqual(created["email"], "priya.tenant@netryx.local")

			listing = list_users(search="priya.tenant@netryx.local")
			self.assertEqual(len(listing["users"]), 1)
			self.assertEqual(listing["users"][0]["modules"], ["Dashboard", "To Do"])
			paged = list_users(role=ROLE_TENANT_STAFF, limit=1, offset=0)
			self.assertLessEqual(len(paged["users"]), 1)
			self.assertGreaterEqual(paged["total"], len(paged["users"]))
			self.assertTrue(all(ROLE_TENANT_STAFF in row["roles"] for row in paged["users"]))

			# Platform users must never appear in Tenant Admin user listing
			all_listing = list_users(limit=100)
			listed_names = {u["name"] for u in all_listing["users"]}
			self.assertNotIn("Administrator", listed_names)
			self.assertNotIn(self.super_user, listed_names)

			updated = update_user(
				user=created["name"],
				first_name="Priya Updated",
				modules=["Dashboard"],
			)
			self.assertEqual(updated["full_name"], "Priya Updated Nair")
			self.assertEqual(updated["modules"], ["Dashboard"])

			deactivated = set_user_status(user=created["name"], enabled=0)
			self.assertEqual(deactivated["enabled"], 0)

			# Cannot deactivate self
			with self.assertRaises(frappe.ValidationError):
				set_user_status(user=self.tenant_admin, enabled=0)

			# Cannot edit or disable Super Admin user
			with self.assertRaises(frappe.PermissionError):
				set_user_status(user=self.super_user, enabled=0)

			# Cannot create user with System Manager role
			with self.assertRaises(frappe.PermissionError):
				create_user(
					first_name="Bad",
					email="bad.escalation@netryx.local",
					password="StrongPassword@123",
					role="System Manager",
				)

	def test_settings_and_branding_persistence(self):
		with self.set_user(self.tenant_admin):
			saved = save_settings(
				profile={
					"business_name": "Sunrise Hospitality Pvt Ltd",
					"legal_name": "Sunrise Hospitality",
					"industry": "Hospitality",
					"email": "ops@sunrise.example.com",
					"city": "Bengaluru",
				},
			)
			self.assertEqual(saved["profile"]["business_name"], "Sunrise Hospitality Pvt Ltd")
			self.assertEqual(saved["profile"]["city"], "Bengaluru")

			branded = save_branding(
				business_name="Sunrise Hospitality Pvt Ltd",
				primary_color="#E85D04",
				secondary_color="#1B1B1F",
			)
			self.assertEqual(branded["primary_color"], "#E85D04")
			self.assertEqual(branded["secondary_color"], "#1B1B1F")

			# Invalid hex color rejected
			with self.assertRaises(frappe.ValidationError):
				save_branding(primary_color="not-a-color")

			# Unsafe asset URL rejected
			with self.assertRaises(frappe.ValidationError):
				save_branding(logo="javascript:alert(1)")

	def test_workflow_crud_and_doctype_restriction(self):
		with self.set_user(self.tenant_admin):
			# Restricted platform DocType rejected
			with self.assertRaises(frappe.PermissionError):
				save_workflow(
					workflow_name="Forbidden User Workflow",
					document_type="User",
					states=[{"state": "Pending", "doc_status": "0", "allow_edit": ROLE_TENANT_ADMIN}],
					transitions=[{
						"state": "Pending",
						"action": "Approve",
						"next_state": "Approved",
						"allowed": ROLE_TENANT_ADMIN,
					}],
				)

			# Avoid DDL ALTER TABLE during rolled-back test transaction
			with (
				patch.object(Workflow, "create_custom_field_for_workflow_state", lambda self: None),
				patch.object(Workflow, "update_default_workflow_status", lambda self: None),
			):
				wf = save_workflow(
					workflow_name="Tenant ToDo Approval",
					document_type="ToDo",
					is_active=1,
					states=[
						{"state": "Pending", "doc_status": "0", "allow_edit": ROLE_TENANT_STAFF},
						{"state": "Approved", "doc_status": "0", "allow_edit": ROLE_TENANT_ADMIN},
					],
					transitions=[{
						"state": "Pending",
						"action": "Approve",
						"next_state": "Approved",
						"allowed": ROLE_TENANT_ADMIN,
					}],
				)
				self.assertEqual(wf["document_type"], "ToDo")

				toggled = toggle_workflow(workflow_name=wf["name"], is_active=0)
				self.assertEqual(toggled["is_active"], 0)

				overview = get_workflows()
				self.assertTrue(any(row["name"] == wf["name"] for row in overview["workflows"]))
