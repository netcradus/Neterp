"""Tests for Netryx role separation, authentication context, /netryx vs /tenant redirects, and access guards."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from netryx.tenant_api.auth import build_session_context, get_session_context
from netryx.tenant_api.guards import (
	LEGACY_ROLE_TENANT_ADMIN,
	LEGACY_ROLE_TENANT_STAFF,
	ROLE_SUPER_ADMIN,
	ROLE_TENANT_ADMIN,
	ROLE_TENANT_STAFF,
	assert_manageable_tenant_user,
	require_super_admin,
	require_tenant_admin,
	resolve_role_mode,
	validate_assignable_roles,
)
from netryx.www.netryx import get_context as get_netryx_context
from netryx.www.tenant import get_context as get_tenant_context


def _ensure_role(role_name: str, home_page: str = "/tenant"):
	if not frappe.db.exists("Role", role_name):
		frappe.get_doc({
			"doctype": "Role",
			"role_name": role_name,
			"desk_access": 1,
			"home_page": home_page,
		}).insert(ignore_permissions=True)


def _create_test_user(email: str, roles: list[str], user_type: str = "System User", enabled: int = 1) -> str:
	for role_name in roles:
		_ensure_role(role_name, "/netryx" if role_name == ROLE_SUPER_ADMIN else "/tenant")

	existing = frappe.db.get_value("User", {"email": email}, "name") or (
		email if frappe.db.exists("User", email) else None
	)
	if existing:
		doc = frappe.get_doc("User", existing)
		doc.enabled = enabled
		doc.user_type = user_type
		doc.roles = []
		for role_name in roles:
			doc.append("roles", {"role": role_name})
		doc.save(ignore_permissions=True)
		return doc.name

	doc = frappe.get_doc({
		"doctype": "User",
		"email": email,
		"first_name": email.split("@", 1)[0].title(),
		"enabled": enabled,
		"user_type": user_type,
		"send_welcome_email": 0,
		"roles": [{"role": role_name} for role_name in roles],
	})
	doc.insert(ignore_permissions=True)
	return doc.name


class TestTenantAuth(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.super_user = _create_test_user("test-super@netryx.local", [ROLE_SUPER_ADMIN])
		cls.tenant_admin = _create_test_user("test-tenant-admin@netryx.local", [ROLE_TENANT_ADMIN])
		cls.legacy_tenant_admin = _create_test_user("test-legacy-admin@netryx.local", [LEGACY_ROLE_TENANT_ADMIN])
		cls.tenant_staff = _create_test_user("test-tenant-staff@netryx.local", [ROLE_TENANT_STAFF])
		cls.legacy_tenant_staff = _create_test_user("test-legacy-staff@netryx.local", [LEGACY_ROLE_TENANT_STAFF])
		cls.website_user = _create_test_user("test-website@netryx.local", [], user_type="Website User")
		cls.unassigned_user = _create_test_user("test-unassigned@netryx.local", [])
		cls.disabled_admin = _create_test_user("test-disabled@netryx.local", [ROLE_TENANT_ADMIN], enabled=0)

	def test_resolve_role_mode_for_personas(self):
		self.assertEqual(resolve_role_mode("Administrator"), "super")
		self.assertEqual(resolve_role_mode(self.super_user), "super")
		self.assertEqual(resolve_role_mode(self.tenant_admin), "admin")
		self.assertEqual(resolve_role_mode(self.legacy_tenant_admin), "admin")
		self.assertEqual(resolve_role_mode(self.tenant_staff), "staff")
		self.assertEqual(resolve_role_mode(self.legacy_tenant_staff), "staff")

	def test_reject_guest_disabled_website_and_unassigned_users(self):
		for blocked in ("Guest", self.website_user, self.unassigned_user, self.disabled_admin):
			with self.assertRaises(frappe.PermissionError):
				resolve_role_mode(blocked)

	def test_tenant_admin_cannot_access_super_admin_guards(self):
		with self.set_user(self.tenant_admin):
			ctx = get_session_context()
			self.assertEqual(ctx["role_mode"], "admin")
			self.assertFalse(ctx["can_switch_role"])
			self.assertEqual(ctx["home_route"], "/tenant")

			admin_ctx = require_tenant_admin()
			self.assertEqual(admin_ctx["role_mode"], "admin")

			with self.assertRaises(frappe.PermissionError):
				require_super_admin()

	def test_tenant_staff_cannot_access_admin_or_super_guards(self):
		with self.set_user(self.tenant_staff):
			ctx = build_session_context()
			self.assertEqual(ctx["role_mode"], "staff")
			self.assertFalse(ctx["can_switch_role"])

			with self.assertRaises(frappe.PermissionError):
				require_tenant_admin()

			with self.assertRaises(frappe.PermissionError):
				require_super_admin()

	def test_role_escalation_and_platform_user_protection(self):
		for forbidden_role in ("Administrator", "System Manager", ROLE_SUPER_ADMIN):
			with self.assertRaises(frappe.PermissionError):
				validate_assignable_roles([ROLE_TENANT_STAFF, forbidden_role])

		allowed = validate_assignable_roles([ROLE_TENANT_STAFF, ROLE_TENANT_ADMIN])
		self.assertEqual(allowed, [ROLE_TENANT_STAFF, ROLE_TENANT_ADMIN])

		for protected_user in ("Administrator", self.super_user, self.unassigned_user):
			with self.assertRaises(frappe.PermissionError):
				assert_manageable_tenant_user(protected_user)

	def test_www_redirects_enforce_role_separation(self):
		with self.set_user("Guest"):
			with patch.object(frappe.local, "flags", frappe._dict()):
				with self.assertRaises(frappe.Redirect):
					get_netryx_context(frappe._dict())
				self.assertEqual(frappe.local.flags.redirect_location, "/login?redirect-to=/netryx")

			with patch.object(frappe.local, "flags", frappe._dict()):
				with self.assertRaises(frappe.Redirect):
					get_tenant_context(frappe._dict())
				self.assertEqual(frappe.local.flags.redirect_location, "/login?redirect-to=/tenant")

		# Tenant Admin hitting /netryx is redirected to /tenant
		with self.set_user(self.tenant_admin):
			with patch.object(frappe.local, "flags", frappe._dict()):
				with self.assertRaises(frappe.Redirect):
					get_netryx_context(frappe._dict())
				self.assertEqual(frappe.local.flags.redirect_location, "/tenant")

		# Super Admin hitting /tenant is redirected to /netryx
		with self.set_user(self.super_user):
			with patch.object(frappe.local, "flags", frappe._dict()):
				with self.assertRaises(frappe.Redirect):
					get_tenant_context(frappe._dict())
				self.assertEqual(frappe.local.flags.redirect_location, "/netryx")

	def test_www_tenant_renders_boot_json_for_tenant_admin(self):
		with self.set_user(self.tenant_admin):
			ctx = frappe._dict()
			get_tenant_context(ctx)
			self.assertEqual(ctx.no_cache, 1)
			boot = frappe.parse_json(ctx.netryx_boot_json)
			self.assertEqual(boot["user"], self.tenant_admin)
			self.assertEqual(boot["role_mode"], "admin")
			self.assertFalse(boot["can_switch_role"])
