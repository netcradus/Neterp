"""Isolated-site tests for Netryx M2.1 / M2.1.1 Customization DocTypes & Metadata Safety Policy.

SAFETY GUARD: Refuses to run on ``netryx.localhost`` or any non-disposable site.
Creates ONLY customization metadata records (zero dummy Customer/Supplier/Item/
Warehouse/Inventory/Finance business records) inside ``netryx-m2-test.localhost``.
"""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

import frappe

from netryx.customization.metadata_policy import (
	CUSTOM_FIELD_REMOVAL_POLICY,
	PROPERTY_SETTER_FIELD_ALLOWLIST,
	PROPERTY_SETTER_FORBIDDEN,
	PROPERTY_SETTER_FORM_ALLOWLIST,
	assert_allowed_property_setter,
	check_property_setter_conflict,
)

DISPOSABLE_SITE = "netryx-m2-test.localhost"


class TestCustomizationM21MetadataPolicy(unittest.TestCase):
	def test_removal_policy_and_property_setter_allowlists(self):
		self.assertEqual(CUSTOM_FIELD_REMOVAL_POLICY, "hide_and_deactivate")
		self.assertEqual(
			PROPERTY_SETTER_FIELD_ALLOWLIST,
			{"label", "hidden", "reqd", "read_only", "default", "description", "options"},
		)
		self.assertEqual(PROPERTY_SETTER_FORM_ALLOWLIST, {"field_order"})

		# Allowed field-level Property Setters with valid property_type.
		assert_allowed_property_setter("Netryx Customer", "notes", "label", property_type="Data")
		assert_allowed_property_setter("Netryx Customer", "notes", "hidden", property_type="Check")
		assert_allowed_property_setter("Netryx Customer", "notes", "reqd", property_type="Check")
		assert_allowed_property_setter("Netryx Customer", "notes", "read_only", property_type="Check")
		assert_allowed_property_setter("Netryx Customer", "notes", "default", property_type="Small Text")
		assert_allowed_property_setter("Netryx Customer", "notes", "description", property_type="Text")
		assert_allowed_property_setter("Netryx Stock Adjustment", "adjustment_type", "options", property_type="Text")

		# options disallowed on non-extensible or locked fields.
		with self.assertRaises(frappe.PermissionError):
			assert_allowed_property_setter("Netryx Customer", "notes", "options")
		with self.assertRaises(frappe.PermissionError):
			assert_allowed_property_setter("Netryx Customer", "status", "options")

		# Form-level field_order allowed only when for_doctype=True and fieldname is empty/None.
		assert_allowed_property_setter("Netryx Customer", None, "field_order", for_doctype=True, property_type="Data")
		with self.assertRaises(frappe.PermissionError):
			assert_allowed_property_setter("Netryx Customer", "notes", "field_order", for_doctype=False)
		with self.assertRaises(frappe.ValidationError):
			assert_allowed_property_setter("Netryx Customer", "customer_code", "field_order", for_doctype=True)
		with self.assertRaises(frappe.PermissionError):
			assert_allowed_property_setter("Netryx Customer", None, "permissions", for_doctype=True)

		# Invalid for_doctype type, row_name, and mismatched property_type rejected.
		with self.assertRaises(frappe.ValidationError):
			assert_allowed_property_setter("Netryx Customer", "notes", "label", for_doctype=1)  # type: ignore[arg-type]
		with self.assertRaises(frappe.PermissionError):
			assert_allowed_property_setter("Netryx Customer", "notes", "label", row_name="row-1")
		with self.assertRaises(frappe.ValidationError):
			assert_allowed_property_setter("Netryx Customer", "notes", "hidden", property_type="Data")
		with self.assertRaises(frappe.ValidationError):
			assert_allowed_property_setter("Netryx Customer", "notes", "label", property_type="Code")

		# Forbidden properties & locked/excluded targets rejected.
		for bad_prop in PROPERTY_SETTER_FORBIDDEN:
			with self.assertRaises(frappe.PermissionError, msg=f"{bad_prop} must be forbidden"):
				assert_allowed_property_setter("Netryx Customer", "notes", bad_prop)
		with self.assertRaises(frappe.PermissionError):
			assert_allowed_property_setter("Netryx Customer", "customer_code", "label")
		with self.assertRaises(frappe.PermissionError):
			assert_allowed_property_setter("Netryx Stock Ledger Entry", "qty_delta", "label")

	def test_property_setter_conflict_detection_read_only(self):
		# Mocked existing platform/system setter -> blocked without any DB write.
		fake_system_setter = [
			frappe._dict(
				name="Netryx Customer-notes-label",
				doc_type="Netryx Customer",
				doctype_or_field="DocField",
				field_name="notes",
				row_name=None,
				property="label",
				property_type="Data",
				value="Platform Label",
				owner="Administrator",
				is_system_generated=1,
				modified="2026-12-21 10:00:00",
			)
		]
		with patch("netryx.customization.metadata_policy.frappe.get_all", return_value=fake_system_setter):
			with self.assertRaises(frappe.PermissionError):
				check_property_setter_conflict("Netryx Customer", "notes", "label", property_type="Data")

		# Existing non-system setter not in managed_setter_names -> blocked.
		fake_other_setter = [
			frappe._dict(
				**{**fake_system_setter[0], "is_system_generated": 0}
			)
		]
		with patch("netryx.customization.metadata_policy.frappe.get_all", return_value=fake_other_setter):
			with self.assertRaises(frappe.PermissionError):
				check_property_setter_conflict(
					"Netryx Customer", "notes", "label", property_type="Data", managed_setter_names=frozenset()
				)
			# Explicitly managed setter returns snapshot safely.
			snap = check_property_setter_conflict(
				"Netryx Customer",
				"notes",
				"label",
				property_type="Data",
				managed_setter_names=frozenset({"Netryx Customer-notes-label"}),
			)
			self.assertEqual(snap["value"], "Platform Label")


class TestCustomizationM21DocTypesIsolated(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if not getattr(frappe, "local", None) or frappe.local.site != DISPOSABLE_SITE:
			raise RuntimeError(
				f"SAFETY ABORT: M2.1 persistence tests run ONLY on '{DISPOSABLE_SITE}', "
				f"got '{getattr(getattr(frappe, 'local', None), 'site', None)}'."
			)
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.db.rollback()
		super().tearDown()

	def _insert_customer_config(self, extra_rows=None, layout=None):
		rows = [
			{
				"fieldname": "notes",
				"is_custom_field": 0,
				"custom_label": "Account Notes",
				"mandatory": 1,
				"display_order": 10,
				"insert_after": "shipping_address",
				"section_key": "sec_extra",
				"tab_key": "tab_main",
				"is_active": 1,
			},
			{
				"fieldname": "cf_segment",
				"is_custom_field": 1,
				"custom_fieldtype": "Select",
				"custom_label": "Customer Segment",
				"select_options": "Retail\nWholesale\nEnterprise",
				"default_value": "Wholesale",
				"display_order": 20,
				"insert_after": "notes",
				"section_key": "sec_extra",
				"tab_key": "tab_main",
				"is_active": 1,
			},
		]
		if extra_rows:
			rows.extend(extra_rows)
		return frappe.get_doc(
			{
				"doctype": "Netryx Form Customization",
				"reference_doctype": "Netryx Customer",
				"version": 1,
				"configuration_status": "Active",
				"tabs_json": json.dumps([{"key": "tab_main", "label": "Main", "sort_order": 0}]),
				"sections_json": json.dumps(
					[{"key": "sec_extra", "label": "Extra Info", "sort_order": 1, "tab_key": "tab_main", "collapsible": True}]
				),
				"layout_json": json.dumps(
					layout
					if layout is not None
					else {
						"columns": 2,
						"field_placements": {
							"notes": {"column": 1, "section_key": "sec_extra", "tab_key": "tab_main", "sort_order": 10},
							"cf_segment": {"column": 2, "section_key": "sec_extra", "tab_key": "tab_main", "sort_order": 20},
						},
					}
				),
				"field_customizations": rows,
			}
		).insert(ignore_permissions=True)

	def test_standard_audit_fields_not_duplicated(self):
		fc_meta = frappe.get_meta("Netryx Form Customization")
		fieldnames = {f.fieldname for f in fc_meta.fields}
		for reserved in ("owner", "creation", "modified", "modified_by"):
			self.assertNotIn(reserved, fieldnames, f"Reserved field '{reserved}' duplicated in JSON")

	def test_rename_base_required_field_preserves_mandatory(self):
		doc = frappe.get_doc(
			{
				"doctype": "Netryx Form Customization",
				"reference_doctype": "Netryx Customer",
				"version": 1,
				"configuration_status": "Active",
				"field_customizations": [
					{
						"fieldname": "customer_name",
						"is_custom_field": 0,
						"custom_label": "Client Legal Name",
						"mandatory": 0,  # User only changed label; must remain mandatory!
						"is_active": 1,
					}
				],
			}
		).insert(ignore_permissions=True)
		self.assertEqual(doc.field_customizations[0].mandatory, 1)
		self.assertEqual(doc.field_customizations[0].custom_label, "Client Legal Name")

		# Hiding a base-required field is still rejected.
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc(
				{
					"doctype": "Netryx Form Customization",
					"reference_doctype": "Netryx Supplier",
					"version": 1,
					"configuration_status": "Active",
					"field_customizations": [
						{"fieldname": "supplier_name", "is_custom_field": 0, "hidden": 1, "is_active": 1}
					],
				}
			).insert(ignore_permissions=True)

	def test_int_and_float_base_field_default_coercion(self):
		sup = frappe.get_doc(
			{
				"doctype": "Netryx Form Customization",
				"reference_doctype": "Netryx Supplier",
				"version": 1,
				"configuration_status": "Active",
				"field_customizations": [
					{"fieldname": "lead_time_days", "is_custom_field": 0, "default_value": "7", "is_active": 1}
				],
			}
		).insert(ignore_permissions=True)
		self.assertEqual(sup.field_customizations[0].default_value, "7")

		item = frappe.get_doc(
			{
				"doctype": "Netryx Form Customization",
				"reference_doctype": "Netryx Item",
				"version": 1,
				"configuration_status": "Active",
				"field_customizations": [
					{"fieldname": "reorder_level", "is_custom_field": 0, "default_value": "12.5", "is_active": 1}
				],
			}
		).insert(ignore_permissions=True)
		self.assertEqual(item.field_customizations[0].default_value, "12.5")

		# Invalid non-integer default for Int base field rejected.
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "Netryx Form Customization",
					"reference_doctype": "Netryx Warehouse",
					"version": 1,
					"configuration_status": "Active",
					"field_customizations": [
						{"fieldname": "notes", "is_custom_field": 0, "default_value": "=SUM(A1:A2)", "is_active": 1}
					],
				}
			).insert(ignore_permissions=True)

	def test_inactive_rows_and_layout_placements_validated(self):
		# Inactive row targeting a locked field is rejected.
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc(
				{
					"doctype": "Netryx Form Customization",
					"reference_doctype": "Netryx Supplier",
					"version": 1,
					"configuration_status": "Active",
					"field_customizations": [
						{"fieldname": "supplier_code", "is_custom_field": 0, "is_active": 0}
					],
				}
			).insert(ignore_permissions=True)

		# Inactive row with malformed custom field key is rejected.
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "Netryx Form Customization",
					"reference_doctype": "Netryx Supplier",
					"version": 1,
					"configuration_status": "Active",
					"field_customizations": [
						{"fieldname": "bad_key", "is_custom_field": 1, "is_active": 0}
					],
				}
			).insert(ignore_permissions=True)

		# Unknown field in layout_json.field_placements rejected.
		with self.assertRaises(frappe.ValidationError):
			self._insert_customer_config(
				layout={"columns": 2, "field_placements": {"nonexistent_field": {"column": 1}}}
			)

		# Locked field in layout_json.field_placements rejected.
		with self.assertRaises(frappe.PermissionError):
			self._insert_customer_config(
				layout={"columns": 2, "field_placements": {"customer_code": {"column": 1}}}
			)

	def test_form_customization_crud_uniqueness_and_validation(self):
		doc = self._insert_customer_config()
		reloaded = frappe.get_doc("Netryx Form Customization", doc.name)
		self.assertEqual(reloaded.reference_doctype, "Netryx Customer")
		self.assertEqual(len(reloaded.field_customizations), 2)
		self.assertEqual(reloaded.enabled, 1)
		self.assertTrue(bool(reloaded.owner and reloaded.modified_by and reloaded.creation))

		with self.assertRaises(frappe.DuplicateEntryError):
			frappe.get_doc(
				{
					"doctype": "Netryx Form Customization",
					"reference_doctype": "Netryx Customer",
					"version": 1,
					"configuration_status": "Active",
				}
			).insert(ignore_permissions=True)

		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc(
				{
					"doctype": "Netryx Form Customization",
					"reference_doctype": "Netryx Stock Ledger Entry",
					"version": 1,
					"configuration_status": "Active",
				}
			).insert(ignore_permissions=True)

	def test_version_pending_monotonic_single_active_db_unique_and_server_audit(self):
		cfg = self._insert_customer_config()

		# Must begin as Pending (Active on insert rejected).
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "Netryx Customization Version",
					"reference_doctype": "Netryx Customer",
					"form_customization": cfg.name,
					"version_number": 1,
					"status": "Active",
					"new_snapshot": json.dumps({"version": 1}),
					"change_summary": "Should fail as Active",
				}
			).insert(ignore_permissions=True)

		# Out-of-order monotonic start (version 2 before 1) rejected.
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "Netryx Customization Version",
					"reference_doctype": "Netryx Customer",
					"form_customization": cfg.name,
					"version_number": 2,
					"status": "Pending",
					"new_snapshot": json.dumps({"version": 2}),
					"change_summary": "Skipped version 1",
				}
			).insert(ignore_permissions=True)

		# Mismatched form_customization reference rejected.
		wh_cfg = frappe.get_doc(
			{
				"doctype": "Netryx Form Customization",
				"reference_doctype": "Netryx Warehouse",
				"version": 1,
				"configuration_status": "Active",
			}
		).insert(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "Netryx Customization Version",
					"reference_doctype": "Netryx Customer",
					"form_customization": wh_cfg.name,
					"version_number": 1,
					"status": "Pending",
					"new_snapshot": json.dumps({"version": 1}),
					"change_summary": "Wrong parent ref",
				}
			).insert(ignore_permissions=True)

		# Insert v1 as Pending with spoofed changed_by -> overwritten server-side.
		v1 = frappe.get_doc(
			{
				"doctype": "Netryx Customization Version",
				"reference_doctype": "Netryx Customer",
				"form_customization": cfg.name,
				"version_number": 1,
				"status": "Pending",
				"changed_by": "spoofed@example.com",
				"previous_snapshot": json.dumps({}),
				"new_snapshot": json.dumps({"version": 1}),
				"change_summary": "Initial pending version",
			}
		).insert(ignore_permissions=True)
		self.assertEqual(v1.changed_by, "Administrator")
		self.assertEqual(v1.status, "Pending")

		# Duplicate (reference_doctype, version_number) rejected by controller.
		with self.assertRaises(frappe.DuplicateEntryError):
			frappe.get_doc(
				{
					"doctype": "Netryx Customization Version",
					"reference_doctype": "Netryx Customer",
					"form_customization": cfg.name,
					"version_number": 1,
					"status": "Pending",
					"new_snapshot": json.dumps({"version": 1}),
					"change_summary": "Duplicate v1",
				}
			).insert(ignore_permissions=True)

		# Verify composite DB unique index exists and rejects raw duplicate INSERT.
		idx_rows = frappe.db.sql(
			"SHOW INDEX FROM `tabNetryx Customization Version` WHERE Key_name=%s",
			("uniq_ncv_ref_version",),
		)
		self.assertEqual(len(idx_rows), 2)
		with self.assertRaises(Exception):
			frappe.db.sql(
				"""
				INSERT INTO `tabNetryx Customization Version`
				(name, reference_doctype, form_customization, version_number, status, changed_by, changed_on, change_summary, new_snapshot)
				VALUES (%s, %s, %s, %s, 'Pending', 'Administrator', NOW(), 'raw dup', '{}')
				""",
				("FCV-RAW-DUP-1", "Netryx Customer", cfg.name, 1),
			)

		# Transition v1 Pending -> Active.
		v1.status = "Active"
		v1.save(ignore_permissions=True)

		# Insert v2 Pending; attempting to make v2 Active while v1 is Active fails.
		v2 = frappe.get_doc(
			{
				"doctype": "Netryx Customization Version",
				"reference_doctype": "Netryx Customer",
				"form_customization": cfg.name,
				"version_number": 2,
				"status": "Pending",
				"previous_snapshot": json.dumps({"version": 1}),
				"new_snapshot": json.dumps({"version": 2}),
				"change_summary": "Second version",
			}
		).insert(ignore_permissions=True)
		v2.status = "Active"
		with self.assertRaises(frappe.ValidationError):
			v2.save(ignore_permissions=True)

		# Supersede v1, then activate v2 cleanly.
		v1.status = "Superseded"
		v1.save(ignore_permissions=True)
		v2.reload()
		v2.status = "Active"
		v2.save(ignore_permissions=True)

		# Snapshot tampering & deletion remain blocked.
		v1.new_snapshot = json.dumps({"tampered": True})
		with self.assertRaises(frappe.PermissionError):
			v1.save(ignore_permissions=True)
		v1.reload()
		with self.assertRaises(frappe.PermissionError):
			v1.delete(ignore_permissions=True)
		# Invalid backward transition Superseded -> Active blocked.
		v1.status = "Active"
		with self.assertRaises(frappe.ValidationError):
			v1.save(ignore_permissions=True)
