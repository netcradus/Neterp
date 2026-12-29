"""Entitlement enforcement matrix tests for all 7 Phase 4B / Organization write endpoints."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx.tenant_api import guards, organization, pricing


def _throw(message, exc_type=frappe.ValidationError, **_kwargs):
	raise exc_type(message)


class TestPhase4BEntitlementMatrix(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls._patches = [
			patch("frappe.throw", side_effect=_throw),
			patch("netryx.tenant_api.guards._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.pricing._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.organization._", side_effect=lambda m, *a, **k: m),
		]
		for p in cls._patches:
			p.start()
			cls.addClassCleanup(p.stop)

	def _endpoints(self):
		return [
			("save_pricing_master", pricing, lambda: pricing.save_pricing_master("uom", {"uom_name": "X", "abbreviation": "X"})),
			("set_pricing_master_status", pricing, lambda: pricing.set_pricing_master_status("uom", "UOM-00001", 0)),
			("delete_pricing_master", pricing, lambda: pricing.delete_pricing_master("uom", "UOM-00001")),
			("save_company", organization, lambda: organization.save_company({"company_code": "X", "company_name": "X"})),
			("set_company_status", organization, lambda: organization.set_company_status("COMP-00001", "Inactive")),
			("save_branch", organization, lambda: organization.save_branch({"branch_code": "B", "branch_name": "B", "company": "COMP-00001"})),
			("set_branch_status", organization, lambda: organization.set_branch_status("BR-00001", "Inactive")),
		]

	def test_blocked_statuses_reject_all_seven_endpoints_without_audit_or_db_mutation(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		for status in ("Suspended", "Expired", "Unknown", "BogusStatus", ""):
			snapshot = {"status": status, "entitlement_mode": "restricted"}
			for label, mod, call in self._endpoints():
				with self.subTest(endpoint=label, status=repr(status)):
					with (
						patch.object(mod, "require_tenant_admin", return_value=admin_ctx),
						patch.object(guards, "get_entitlement_snapshot", return_value=snapshot),
						patch.object(mod, "record_admin_audit") as mock_audit,
						patch.dict(frappe.__dict__, {"db": SimpleNamespace(exists=MagicMock(return_value=True), commit=MagicMock())}),
					):
						with self.assertRaises(frappe.PermissionError):
							call()
						mock_audit.assert_not_called()

	def test_staff_and_guest_rejected_on_all_seven_endpoints(self):
		for label, mod, call in self._endpoints():
			with self.subTest(endpoint=label):
				with (
					patch.object(mod, "require_tenant_admin", side_effect=frappe.PermissionError("Tenant Admin required")),
					patch.object(mod, "record_admin_audit") as mock_audit,
				):
					with self.assertRaises(frappe.PermissionError):
						call()
					mock_audit.assert_not_called()

	def test_active_entitlement_permits_guard_check_and_reaches_validation(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		active_snapshot = {"status": "Active", "entitlement_mode": "explicit"}
		# Invalid payload still rejected AFTER entitlement check without audit
		with (
			patch.object(pricing, "require_tenant_admin", return_value=admin_ctx),
			patch.object(guards, "get_entitlement_snapshot", return_value=active_snapshot),
			patch.object(pricing, "record_admin_audit") as mock_audit,
		):
			with self.assertRaises(frappe.ValidationError):
				pricing.save_pricing_master("uom", "not-a-dict")
			mock_audit.assert_not_called()

		with (
			patch.object(organization, "require_tenant_admin", return_value=admin_ctx),
			patch.object(guards, "get_entitlement_snapshot", return_value=active_snapshot),
			patch.object(organization, "record_admin_audit") as mock_audit,
		):
			with self.assertRaises(frappe.ValidationError):
				organization.save_company({"company_code": "A", "tenant_id": "other"})
			mock_audit.assert_not_called()

	def test_not_configured_remains_allowed_per_canonical_policy(self):
		admin_ctx = {"user": "admin@t.local", "role_mode": "admin"}
		nc_snapshot = {"status": "Not Configured", "entitlement_mode": "default_unconfigured"}
		self.assertEqual(
			guards.require_active_entitlement(admin_ctx, action="save companies", entitlement=nc_snapshot),
			admin_ctx,
		)
		# Empty/unknown status fails closed
		with self.assertRaises(frappe.PermissionError):
			guards.require_active_entitlement(admin_ctx, action="save companies", entitlement={"status": "Unknown", "entitlement_mode": "invalid_status"})


if __name__ == "__main__":
	unittest.main()
