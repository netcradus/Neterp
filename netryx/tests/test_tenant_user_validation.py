"""Site-independent validation tests for Tenant User Management."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import frappe

from netryx.tenant_api.guards import get_entitlement_snapshot
from netryx.tenant_api.users import _validate_requested_modules


class TestTenantUserValidation(unittest.TestCase):
	def validate_without_site(self, modules, allowed_modules):
		def throw(message, exception_type=frappe.ValidationError):
			raise exception_type(message)

		with (
			patch("netryx.tenant_api.users._", side_effect=lambda message: message),
			patch("netryx.tenant_api.users.frappe.throw", side_effect=throw),
		):
			return _validate_requested_modules(modules, allowed_modules)

	def test_module_names_are_trimmed_and_deduplicated(self):
		self.assertEqual(
			self.validate_without_site([" Dashboard ", "Dashboard"], ["Dashboard", "To Do"]),
			["Dashboard"],
		)

	def test_unentitled_module_is_rejected(self):
		with self.assertRaises(frappe.PermissionError):
			self.validate_without_site(["Chat"], ["Dashboard"])

	def test_invalid_module_payload_is_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self.validate_without_site("Dashboard", ["Dashboard"])

	def test_empty_module_name_is_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self.validate_without_site(["  "], ["Dashboard"])

	def test_missing_entitlement_doctype_fails_closed(self):
		with patch.dict(
			frappe.__dict__,
			{
				"db": SimpleNamespace(exists=lambda *_args, **_kwargs: False),
				"local": SimpleNamespace(site="netryx.local"),
			},
		):
			entitlement = get_entitlement_snapshot()

		self.assertEqual(entitlement["plan"], "Not Configured")
		self.assertEqual(entitlement["status"], "Not Configured")
		self.assertEqual(entitlement["modules"], [])
