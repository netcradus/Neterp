"""Site-independent tests for Tenant Admin activity actor scoping."""

import unittest

from netryx.tenant_api.activity_policy import tenant_visible_actor


class TestTenantVisibleActor(unittest.TestCase):
	def setUp(self):
		self.tenant_users = {"admin@tenant.test", "staff@tenant.test"}

	def test_returns_actor_in_tenant_directory(self):
		self.assertEqual(
			tenant_visible_actor("admin@tenant.test", self.tenant_users),
			"admin@tenant.test",
		)

	def test_hides_actor_outside_tenant_directory(self):
		self.assertIsNone(tenant_visible_actor("platform-admin@example.test", self.tenant_users))

	def test_missing_actor_uses_safe_fallback(self):
		self.assertEqual(
			tenant_visible_actor("  ", self.tenant_users, fallback="Workflow Engine"),
			"Workflow Engine",
		)

	def test_non_string_actor_is_not_exposed(self):
		self.assertIsNone(tenant_visible_actor(object(), self.tenant_users))


if __name__ == "__main__":
	unittest.main()
