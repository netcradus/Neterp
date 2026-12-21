"""Site-independent tests for the whitelisted customization API boundary."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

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
