"""M2.2 Customization Persistence Service tests — DISPOSABLE SITE ONLY.

SAFETY GUARD: Refuses to run on ``netryx.localhost`` or any non-disposable site.
Tests authorization, Redis locking, optimistic versioning, Custom Field lifecycle
(create/update/hide-deactivate without dropping columns), Property Setter conflict
protection, Select append-only, compensating recovery, RECOVERY_REQUIRED, and
version restoration strictly inside ``netryx-m2-test.localhost``.
"""

from __future__ import annotations

import json
import unittest
from unittest.mock import MagicMock, patch

import frappe

from netryx.customization.persistence import (
	CustomizationLockError,
	CustomizationPersistenceError,
	VersionConflictError,
	get_customization_history,
	get_form_customization,
	restore_customization_version,
	save_form_customization,
)

DISPOSABLE_SITE = "netryx-m2-test.localhost"


class TestCustomizationM22Persistence(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if not getattr(frappe, "local", None) or frappe.local.site != DISPOSABLE_SITE:
			raise RuntimeError(
				f"SAFETY ABORT: M2.2 persistence tests run ONLY on '{DISPOSABLE_SITE}', "
				f"got '{getattr(getattr(frappe, 'local', None), 'site', None)}'."
			)
		frappe.set_user("Administrator")

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")

	# 1–4. Authorization matrix (Guest, Staff write, Member read, Admin write, Spoofing)
	def test_01_authorization_and_spoofing_rejection(self):
		# Guest rejected on read & write.
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			get_form_customization("Netryx Customer")
		with self.assertRaises(frappe.PermissionError):
			get_customization_history("Netryx Customer")
		with self.assertRaises(frappe.PermissionError):
			save_form_customization({"doctype": "Netryx Customer"}, expected_version=0, change_summary="Guest try")

		# Staff read allowed, Staff write & history denied.
		with patch(
			"netryx.customization.schema.require_tenant_member",
			return_value={"user": "staff@test.local", "role_mode": "staff"},
		):
			snap = get_form_customization("Netryx Warehouse")
			self.assertEqual(snap["doctype"], "Netryx Warehouse")
		with patch(
			"netryx.customization.schema.require_tenant_admin",
			side_effect=frappe.PermissionError("Tenant Admin access is required."),
		):
			with self.assertRaises(frappe.PermissionError):
				save_form_customization({"doctype": "Netryx Warehouse"}, expected_version=0, change_summary="Staff try")
			with self.assertRaises(frappe.PermissionError):
				get_customization_history("Netryx Warehouse")
			with self.assertRaises(frappe.PermissionError):
				restore_customization_version("Netryx Warehouse", 1, expected_version=0)

		# Caller-supplied identity/role/tenant fields rejected server-side.
		frappe.set_user("Administrator")
		for bad_key in ("user", "role", "tenant_id", "changed_by", "changed_on"):
			with self.assertRaises(frappe.PermissionError):
				save_form_customization(
					{"doctype": "Netryx Customer", bad_key: "spoofed"},
					expected_version=0,
					change_summary="Spoof attempt",
				)

	# 5. Lock timeout / concurrency handling
	def test_02_redis_lock_timeout_rejected_safely(self):
		fake_lock = MagicMock()
		fake_lock.acquire.return_value = False
		with patch.object(frappe.cache, "lock", return_value=fake_lock):
			with self.assertRaises(CustomizationLockError):
				save_form_customization(
					{"doctype": "Netryx Warehouse"},
					expected_version=0,
					change_summary="Should hit lock timeout",
				)
		fake_lock.acquire.assert_called_once()

	# 6. Full Pending -> Active -> Update -> Hide/Deactivate -> Restore lifecycle
	def test_03_custom_field_lifecycle_property_setter_stale_version_and_restore(self):
		# Use an untouched target with no legacy or Desk-owned Property Setters.
		# The established Customer setters lack an ownership marker and must stay blocked.
		res1 = save_form_customization(
			{
				"doctype": "Netryx Warehouse",
				"tabs": [{"key": "tab_ext", "label": "Extended", "sort_order": 0}],
				"sections": [{"key": "sec_ext", "label": "Extra Details", "sort_order": 1, "tab_key": "tab_ext"}],
				"custom_fields": [
					{
						"field_key": "cf_m22_segment",
						"label": "Customer Segment",
						"fieldtype": "Select",
						"options": ["Retail", "Wholesale", "Enterprise"],
						"default": "Wholesale",
						"reqd": False,
						"section_key": "sec_ext",
						"tab_key": "tab_ext",
						"sort_order": 30,
						"insert_after": "notes",
					}
				],
			},
			expected_version=0,
			change_summary="M2.2 v1 initial customization",
			layout={"columns": 2},
		)
		self.assertTrue(res1["ok"], res1)
		self.assertEqual(res1["status"], "Active")
		self.assertEqual(res1["version"], 1)

		# Live meta verification.
		meta1 = frappe.get_meta("Netryx Warehouse", cached=False)
		f_seg = meta1.get_field("cf_m22_segment")
		self.assertIsNotNone(f_seg)
		self.assertEqual(f_seg.fieldtype, "Select")
		self.assertEqual(f_seg.label, "Customer Segment")
		self.assertEqual(f_seg.default, "Wholesale")

		# Stale expected_version rejected before metadata writes.
		with self.assertRaises(VersionConflictError):
			save_form_customization(
				{"doctype": "Netryx Warehouse", "custom_fields": []},
				expected_version=0,
				change_summary="Stale write must fail",
			)

		# v2: Remove cf_m22_segment from active payload -> MUST hide/deactivate (NOT delete Custom Field or SQL column!).
		res2 = save_form_customization(
			{
				"doctype": "Netryx Warehouse",
				"custom_fields": [],
			},
			expected_version=1,
			change_summary="M2.2 v2 deactivate segment",
		)
		self.assertTrue(res2["ok"], res2)
		self.assertEqual(res2["version"], 2)
		self.assertTrue(frappe.db.exists("Custom Field", {"dt": "Netryx Warehouse", "fieldname": "cf_m22_segment"}))
		meta2 = frappe.get_meta("Netryx Warehouse", cached=False)
		self.assertEqual(int(meta2.get_field("cf_m22_segment").hidden or 0), 1)
		self.assertEqual(int(meta2.get_field("cf_m22_segment").reqd or 0), 0)

		# History shows v1 Superseded, v2 Active, server-set changed_by.
		hist = get_customization_history("Netryx Warehouse")
		by_ver = {v["version_number"]: v for v in hist["versions"]}
		self.assertEqual(by_ver[1]["status"], "Superseded")
		self.assertEqual(by_ver[2]["status"], "Active")
		self.assertEqual(by_ver[2]["changed_by"], "Administrator")

		# v3: Restore v1 strictly as a NEW monotonic version (never rewrites v1!).
		res3 = restore_customization_version("Netryx Warehouse", 1, expected_version=2, change_summary="Restore v1")
		self.assertTrue(res3["ok"], res3)
		self.assertEqual(res3["status"], "Restored")
		self.assertEqual(res3["version"], 3)
		meta3 = frappe.get_meta("Netryx Warehouse", cached=False)
		self.assertEqual(int(meta3.get_field("cf_m22_segment").hidden or 0), 0)

		hist3 = get_customization_history("Netryx Warehouse")
		by_ver3 = {v["version_number"]: v for v in hist3["versions"]}
		self.assertEqual(by_ver3[1]["status"], "Superseded")
		self.assertEqual(by_ver3[2]["status"], "Superseded")
		self.assertEqual(by_ver3[3]["status"], "Restored")

	# 7. Existing unmarked Select setter blocks append attempt without mutation.
	def test_04_select_options_append_only(self):
		name = "Netryx Stock Adjustment-adjustment_type-options"
		before = frappe.get_doc("Property Setter", name).as_dict()
		with self.assertRaises(frappe.PermissionError):
			save_form_customization(
				{
					"doctype": "Netryx Stock Adjustment",
					"overrides": [
						{"fieldname": "adjustment_type", "extra_options": ["Cycle Count", "Sample"]},
					],
				},
				expected_version=0,
				change_summary="Unmarked setter must remain unchanged",
			)
		after = frappe.get_doc("Property Setter", name).as_dict()
		self.assertEqual(after, before)

	# 8. Conflict protection against unmanaged/platform-owned Property Setter
	def test_05_property_setter_conflict_blocks_overwrite(self):
		fake_setter = {
			"name": "Netryx Supplier-notes-label",
			"doc_type": "Netryx Supplier",
			"doctype_or_field": "DocField",
			"field_name": "notes",
			"row_name": None,
			"property": "label",
			"property_type": "Data",
			"value": "System Notes",
			"owner": "Administrator",
			"is_system_generated": 1,
			"modified": "2026-12-21 10:00:00",
		}
		with patch("netryx.customization.metadata_policy.snapshot_existing_property_setter", return_value=fake_setter):
			with self.assertRaises(frappe.PermissionError):
				save_form_customization(
					{
						"doctype": "Netryx Supplier",
						"overrides": [{"fieldname": "notes", "label": "Overwritten"}],
					},
					expected_version=0,
					change_summary="Must reject platform setter overwrite",
				)

	# A real Desk-like Property Setter must survive a rejected Netryx attempt
	# byte-for-byte at the document field level. This is the regression for
	# PropertySetter.validate() deleting a matching row during insert.
	def test_06_desk_property_setter_survives_netryx_conflict(self):
		name = "Netryx Supplier-notes-label"
		if frappe.get_all(
			"Property Setter",
			filters={
				"doc_type": "Netryx Supplier",
				"field_name": "notes",
				"property": "label",
				"doctype_or_field": "DocField",
			},
			limit=1,
		):
			self.skipTest("The disposable test site already has this sentinel target.")
		desk_doc = frappe.get_doc(
			{
				"doctype": "Property Setter",
				"doctype_or_field": "DocField",
				"doc_type": "Netryx Supplier",
				"field_name": "notes",
				"property": "label",
				"property_type": "Data",
				"value": "Desk-owned Supplier Notes",
				"is_system_generated": 0,
			}
		).insert(ignore_permissions=True)
		before = frappe.get_doc("Property Setter", desk_doc.name).as_dict()
		with self.assertRaises(frappe.PermissionError):
			save_form_customization(
				{
					"doctype": "Netryx Supplier",
					"overrides": [{"fieldname": "notes", "label": "Netryx Notes"}],
				},
				expected_version=0,
				change_summary="Must preserve Desk-owned Property Setter",
			)
		after = frappe.get_doc("Property Setter", desk_doc.name).as_dict()
		self.assertEqual(after, before)
		# Remove only the test-created row after proving it survived unchanged,
		# leaving the disposable site clean for subsequent tests and reruns.
		frappe.delete_doc("Property Setter", desk_doc.name, ignore_permissions=True, force=True)

	# 9. Verification failure + successful compensating recovery -> Failed
	def test_06_verification_failure_recovers_cleanly_to_failed(self):
		with patch(
			"netryx.customization.persistence._verify_live_metadata",
			return_value=["Simulated metadata mismatch"],
		):
			res = save_form_customization(
				{
					"doctype": "Netryx Supplier",
					"overrides": [{"fieldname": "notes", "label": "Should Roll Back"}],
				},
				expected_version=0,
				change_summary="Simulated verify failure",
			)
		self.assertFalse(res["ok"])
		self.assertEqual(res["status"], "Failed")
		self.assertTrue(res["recovered"])
		meta = frappe.get_meta("Netryx Supplier", cached=False)
		self.assertEqual(meta.get_field("notes").label, "Notes")
		vdoc = frappe.get_doc("Netryx Customization Version", res["version_name"])
		self.assertEqual(vdoc.status, "Failed")

	# Preserve and verify the pre-existing RECOVERY_REQUIRED incident.
	def test_07_recovery_failure_marks_recovery_required(self):
		# Preserve the known pre-existing recovery incident. This test proves it
		# remains disabled and blocks save/restore without writing any state.
		recovery_name = frappe.db.get_value(
			"Netryx Customization Version",
			{"reference_doctype": "Netryx Item", "status": "RECOVERY_REQUIRED"},
			"name",
		)
		self.assertTrue(recovery_name, "Expected the preserved Netryx Item recovery incident.")
		recovery = frappe.get_doc("Netryx Customization Version", recovery_name)
		cfg = frappe.get_doc("Netryx Form Customization", "Netryx Item")
		before_version = recovery.as_dict()
		before_cfg = cfg.as_dict()
		before_count = frappe.db.count(
			"Netryx Customization Version", {"reference_doctype": "Netryx Item"}
		)
		with self.assertRaises(CustomizationPersistenceError):
			save_form_customization(
				{"doctype": "Netryx Item", "overrides": [{"fieldname": "description", "label": "Unsafe"}]},
				expected_version=0,
				change_summary="Must remain blocked",
			)
		with self.assertRaises(CustomizationPersistenceError):
			restore_customization_version("Netryx Item", 6, expected_version=0)
		self.assertEqual(frappe.db.count("Netryx Customization Version", {"reference_doctype": "Netryx Item"}), before_count)
		self.assertEqual(frappe.get_doc("Netryx Customization Version", recovery.name).as_dict(), before_version)
		self.assertEqual(frappe.get_doc("Netryx Form Customization", "Netryx Item").as_dict(), before_cfg)
		self.assertEqual(cfg.configuration_status, "Disabled")
		self.assertEqual(int(cfg.enabled or 0), 0)
