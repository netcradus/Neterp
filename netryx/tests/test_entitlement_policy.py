"""Site-independent tests for tenant entitlement fail-closed behavior."""

import unittest

from netryx.tenant_api.entitlement_policy import resolve_entitled_modules


class TestEntitlementPolicy(unittest.TestCase):
	def setUp(self):
		self.all_modules = ["Dashboard", "Chat", "Reports"]
		self.unconfigured_modules = ["Dashboard", "Reports"]

	def resolve(self, status, explicit=()):
		return resolve_entitled_modules(
			status,
			explicit,
			self.all_modules,
			self.unconfigured_modules,
		)

	def test_unknown_status_fails_closed_even_with_explicit_modules(self):
		self.assertEqual(self.resolve("Pending", ["Dashboard"]), ([], "invalid_status"))

	def test_missing_or_non_text_status_fails_closed(self):
		self.assertEqual(self.resolve(None, ["Dashboard"]), ([], "invalid_status"))
		self.assertEqual(self.resolve("", ["Dashboard"]), ([], "invalid_status"))

	def test_suspended_and_expired_statuses_fail_closed(self):
		for status in ("Suspended", "Expired"):
			with self.subTest(status=status):
				self.assertEqual(self.resolve(status, ["Dashboard"]), ([], "restricted"))

	def test_active_status_uses_explicit_modules_when_present(self):
		self.assertEqual(self.resolve("Active", ["Reports"]), (["Reports"], "explicit"))

	def test_active_empty_status_uses_catalog_modules(self):
		self.assertEqual(self.resolve("Active"), (self.all_modules, "all_included"))

	def test_unconfigured_status_uses_explicit_modules_when_present(self):
		self.assertEqual(self.resolve("Not Configured", ["Reports"]), (["Reports"], "explicit"))

	def test_unconfigured_empty_status_uses_baseline_modules(self):
		self.assertEqual(
			self.resolve("Not Configured"),
			(self.unconfigured_modules, "default_unconfigured"),
		)


if __name__ == "__main__":
	unittest.main()
