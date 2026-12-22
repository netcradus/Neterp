"""Unit & security regression tests for the hardened Netryx M1 Customization Engine.

Covers original M1 checks (1–13) plus regression tests for review findings F1–F12,
registry immutability, module drift detection, and plain-text vs executable contexts.
"""

from __future__ import annotations

import unittest
from types import MappingProxyType
from unittest.mock import patch

import frappe

from netryx.customization import (
	EXCLUDED_DOCTYPES,
	FORM_REGISTRY,
	FUTURE_MODULE_FORM_MAP,
	FUTURE_MODULE_IDS,
	IMPLEMENTED_MODULE_IDS,
	MODULE_FORM_MAP,
	PROTECTED_SECURITY_DOCTYPES,
	STOCK_LEDGER_PROTECTED_FIELDS,
	FormRegistryEntry,
	build_effective_schema,
	get_base_field_map,
	get_base_field_metadata,
	get_exclusion_reason,
	get_form_policy,
	get_module_form_map,
	get_registered_forms,
	is_excluded_doctype,
	require_customization_admin,
	validate_custom_field_definition,
	validate_customization_payload,
	validate_field_override,
	validate_registry_integrity,
)
from netryx.customization.validator import safe_regex_fullmatch


class TestCustomizationEngineM1(unittest.TestCase):
	def setUp(self):
		super().setUp()
		# Allow running purely standalone without frappe.init()/Redis while keeping
		# real frappe.throw / _() behavior when invoked via bench run-tests.
		if getattr(frappe, "cache", None) is None:
			for mod in ("netryx.customization.schema", "netryx.customization.validator"):
				p_trans = patch(f"{mod}._", side_effect=lambda msg, *args, **kwargs: msg)
				p_trans.start()
				self.addCleanup(p_trans.stop)
			p_throw = patch(
				"frappe.throw",
				side_effect=lambda msg, exc=frappe.ValidationError, **_kwargs: (_ for _ in ()).throw(exc(msg)),
			)
			p_throw.start()
			self.addCleanup(p_throw.stop)

	# --- Core M1 & Registry Integrity ----------------------------------------

	def test_all_registered_forms_load_from_actual_doctype_json(self):
		self.assertEqual(validate_registry_integrity(), [])
		forms = get_registered_forms()
		self.assertEqual(
			{f["doctype"] for f in forms},
			{
				"Netryx Customer",
				"Netryx Supplier",
				"Netryx Item",
				"Netryx Warehouse",
				"Netryx Stock Transfer",
				"Netryx Stock Adjustment",
			},
		)
		for doctype, entry in FORM_REGISTRY.items():
			meta_fields = get_base_field_metadata(doctype)
			meta_names = {f["fieldname"] for f in meta_fields}
			self.assertEqual(meta_names, set(entry.supported_base_fields))
			policy = get_form_policy(doctype)
			self.assertEqual(policy["doctype"], doctype)
			self.assertTrue(set(entry.form_locked_fields).issubset(set(policy["locked_fields"])))

	def test_registry_mappings_are_immutable(self):
		for mapping in (FORM_REGISTRY, EXCLUDED_DOCTYPES, MODULE_FORM_MAP, FUTURE_MODULE_FORM_MAP):
			self.assertIsInstance(mapping, MappingProxyType)
			with self.assertRaises(TypeError):
				mapping["Injected"] = ()  # type: ignore[index]

	def test_registry_validator_catches_exclusions_duplicates_drift_and_bad_select(self):
		bad_entry_sle = FormRegistryEntry(
			doctype="Netryx Stock Ledger Entry",
			module="Inventory",
			json_relpath="netryx/doctype/netryx_stock_ledger_entry/netryx_stock_ledger_entry.json",
			label="SLE",
			is_submittable=False,
			supported_base_fields=("qty_delta",),
			base_required_fields=("qty_delta",),
			form_locked_fields=("qty_delta",),
			configurable_fields=(),
		)
		errors = validate_registry_integrity({"Netryx Stock Ledger Entry": bad_entry_sle})
		self.assertTrue(any("Excluded/protected DocType" in e for e in errors))

		bad_dup = FormRegistryEntry(
			doctype="Netryx Customer",
			module="Masters",
			json_relpath="netryx/doctype/netryx_customer/netryx_customer.json",
			label="Customer",
			is_submittable=False,
			supported_base_fields=("customer_code", "notes", "notes"),
			base_required_fields=("customer_code",),
			form_locked_fields=("customer_code",),
			configurable_fields=("notes",),
			extensible_select_fields=("notes",),
		)
		dup_errors = validate_registry_integrity({"Netryx Customer": bad_dup}, module_form_map={"Masters": ()})
		self.assertTrue(any("duplicate entries" in e for e in dup_errors))
		self.assertTrue(any("not a Select field" in e for e in dup_errors))
		self.assertTrue(any("missing from MODULE_FORM_MAP" in e for e in dup_errors))

		drift_errors = validate_registry_integrity(
			module_form_map={"Masters": ("Netryx Stock Transfer",), "Inventory": ()}
		)
		self.assertTrue(any("drift" in e for e in drift_errors))

		bad_link = FormRegistryEntry(
			doctype="Netryx Customer",
			module="Masters",
			json_relpath="netryx/doctype/netryx_customer/netryx_customer.json",
			label="Customer",
			is_submittable=False,
			supported_base_fields=("customer_code",),
			base_required_fields=("customer_code",),
			form_locked_fields=("customer_code",),
			configurable_fields=(),
			allowed_link_targets=("User",),
		)
		link_errors = validate_registry_integrity({"Netryx Customer": bad_link}, check_json_files=False)
		self.assertTrue(any("Link target" in e for e in link_errors))

	def test_unknown_and_excluded_doctypes_rejected(self):
		for unknown in ("Netryx Purchase Order", "Sales Order", "Fake DocType", ""):
			with self.assertRaises(frappe.ValidationError):
				get_form_policy(unknown)
			with self.assertRaises(frappe.ValidationError):
				get_base_field_metadata(unknown)
		for excluded in ("Netryx Stock Ledger Entry", "Netryx Stock Line"):
			self.assertTrue(is_excluded_doctype(excluded))
			self.assertIn(excluded, EXCLUDED_DOCTYPES)
			with self.assertRaises(frappe.PermissionError):
				get_form_policy(excluded)
		for protected_dt in PROTECTED_SECURITY_DOCTYPES:
			self.assertTrue(is_excluded_doctype(protected_dt))
			with self.assertRaises(frappe.PermissionError):
				get_form_policy(protected_dt)
		self.assertIn("qty_delta", STOCK_LEDGER_PROTECTED_FIELDS)

	def test_protected_fields_cannot_be_unlocked(self):
		for doctype, fieldname in (
			("Netryx Customer", "customer_code"),
			("Netryx Customer", "status"),
			("Netryx Customer", "credit_limit"),
			("Netryx Customer", "name"),
			("Netryx Customer", "docstatus"),
			("Netryx Item", "uom"),
			("Netryx Item", "is_stock_item"),
			("Netryx Item", "standard_buy_rate"),
			("Netryx Stock Transfer", "from_warehouse"),
			("Netryx Stock Transfer", "total_qty"),
			("Netryx Stock Adjustment", "direction"),
			("Netryx Stock Adjustment", "amended_from"),
		):
			with self.assertRaises(frappe.PermissionError):
				validate_field_override(
					doctype,
					{"fieldname": fieldname, "read_only": False, "hidden": False, "reqd": False},
				)
		with self.assertRaises(frappe.PermissionError):
			validate_field_override("Netryx Customer", {"fieldname": "customer_name", "hidden": True})
		with self.assertRaises(frappe.PermissionError):
			validate_field_override("Netryx Customer", {"fieldname": "customer_name", "reqd": False})

	# --- F1: Section & Tab Validation ----------------------------------------

	def test_f1_section_and_tab_references_strictly_validated(self):
		# Empty tabs/sections MUST NOT disable validation.
		with self.assertRaises(frappe.ValidationError):
			validate_customization_payload(
				{
					"doctype": "Netryx Customer",
					"tabs": [],
					"sections": [],
					"custom_fields": [
						{"field_key": "cf_tag", "label": "Tag", "fieldtype": "Data", "tab_key": "ghost_tab"}
					],
				}
			)
		# Omitted tabs/sections MUST NOT disable validation.
		with self.assertRaises(frappe.ValidationError):
			validate_customization_payload(
				{
					"doctype": "Netryx Customer",
					"overrides": [{"fieldname": "notes", "section_key": "ghost_sec"}],
				}
			)
		# Non-string tab_key / section_key rejected.
		with self.assertRaises(frappe.ValidationError):
			validate_customization_payload(
				{
					"doctype": "Netryx Customer",
					"sections": [{"key": "sec_one", "label": "One", "tab_key": ["bad"]}],
				}
			)
		# Populated valid refs succeed.
		res = validate_customization_payload(
			{
				"doctype": "Netryx Customer",
				"tabs": [{"key": "tab_main", "label": "Main"}],
				"sections": [{"key": "sec_extra", "label": "Extra", "tab_key": "tab_main"}],
				"custom_fields": [
					{
						"field_key": "cf_tag",
						"label": "Tag",
						"fieldtype": "Data",
						"tab_key": "tab_main",
						"section_key": "sec_extra",
					}
				],
			}
		)
		self.assertEqual(res["custom_fields"][0]["section_key"], "sec_extra")

	# --- F2: build_effective_schema Defense in Depth -------------------------

	def test_f2_effective_schema_rejects_unvalidated_direct_calls(self):
		# Forbidden custom field type rejected.
		with self.assertRaises(frappe.ValidationError):
			build_effective_schema(
				"Netryx Customer",
				custom_fields=[{"field_key": "cf_bad", "label": "Bad", "fieldtype": "HTML"}],
			)
		# Locked / base field collision rejected.
		with self.assertRaises(frappe.ValidationError):
			build_effective_schema(
				"Netryx Customer",
				custom_fields=[{"field_key": "customer_code", "label": "Spoof", "fieldtype": "Data"}],
			)
		# Hiding base-required field rejected.
		with self.assertRaises(frappe.PermissionError):
			build_effective_schema(
				"Netryx Customer",
				overrides=[{"fieldname": "customer_name", "hidden": True}],
			)
		# Weakening locked field rejected.
		with self.assertRaises(frappe.PermissionError):
			build_effective_schema(
				"Netryx Customer",
				overrides=[{"fieldname": "credit_limit", "read_only": False}],
			)
		# Role parameter is no longer accepted (no caller role spoofing).
		with self.assertRaises(TypeError):
			build_effective_schema("Netryx Customer", role="super")  # type: ignore[call-arg]

	# --- F3: Strict Safe-Regex Grammar ---------------------------------------

	def test_f3_safe_regex_grammar(self):
		unsafe_patterns = (
			"((a)+)+$",
			"(a+)+$",
			"(a|a)+$",
			"(a|aa)+$",
			r"(a)\1$",
			"(?=abc)abc",
			"(?i)abc",
			"a++",
			"a*?",
			"a{1,200}",
			".*.*.*$",
			"a\nb",
		)
		for bad in unsafe_patterns:
			with self.assertRaises(frappe.ValidationError, msg=f"Regex must be rejected: {bad}"):
				validate_custom_field_definition(
					"Netryx Customer",
					{"field_key": "cf_pat", "label": "Pattern", "fieldtype": "Data", "validation_regex": bad},
				)
		# Legitimate business patterns succeed.
		for good in (r"^[A-Z0-9-]+$", r"^\d{2}[A-Z]{5}\d{4}[A-Z]$", r"^(RETAIL|WHOLESALE|VIP)$", r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+$"):
			res = validate_custom_field_definition(
				"Netryx Customer",
				{"field_key": "cf_pat", "label": "Pattern", "fieldtype": "Data", "validation_regex": good},
			)
			self.assertEqual(res["validation_regex"], good)
		# Bounded matching length enforced.
		with self.assertRaises(frappe.ValidationError):
			safe_regex_fullmatch(r"^[A-Z]+$", "A" * 201)

	# --- F4 & F5: Legitimate Business Text vs HTML/XSS -----------------------

	def test_f4_legitimate_business_text_allowed(self):
		for text in (
			"Select address from list",
			"Condition = good",
			"Option = A",
			"Zone = 1",
			"Update customer contact where applicable",
			"Reason for return",
		):
			ov = validate_field_override("Netryx Customer", {"fieldname": "notes", "label": text[:80], "help_text": text})
			self.assertEqual(ov["help_text"], text)
		sel = validate_custom_field_definition(
			"Netryx Customer",
			{"field_key": "cf_cond", "label": "Condition = good", "fieldtype": "Select", "options": ["Option = A", "Zone = 1"]},
		)
		self.assertEqual(sel["options"], ["Option = A", "Zone = 1"])

	def test_f5_html_svg_iframe_script_and_event_handlers_rejected(self):
		for xss in (
			"<script>alert(1)</script>",
			"<img src=x onerror=alert(1)>",
			"<svg onload=alert(1)>",
			'<iframe src="https://evil.example"></iframe>',
			"javascript:alert(1)",
			"onclick=alert(1)",
			"onload=evil()",
		):
			with self.assertRaises(frappe.ValidationError, msg=f"XSS must be rejected: {xss}"):
				validate_field_override("Netryx Customer", {"fieldname": "notes", "label": xss})
			with self.assertRaises(frappe.ValidationError, msg=f"XSS in option must be rejected: {xss}"):
				validate_custom_field_definition(
					"Netryx Customer",
					{"field_key": "cf_xss", "label": "Safe", "fieldtype": "Select", "options": [xss]},
				)

	# --- F6: Strict Keys (fullmatch / no trailing newline) -------------------

	def test_f6_strict_keys_reject_trailing_newline(self):
		for bad_key in ("cf_valid\n", "region", "cf_Upper", "cf_1bad", "cf_a"):
			with self.assertRaises(frappe.ValidationError):
				validate_custom_field_definition(
					"Netryx Customer",
					{"field_key": bad_key, "label": "Bad", "fieldtype": "Data"},
				)
		with self.assertRaises(frappe.ValidationError):
			validate_customization_payload(
				{"doctype": "Netryx Customer", "tabs": [{"key": "tab_ok\n", "label": "Bad"}]}
			)
		with self.assertRaises(frappe.ValidationError):
			validate_customization_payload(
				{"doctype": "Netryx Customer", "sections": [{"key": "sec_ok\n", "label": "Bad"}]}
			)

	# --- F7: Default vs Regex Consistency ------------------------------------

	def test_f7_default_checked_against_validation_regex(self):
		with self.assertRaises(frappe.ValidationError):
			validate_custom_field_definition(
				"Netryx Customer",
				{
					"field_key": "cf_code",
					"label": "Code",
					"fieldtype": "Data",
					"validation_regex": r"^[A-Z]{3}-\d{2}$",
					"default": "12345",
				},
			)
		ok = validate_custom_field_definition(
			"Netryx Customer",
			{
				"field_key": "cf_code",
				"label": "Code",
				"fieldtype": "Data",
				"validation_regex": r"^[A-Z]{3}-\d{2}$",
				"default": "ABC-12",
			},
		)
		self.assertEqual(ok["default"], "ABC-12")
		# Executable formula in default still rejected with ValidationError.
		for bad_default in ("=SUM(A1:A2)", "eval('1+1')", "frappe.db.sql('x')"):
			with self.assertRaises(frappe.ValidationError):
				validate_custom_field_definition(
					"Netryx Customer",
					{"field_key": "cf_note", "label": "Note", "fieldtype": "Data", "default": bad_default},
				)

	# --- F8: Hidden + Mandatory Fields ---------------------------------------

	def test_f8_hidden_mandatory_requires_nonempty_default(self):
		with self.assertRaises(frappe.ValidationError):
			validate_custom_field_definition(
				"Netryx Customer",
				{"field_key": "cf_req", "label": "Req", "fieldtype": "Data", "hidden": True, "reqd": True, "default": ""},
			)
		with self.assertRaises(frappe.ValidationError):
			validate_custom_field_definition(
				"Netryx Customer",
				{"field_key": "cf_req", "label": "Req", "fieldtype": "Data", "hidden": True, "reqd": True},
			)
		with self.assertRaises(frappe.ValidationError):
			validate_field_override(
				"Netryx Customer",
				{"fieldname": "notes", "hidden": True, "reqd": True},
			)
		ok_cf = validate_custom_field_definition(
			"Netryx Customer",
			{"field_key": "cf_req", "label": "Req", "fieldtype": "Data", "hidden": True, "reqd": True, "default": "N/A"},
		)
		self.assertEqual(ok_cf["default"], "N/A")
		ok_ov = validate_field_override(
			"Netryx Customer",
			{"fieldname": "notes", "hidden": True, "reqd": True, "default": "Internal"},
		)
		self.assertEqual(ok_ov["default"], "Internal")

	# --- F9: Strict Collection Types -----------------------------------------

	def test_f9_falsy_nonlist_collections_rejected(self):
		for key in ("overrides", "custom_fields", "sections", "tabs"):
			for bad_val in ("", 0, False, {}, "abc"):
				with self.assertRaises(frappe.ValidationError, msg=f"{key}={bad_val!r} must be rejected"):
					validate_customization_payload({"doctype": "Netryx Customer", key: bad_val})
		# Explicit None is allowed.
		ok = validate_customization_payload(
			{"doctype": "Netryx Customer", "overrides": None, "custom_fields": None, "sections": None, "tabs": None}
		)
		self.assertEqual(ok["overrides"], [])

	# --- F10: Strict Date & Datetime Formats ---------------------------------

	def test_f10_strict_date_and_datetime_defaults(self):
		for bad_date in ("20261221", "2026-W51-1", "2026-02-30", "21/12/2026"):
			with self.assertRaises(frappe.ValidationError, msg=f"Bad Date {bad_date}"):
				validate_custom_field_definition(
					"Netryx Customer",
					{"field_key": "cf_dt", "label": "Date", "fieldtype": "Date", "default": bad_date},
				)
		ok_date = validate_custom_field_definition(
			"Netryx Customer",
			{"field_key": "cf_dt", "label": "Date", "fieldtype": "Date", "default": "2026-12-21"},
		)
		self.assertEqual(ok_date["default"], "2026-12-21")

		for bad_dt in ("2026-12-21", "20261221T101500", "2026-12-21T25:00:00"):
			with self.assertRaises(frappe.ValidationError, msg=f"Bad Datetime {bad_dt}"):
				validate_custom_field_definition(
					"Netryx Customer",
					{"field_key": "cf_ts", "label": "TS", "fieldtype": "Datetime", "default": bad_dt},
				)
		for good_dt in ("2026-12-21T14:30:00", "2026-12-21 14:30:00", "2026-12-21T14:30:00Z", "2026-12-21T14:30:00+05:30"):
			ok_ts = validate_custom_field_definition(
				"Netryx Customer",
				{"field_key": "cf_ts", "label": "TS", "fieldtype": "Datetime", "default": good_dt},
			)
			self.assertEqual(ok_ts["default"], good_dt)

	# --- F11: Type-Specific Attributes ---------------------------------------

	def test_f11_type_specific_layout_and_field_attributes(self):
		# Tab rejects section-only attributes.
		with self.assertRaises(frappe.ValidationError):
			validate_customization_payload(
				{"doctype": "Netryx Customer", "tabs": [{"key": "tab_a", "label": "A", "collapsible": True}]}
			)
		with self.assertRaises(frappe.ValidationError):
			validate_customization_payload(
				{"doctype": "Netryx Customer", "tabs": [{"key": "tab_a", "label": "A", "tab_key": "tab_a"}]}
			)
		# max_length rejected on non-text types.
		with self.assertRaises(frappe.ValidationError):
			validate_custom_field_definition(
				"Netryx Customer",
				{"field_key": "cf_num", "label": "Num", "fieldtype": "Int", "max_length": 5},
			)
		# min/max rejected on non-numeric types.
		with self.assertRaises(frappe.ValidationError):
			validate_custom_field_definition(
				"Netryx Customer",
				{"field_key": "cf_txt", "label": "Text", "fieldtype": "Data", "min_value": 1},
			)
		# Impossible Int range rejected.
		with self.assertRaises(frappe.ValidationError):
			validate_custom_field_definition(
				"Netryx Customer",
				{"field_key": "cf_num", "label": "Num", "fieldtype": "Int", "min_value": 1.2, "max_value": 1.8},
			)
		# Feasible Int range containing 2 succeeds.
		ok_int = validate_custom_field_definition(
			"Netryx Customer",
			{"field_key": "cf_num", "label": "Num", "fieldtype": "Int", "min_value": 1.2, "max_value": 2.8, "default": 2},
		)
		self.assertEqual(ok_int["default"], 2)

	# --- F12: Non-String Input Type Safety -----------------------------------

	def test_f12_non_string_doctype_and_module_rejected_cleanly(self):
		self.assertEqual(len(get_registered_forms(module=None)), len(FORM_REGISTRY))
		for bad in (None, 123, ["Netryx Customer"], {"name": "Netryx Customer"}, True):
			with self.assertRaises(frappe.ValidationError):
				get_form_policy(bad)  # type: ignore[arg-type]
			with self.assertRaises(frappe.ValidationError):
				get_base_field_metadata(bad)  # type: ignore[arg-type]
			if bad is not None:
				with self.assertRaises(frappe.ValidationError):
					get_registered_forms(module=bad)  # type: ignore[arg-type]
			self.assertFalse(is_excluded_doctype(bad))
			self.assertIsNone(get_exclusion_reason(bad))

	# --- Existing Policies (Select, Link, Auth, Module Map) ------------------

	def test_select_link_duplicates_and_module_map(self):
		with self.assertRaises(frappe.PermissionError):
			validate_field_override("Netryx Customer", {"fieldname": "status", "extra_options": ["Archived"]})
		ov = validate_field_override(
			"Netryx Stock Adjustment",
			{"fieldname": "adjustment_type", "extra_options": ["Cycle Count"]},
		)
		schema = build_effective_schema("Netryx Stock Adjustment", overrides=[ov])
		adj_field = next(f for f in schema["fields"] if f["fieldname"] == "adjustment_type")
		self.assertEqual(adj_field["select_options"], ["Opening", "Count", "Damage", "Found", "Cycle Count"])

		with self.assertRaises(frappe.PermissionError):
			validate_custom_field_definition(
				"Netryx Customer",
				{"field_key": "cf_ref", "label": "Ref", "fieldtype": "Link", "options": "User"},
			)
		with self.assertRaises(frappe.ValidationError):
			validate_customization_payload(
				{
					"doctype": "Netryx Customer",
					"custom_fields": [
						{"field_key": "cf_dup", "label": "One", "fieldtype": "Data"},
						{"field_key": "cf_dup", "label": "Two", "fieldtype": "Data"},
					],
				}
			)
		for bad_type in ("Code", "HTML", "Password", "Dynamic Link", "Table", "Attach", "JSON"):
			with self.assertRaises(frappe.ValidationError):
				validate_custom_field_definition(
					"Netryx Customer",
					{"field_key": "cf_bad", "label": "Bad", "fieldtype": bad_type},
				)

		impl_map = get_module_form_map(include_future=False)
		self.assertEqual(set(impl_map.keys()), set(IMPLEMENTED_MODULE_IDS))
		full_map = get_module_form_map(include_future=True)
		for future_mod in FUTURE_MODULE_IDS:
			self.assertEqual(full_map[future_mod], [])
		self.assertIn("customer_code", get_base_field_map("Netryx Customer"))

	def test_staff_blocked_from_admin_customization_guard_delegation(self):
		# Note: delegates to guards.require_tenant_admin; live Frappe session tests require allow_tests=True.
		with patch(
			"netryx.customization.schema.require_tenant_admin",
			side_effect=frappe.PermissionError("Tenant Admin access is required."),
		):
			with self.assertRaises(frappe.PermissionError):
				require_customization_admin()
