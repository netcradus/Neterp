"""Site-independent tests for the whitelisted customization API boundary."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import frappe

from netryx.customization import api
from netryx.customization import persistence


class TestCustomizationAPI(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if getattr(frappe, "cache", None) is None:
			def throw(message, exception=frappe.ValidationError, **_kwargs):
				raise exception(message)

			cls.translation_patch = patch("netryx.customization.api._", side_effect=lambda message, *a, **k: message)
			cls.persistence_translation_patch = patch(
				"netryx.customization.persistence._", side_effect=lambda message, *a, **k: message
			)
			cls.throw_patch = patch("frappe.throw", side_effect=throw)
			cls.translation_patch.start()
			cls.persistence_translation_patch.start()
			cls.throw_patch.start()
			cls.addClassCleanup(cls.translation_patch.stop)
			cls.addClassCleanup(cls.persistence_translation_patch.stop)
			cls.addClassCleanup(cls.throw_patch.stop)

	def test_edit_payload_is_returned_only_to_customization_admins(self):
		entry = SimpleNamespace(doctype="Netryx Warehouse")
		staff_db = SimpleNamespace(table_exists=lambda _doctype: True, exists=lambda *_args: False)
		with (
			patch.object(persistence, "require_customization_reader", return_value={"role_mode": "staff"}),
			patch.object(persistence, "get_form_entry", return_value=entry),
			patch.object(persistence, "get_base_field_metadata", return_value=[]),
			patch.object(persistence.frappe, "db", staff_db),
		):
			staff_result = persistence.get_form_customization("Netryx Warehouse")
		self.assertIsNone(staff_result["edit_payload"])

		admin_db = SimpleNamespace(table_exists=lambda _doctype: True, exists=lambda *_args: False)
		with (
			patch.object(persistence, "require_customization_reader", return_value={"role_mode": "admin"}),
			patch.object(persistence, "get_form_entry", return_value=entry),
			patch.object(persistence, "get_base_field_metadata", return_value=[]),
			patch.object(persistence.frappe, "db", admin_db),
		):
			admin_result = persistence.get_form_customization("Netryx Warehouse")
		self.assertEqual(admin_result["edit_payload"]["doctype"], "Netryx Warehouse")

	def test_tenant_staff_can_read_but_cannot_access_history_save_or_restore(self):
		entry = SimpleNamespace(doctype="Netryx Warehouse")
		db = SimpleNamespace(table_exists=lambda _doctype: True, exists=lambda *_args: False)
		with (
			patch.object(persistence, "require_customization_reader", return_value={"role_mode": "staff"}),
			patch.object(persistence, "get_form_entry", return_value=entry),
			patch.object(persistence, "get_base_field_metadata", return_value=[]),
			patch.object(persistence.frappe, "db", db),
		):
			read_result = persistence.get_form_customization("Netryx Warehouse")
		self.assertIsNone(read_result["edit_payload"])

		for operation in (
			lambda: persistence.get_customization_history("Netryx Warehouse"),
			lambda: persistence.save_form_customization(
				{"doctype": "Netryx Warehouse"}, expected_version=0, change_summary="Staff attempt"
			),
			lambda: persistence.restore_customization_version("Netryx Warehouse", 1, expected_version=0),
		):
			with (
				patch.object(
					persistence,
					"require_customization_admin",
					side_effect=frappe.PermissionError("Tenant Admin access is required."),
				),
			self.assertRaises(frappe.PermissionError),
			):
				operation()

	def test_history_uses_admin_scoped_sql_without_doctype_permission_query(self):
		entry = SimpleNamespace(doctype="Netryx Warehouse")
		row = {
			"name": "NCV-0001",
			"reference_doctype": "Netryx Warehouse",
			"form_customization": "Netryx Warehouse",
			"version_number": 1,
			"status": "Active",
			"changed_by": "admin@example.test",
			"changed_on": None,
			"change_summary": "Initial setup",
		}
		db = SimpleNamespace(
			table_exists=lambda _doctype: True,
			sql=Mock(return_value=[row]),
		)
		with (
			patch.object(persistence, "require_customization_admin") as require_admin,
			patch.object(persistence, "get_form_entry", return_value=entry),
			patch.object(persistence.frappe, "db", db),
		):
			result = persistence.get_customization_history("Netryx Warehouse", limit=25)

		require_admin.assert_called_once_with()
		query, params = db.sql.call_args.args[:2]
		self.assertIn("FROM `tabNetryx Customization Version`", query)
		self.assertIn("WHERE `reference_doctype` = %s", query)
		self.assertIn("AND `form_customization` = %s", query)
		self.assertEqual(params, ("Netryx Warehouse", "Netryx Warehouse", 25))
		self.assertEqual(result["versions"][0]["name"], "NCV-0001")
		self.assertTrue(result["available"])

	def test_history_reports_unavailable_when_version_storage_is_not_installed(self):
		entry = SimpleNamespace(doctype="Netryx Warehouse")
		db = SimpleNamespace(table_exists=lambda _doctype: False, sql=Mock())
		with (
			patch.object(persistence, "require_customization_admin") as require_admin,
			patch.object(persistence, "get_form_entry", return_value=entry),
			patch.object(persistence.frappe, "db", db),
		):
			result = persistence.get_customization_history("Netryx Warehouse")

		require_admin.assert_called_once_with()
		db.sql.assert_not_called()
		self.assertFalse(result["available"])
		self.assertEqual(result["versions"], [])

	def test_form_customization_status_distinguishes_unconfigured_and_unavailable(self):
		entry = SimpleNamespace(doctype="Netryx Warehouse")
		unconfigured_db = SimpleNamespace(table_exists=lambda _doctype: True, exists=lambda *_args: False)
		with (
			patch.object(persistence, "require_customization_reader", return_value={"role_mode": "admin"}),
			patch.object(persistence, "get_form_entry", return_value=entry),
			patch.object(persistence, "get_base_field_metadata", return_value=[]),
			patch.object(persistence.frappe, "db", unconfigured_db),
		):
			unconfigured = persistence.get_form_customization("Netryx Warehouse")
		self.assertEqual(unconfigured["configuration_status"], "Not Configured")
		self.assertTrue(unconfigured["storage_available"])

		unavailable_db = SimpleNamespace(table_exists=lambda _doctype: False, exists=lambda *_args: False)
		with (
			patch.object(persistence, "require_customization_reader", return_value={"role_mode": "admin"}),
			patch.object(persistence, "get_form_entry", return_value=entry),
			patch.object(persistence, "get_base_field_metadata", return_value=[]),
			patch.object(persistence.frappe, "db", unavailable_db),
		):
			unavailable = persistence.get_form_customization("Netryx Warehouse")
		self.assertEqual(unavailable["configuration_status"], "Unavailable")
		self.assertFalse(unavailable["storage_available"])

		with (
			patch.object(persistence, "require_customization_admin", return_value={"role_mode": "admin"}),
			patch.object(persistence, "require_active_entitlement"),
			patch.object(persistence, "get_form_entry", return_value=entry),
			patch.object(persistence.frappe, "db", unavailable_db),
		):
			with self.assertRaises(frappe.ValidationError):
				persistence.save_form_customization(
					{"doctype": "Netryx Warehouse"}, expected_version=0, change_summary="Missing storage"
				)
			with self.assertRaises(frappe.ValidationError):
				persistence.restore_customization_version("Netryx Warehouse", 1, expected_version=0)

	def test_json_object_arguments_accept_objects_and_json_strings(self):
		value = {"doctype": "Netryx Warehouse", "overrides": []}
		self.assertEqual(api._object_argument(value, "payload"), value)
		self.assertEqual(api._object_argument('{"field_placements":{}}', "layout"), {"field_placements": {}})
		self.assertIsNone(api._object_argument(None, "layout", required=False))

	def test_json_object_arguments_reject_malformed_or_non_object_values(self):
		for value in ("{bad json", "[]", 3, None):
			with self.subTest(value=type(value).__name__), self.assertRaises(frappe.ValidationError):
				api._object_argument(value, "payload")

	def test_integer_arguments_accept_rpc_digits_and_reject_invalid_values(self):
		self.assertEqual(api._integer_argument("12", "version", minimum=0), 12)
		self.assertEqual(api._integer_argument(0, "version", minimum=0), 0)
		for value in (True, -1, 1.5, "1.5", "", None):
			with self.subTest(value=repr(value)), self.assertRaises(frappe.ValidationError):
				api._integer_argument(value, "version", minimum=0)

	def test_save_decodes_rpc_payload_and_delegates_validated_arguments(self):
		with patch.object(api, "_save_form_customization", return_value={"ok": True}) as save:
			result = api.save_form_customization(
				'{"doctype":"Netryx Warehouse","overrides":[]}',
				"3",
				"API save",
				'{"columns":2}',
			)
		self.assertEqual(result, {"ok": True})
		save.assert_called_once_with(
			{"doctype": "Netryx Warehouse", "overrides": []},
			expected_version=3,
			change_summary="API save",
			layout={"columns": 2},
		)

	def test_non_text_summary_is_rejected_before_service_call(self):
		with patch.object(api, "_save_form_customization") as save:
			with self.assertRaises(frappe.ValidationError):
				api.save_form_customization(
					'{"doctype":"Netryx Warehouse"}', 0, None  # type: ignore[arg-type]
				)
		save.assert_not_called()

	def test_unexpected_service_exception_is_logged_and_masked(self):
		with (
			patch.object(api, "_get_form_customization", side_effect=RuntimeError("sensitive backend detail")),
			patch.object(api.frappe, "log_error") as log_error,
			self.assertRaises(api.CustomizationPersistenceError) as raised,
		):
			api.get_form_customization("Netryx Warehouse")
		self.assertNotIn("sensitive backend detail", str(raised.exception))
		log_error.assert_called_once_with(title="Netryx Customization API internal error")

	def test_history_bounds_and_restore_integer_arguments(self):
		with patch.object(api, "_get_customization_history", return_value={"versions": []}) as history:
			api.get_customization_history("Netryx Warehouse", "25")
			history.assert_called_once_with("Netryx Warehouse", limit=25)
		for limit in (0, 201, "many"):
			with self.subTest(limit=limit), self.assertRaises(frappe.ValidationError):
				api.get_customization_history("Netryx Warehouse", limit)

		with patch.object(api, "_restore_customization_version", return_value={"ok": True}) as restore:
			api.restore_customization_version("Netryx Warehouse", "2", "3", "Restore through API")
		restore.assert_called_once_with(
			"Netryx Warehouse", 2, expected_version=3, change_summary="Restore through API"
		)

	def test_rpc_functions_are_whitelisted_and_not_guest_enabled(self):
		for name in (
			"get_form_customization",
			"get_customization_history",
			"save_form_customization",
			"restore_customization_version",
		):
			method = getattr(api, name)
			self.assertIn(method, frappe.whitelisted)
			self.assertNotIn(method, frappe.guest_methods)

	def test_restore_rejects_cross_form_version_and_parent_ownership(self):
		version = SimpleNamespace(
			reference_doctype="Netryx Customer",
			form_customization="Netryx Customer",
			status="Active",
			version_number=1,
		)
		with self.assertRaises(frappe.PermissionError):
			persistence._validate_restore_version_owner(version, "Netryx Warehouse", "Netryx Warehouse")
		version.reference_doctype = "Netryx Warehouse"
		with self.assertRaises(frappe.PermissionError):
			persistence._validate_restore_version_owner(version, "Netryx Warehouse", "Netryx Customer")
		with self.assertRaises(frappe.ValidationError):
			persistence._validate_restore_version_owner(
				SimpleNamespace(
					reference_doctype="Netryx Warehouse",
					form_customization="Netryx Warehouse",
					status="Pending",
					version_number=1,
				),
				"Netryx Warehouse",
				"Netryx Warehouse",
			)

	def test_restore_rejects_foreign_parent_and_invalid_snapshot_safely(self):
		version = SimpleNamespace(new_snapshot="not-json")
		with self.assertRaises(persistence.CustomizationPersistenceError) as raised:
			persistence._parse_restore_snapshot(version, "Netryx Warehouse")
		self.assertNotIn("not-json", str(raised.exception))
		version.new_snapshot = '{"doctype":"Netryx Customer","custom_fields":[]}'
		with self.assertRaises(frappe.PermissionError):
			persistence._parse_restore_snapshot(version, "Netryx Warehouse")
		version.new_snapshot = '{"doctype":"Netryx Warehouse","custom_fields":{}}'
		with self.assertRaises(persistence.CustomizationPersistenceError):
			persistence._parse_restore_snapshot(version, "Netryx Warehouse")

	def test_verify_recovered_state_excludes_retained_hidden_new_custom_field(self):
		fields = [
			SimpleNamespace(fieldname="customer_code", hidden=0, reqd=1),
			SimpleNamespace(fieldname="notes", hidden=0, reqd=0),
			SimpleNamespace(fieldname="cf_new_field_1", hidden=1, reqd=0),
		]
		meta = SimpleNamespace(fields=fields)
		pre_state = {
			"custom_fields": {"cf_new_field_1": None},
			"property_setters": [],
			"field_metadata": {},
			"field_order": ["customer_code", "notes"],
		}
		with (
			patch.object(persistence.frappe, "clear_cache"),
			patch.object(persistence.frappe, "get_meta", return_value=meta),
		):
			self.assertEqual(persistence._verify_recovered_state("Netryx Customer", pre_state), [])

		# If the retained new field is NOT hidden/optional, recovery still fails.
		fields[2].hidden = 0
		with (
			patch.object(persistence.frappe, "clear_cache"),
			patch.object(persistence.frappe, "get_meta", return_value=meta),
		):
			errs = persistence._verify_recovered_state("Netryx Customer", pre_state)
			self.assertTrue(any("cf_new_field_1" in err for err in errs))

		# If an existing base field changed order, recovery still fails.
		fields[2].hidden = 1
		meta_reordered = SimpleNamespace(fields=[fields[1], fields[0], fields[2]])
		with (
			patch.object(persistence.frappe, "clear_cache"),
			patch.object(persistence.frappe, "get_meta", return_value=meta_reordered),
		):
			errs = persistence._verify_recovered_state("Netryx Customer", pre_state)
			self.assertIn("Form-level field_order was not restored.", errs)

	def test_disabled_form_without_active_version_allows_retry_unless_recovery_required(self):
		entry = SimpleNamespace(doctype="Netryx Customer")
		cfg_doc = SimpleNamespace(
			reference_doctype="Netryx Customer",
			version=1,
			enabled=0,
			configuration_status="Disabled",
			tabs_json="[]",
			sections_json="[]",
			layout_json="{}",
			field_customizations=[],
		)

		for recovery_exists, expect_payload in ((False, True), (True, False)):
			db = SimpleNamespace(
				table_exists=lambda _dt: True,
				exists=lambda dt, arg=None: (
					True
					if dt == persistence.FORM_CFG_DOCTYPE
					else (recovery_exists if isinstance(arg, dict) and arg.get("status") == "RECOVERY_REQUIRED" else False)
				),
			)
			with (
				self.subTest(recovery_exists=recovery_exists),
				patch.object(persistence, "require_customization_reader", return_value={"role_mode": "admin"}),
				patch.object(persistence, "get_form_entry", return_value=entry),
				patch.object(persistence, "get_base_field_metadata", return_value=[]),
				patch.object(persistence, "_get_latest_active_version_doc", return_value=None),
				patch.object(persistence.frappe, "db", db),
				patch.object(persistence.frappe, "get_doc", return_value=cfg_doc),
			):
				result = persistence.get_form_customization("Netryx Customer")
			if expect_payload:
				self.assertEqual(result["version"], 0)
				self.assertEqual(result["edit_payload"]["doctype"], "Netryx Customer")
			else:
				self.assertIsNone(result["edit_payload"])
