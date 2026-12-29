"""Site-independent tests for Company and Branch foundation."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe

from netryx.netryx.doctype.netryx_branch.netryx_branch import NetryxBranch
from netryx.netryx.doctype.netryx_company.netryx_company import NetryxCompany
from netryx.tenant_api import organization


def _throw(message, exc_type=frappe.ValidationError, **_kwargs):
	raise exc_type(message)


def _make_company(**overrides):
	doc = object.__new__(NetryxCompany)
	defaults = {
		"name": "COMP-00001",
		"company_code": "acme",
		"company_name": "Acme Pvt Ltd",
		"status": "Active",
		"default_currency": "INR",
		"fiscal_year_start": "2026-04-01",
		"fiscal_year_end": "2027-03-31",
		"country": "India",
		"tax_id": "22AAAAA0000A1Z5",
		"description": "",
		"is_default": 1,
		"_is_new": True,
	}
	defaults.update(overrides)
	for k, v in defaults.items():
		setattr(doc, k, v)
	doc.is_new = lambda: doc._is_new
	doc.get_doc_before_save = lambda: None
	return doc


def _make_branch(**overrides):
	doc = object.__new__(NetryxBranch)
	defaults = {
		"name": "BR-00001",
		"branch_code": "hq",
		"branch_name": "Head Office",
		"company": "COMP-00001",
		"status": "Active",
		"is_default": 1,
		"phone": "",
		"email": "",
		"address": "",
		"_is_new": True,
		"_prev": None,
	}
	defaults.update(overrides)
	for k, v in defaults.items():
		setattr(doc, k, v)
	doc.is_new = lambda: doc._is_new
	doc.get_doc_before_save = lambda: doc._prev
	return doc


class TestOrganizationMasters(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls._patches = [
			patch("frappe.throw", side_effect=_throw),
			patch("netryx.netryx.doctype.netryx_company.netryx_company._", side_effect=lambda m, *a, **k: m),
			patch("netryx.netryx.doctype.netryx_branch.netryx_branch._", side_effect=lambda m, *a, **k: m),
			patch("netryx.tenant_api.organization._", side_effect=lambda m, *a, **k: m),
		]
		for p in cls._patches:
			p.start()
			cls.addClassCleanup(p.stop)

	def test_company_validation_normalizes_and_rejects_bad_dates_or_default_inactive(self):
		doc = _make_company()
		with patch("netryx.netryx.doctype.netryx_company.netryx_company.assert_case_insensitive_unique"):
			doc.validate()
		self.assertEqual(doc.company_code, "ACME")
		self.assertEqual(doc.default_currency, "INR")

		bad_fy = _make_company(fiscal_year_start="2027-04-01", fiscal_year_end="2026-03-31")
		with self.assertRaises(frappe.ValidationError):
			bad_fy.validate()

		bad_default = _make_company(status="Inactive", is_default=1)
		with self.assertRaises(frappe.ValidationError):
			bad_default.validate()

		bad_currency = _make_company(default_currency="NOTACURR")
		with self.assertRaises(frappe.ValidationError):
			bad_currency.validate()

	def test_company_deactivation_blocked_while_active_branches_exist(self):
		doc = _make_company(_is_new=False, status="Inactive", is_default=0)

		def _fake_sql(query, _params=None):
			if "FROM `tabNetryx Company`" in query:
				return [("COMP-00001", "Active")]
			if "FROM `tabNetryx Branch`" in query:
				return [("BR-00001",)]
			return []

		with patch.dict(frappe.__dict__, {"db": SimpleNamespace(sql=_fake_sql, table_exists=lambda _dt: True)}):
			with self.assertRaises(frappe.ValidationError):
				doc.validate()

	def test_branch_rejects_missing_or_inactive_company_and_duplicates(self):
		doc = _make_branch()

		def _inactive_sql(query, _params=None):
			if "FROM `tabNetryx Company`" in query:
				return [("COMP-00001", "Inactive")]
			return []

		with patch.dict(frappe.__dict__, {"db": SimpleNamespace(sql=_inactive_sql)}):
			with self.assertRaises(frappe.ValidationError):
				doc.validate()

		def _dup_sql(query, _params=None):
			if "FROM `tabNetryx Company`" in query:
				return [("COMP-00001", "Active")]
			if "LOWER(TRIM(branch_code))" in query:
				return [("BR-99999",)]
			return []

		with patch.dict(frappe.__dict__, {"db": SimpleNamespace(sql=_dup_sql)}):
			with self.assertRaises(frappe.ValidationError):
				doc.validate()

		def _ok_sql(query, _params=None):
			if "FROM `tabNetryx Company`" in query:
				return [("COMP-00001", "Active")]
			return []

		with patch.dict(frappe.__dict__, {"db": SimpleNamespace(sql=_ok_sql)}):
			doc.validate()
		self.assertEqual(doc.branch_code, "HQ")

	def test_organization_api_auth_validation_and_like_escaping(self):
		with patch.object(organization, "require_tenant_admin", side_effect=frappe.PermissionError("Admin only")):
			with self.assertRaises(frappe.PermissionError):
				organization.save_company({"company_code": "A", "company_name": "A"})
			with self.assertRaises(frappe.PermissionError):
				organization.save_branch({"branch_code": "B", "branch_name": "B", "company": "COMP-00001"})

		with (
			patch.object(organization, "require_tenant_admin", return_value={"user": "a@t.local", "role_mode": "admin"}),
			patch.object(organization, "require_active_entitlement"),
		):
			with self.assertRaises(frappe.ValidationError):
				organization.save_company({"company_code": "A", "tenant_id": "other"})
			with self.assertRaises(frappe.ValidationError):
				organization.save_branch({"branch_code": "B", "tenant_id": "other"})

		captured: dict = {}

		def _fake_get_all(_dt, or_filters=None, fields=None, **_kw):
			if or_filters:
				captured["or_filters"] = or_filters
			if fields == [{"COUNT": "name", "as": "total"}]:
				return [{"total": 0}]
			return []

		with (
			patch.object(organization, "require_tenant_member", return_value={"user": "s@t.local", "role_mode": "staff"}),
			patch.dict(frappe.__dict__, {"db": SimpleNamespace(table_exists=lambda _dt: True)}),
			patch.object(organization.frappe, "get_all", side_effect=_fake_get_all),
		):
			with self.assertRaises(frappe.ValidationError):
				organization.list_companies(limit=True)
			res = organization.list_companies(search="100%_corp")
		self.assertFalse(res["can_edit"])
		self.assertEqual(captured["or_filters"][0][3], "%100\\%\\_corp%")

	def test_save_company_audit_call_matches_record_admin_audit_signature(self):
		fake_doc = MagicMock()
		fake_doc.name = "COMP-00001"
		fake_doc.company_code = "ACME"
		fake_doc.company_name = "Acme Pvt Ltd"
		fake_doc.status = "Active"
		fake_doc.is_default = 1
		fake_doc.default_currency = "INR"
		fake_doc.fiscal_year_start = "2026-04-01"
		fake_doc.fiscal_year_end = "2027-03-31"
		fake_doc.country = "India"
		fake_doc.tax_id = ""
		fake_doc.description = ""
		fake_doc.modified = "2026-12-29 10:00:00"
		with (
			patch.object(organization, "require_tenant_admin", return_value={"user": "a@t.local", "role_mode": "admin"}),
			patch.object(organization, "require_active_entitlement"),
			patch.object(organization.frappe, "new_doc", return_value=fake_doc),
			patch.object(organization, "record_admin_audit") as mock_audit,
		):
			organization.save_company({"company_code": "ACME", "company_name": "Acme Pvt Ltd"})
		mock_audit.assert_called_once()
		self.assertNotIn("status", mock_audit.call_args.kwargs)
		self.assertEqual(mock_audit.call_args.kwargs["reference_doctype"], "Netryx Company")
		self.assertEqual(mock_audit.call_args.kwargs["reference_name"], "COMP-00001")


if __name__ == "__main__":
	unittest.main()
