"""Metadata safety allowlists, target validation & conflict guards for M2 Frappe integration.

Verified against Frappe 16.67.1:
- ``CustomField.on_update`` calls ``validate_fields_for_doctype(self.dt)``,
  ``frappe.clear_cache(doctype=self.dt)``, and ``frappe.db.updatedb(self.dt)``
  (issues MariaDB DDL / implicit commit).
- ``CustomField.on_trash`` removes dependent Property Setters and clears cache;
  it does NOT drop the underlying SQL column, and Netryx policy further mandates
  hide/deactivate rather than deleting Custom Fields.
- ``PropertySetter.validate`` deletes any prior Property Setter matching
  ``(doc_type, property, field_name, row_name, doctype_or_field)`` on insert and
  clears cache before save completes.

NOTE: This module performs NO Property Setter or Custom Field writes.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Any, Mapping

import frappe
from frappe import _

from netryx.customization.schema import get_form_entry

# Removing a custom field from a tenant form must hide/deactivate it, never drop DB columns.
CUSTOM_FIELD_REMOVAL_POLICY = "hide_and_deactivate"

# Strictly allowlisted field-level Property Setter properties.
PROPERTY_SETTER_FIELD_ALLOWLIST: frozenset[str] = frozenset(
	{
		"label",
		"hidden",
		"reqd",
		"read_only",
		"default",
		"description",
		"options",  # Permitted ONLY for M1 extensible_select_fields (append-only).
	}
)

# Strictly allowlisted form-level (for_doctype=True) Property Setter properties.
PROPERTY_SETTER_FORM_ALLOWLIST: frozenset[str] = frozenset({"field_order"})

# Supported Frappe property_type values per allowed Property Setter property.
PROPERTY_SETTER_ALLOWED_TYPES: Mapping[str, frozenset[str]] = MappingProxyType(
	{
		"label": frozenset({"Data"}),
		"hidden": frozenset({"Check"}),
		"reqd": frozenset({"Check"}),
		"read_only": frozenset({"Check"}),
		"default": frozenset({"Data", "Small Text", "Text", "Int", "Float", "Currency", "Check", "Date", "Datetime"}),
		"description": frozenset({"Data", "Small Text", "Text"}),
		"options": frozenset({"Small Text", "Text"}),
		"field_order": frozenset({"Data", "Text"}),
	}
)

# Explicitly forbidden Property Setter properties (never allowed regardless of caller).
PROPERTY_SETTER_FORBIDDEN: frozenset[str] = frozenset(
	{
		"permlevel",
		"fetch_from",
		"depends_on",
		"mandatory_depends_on",
		"read_only_depends_on",
		"permissions",
		"allow_import",
		"is_submittable",
		"autoname",
		"naming_rule",
		"track_changes",
		"in_list_view",
		"in_standard_filter",
		"allow_on_submit",
		"fieldtype",
		"precision",
		"length",
		"unique",
		"no_copy",
		"set_only_once",
	}
)


def assert_allowed_property_setter(
	doctype: str,
	fieldname: str | None,
	property_name: str,
	*,
	for_doctype: bool = False,
	property_type: str | None = None,
	row_name: str | None = None,
) -> None:
	"""Enforce M2 Property Setter target identity, property type, allowlist, and M1 lock rules."""
	entry = get_form_entry(doctype)

	if not isinstance(for_doctype, bool):
		frappe.throw(_("for_doctype must be a boolean."), frappe.ValidationError)

	if row_name is not None:
		if not isinstance(row_name, str) or row_name.strip() != "":
			frappe.throw(
				_("Row-level Property Setters (row_name) are not allowed."),
				frappe.PermissionError,
			)

	if not isinstance(property_name, str) or not property_name.strip():
		frappe.throw(_("Property Setter property name must be a non-empty string."), frappe.ValidationError)
	prop = property_name.strip()

	if prop in PROPERTY_SETTER_FORBIDDEN:
		frappe.throw(
			_("Property Setter property '{0}' is strictly forbidden.").format(prop),
			frappe.PermissionError,
		)

	if for_doctype:
		if fieldname is not None and (not isinstance(fieldname, str) or fieldname.strip() != ""):
			frappe.throw(
				_("fieldname must be empty/None when for_doctype=True."),
				frappe.ValidationError,
			)
		if prop not in PROPERTY_SETTER_FORM_ALLOWLIST:
			frappe.throw(
				_("Form-level Property Setter '{0}' is not allowed.").format(prop),
				frappe.PermissionError,
			)
	else:
		if prop in PROPERTY_SETTER_FORM_ALLOWLIST:
			frappe.throw(
				_("Property Setter '{0}' is form-level only and requires for_doctype=True.").format(prop),
				frappe.PermissionError,
			)
		if not isinstance(fieldname, str) or not fieldname.strip():
			frappe.throw(_("fieldname is required for field-level Property Setter."), frappe.ValidationError)
		fname = fieldname.strip()

		if prop not in PROPERTY_SETTER_FIELD_ALLOWLIST:
			frappe.throw(
				_("Field-level Property Setter '{0}' is not allowed.").format(prop),
				frappe.PermissionError,
			)
		if fname in entry.locked_fields:
			frappe.throw(
				_("Field '{0}' on '{1}' is protected and cannot be modified via Property Setter.").format(
					fname, doctype
				),
				frappe.PermissionError,
			)
		if fname not in entry.configurable_fields:
			frappe.throw(
				_("Field '{0}' on '{1}' is not configurable via Property Setter.").format(fname, doctype),
				frappe.ValidationError,
			)
		if prop == "options" and fname not in entry.extensible_select_fields:
			frappe.throw(
				_("Property Setter 'options' is only allowed on M1 extensible Select fields ('{0}').").format(fname),
				frappe.PermissionError,
			)

	if property_type is not None:
		if not isinstance(property_type, str) or not property_type.strip():
			frappe.throw(_("property_type must be a non-empty string."), frappe.ValidationError)
		ptype = property_type.strip()
		allowed_types = PROPERTY_SETTER_ALLOWED_TYPES.get(prop, frozenset())
		if ptype not in allowed_types:
			frappe.throw(
				_("Invalid property_type '{0}' for Property Setter '{1}'. Allowed: {2}").format(
					ptype, prop, ", ".join(sorted(allowed_types))
				),
				frappe.ValidationError,
			)


def snapshot_existing_property_setter(
	doctype: str,
	fieldname: str | None,
	property_name: str,
	*,
	for_doctype: bool = False,
	property_type: str | None = None,
	row_name: str | None = None,
) -> dict[str, Any] | None:
	"""Read-only lookup & snapshot of any existing matching Property Setter.

	Never creates, modifies, or deletes any Property Setter.
	"""
	assert_allowed_property_setter(
		doctype,
		fieldname,
		property_name,
		for_doctype=for_doctype,
		property_type=property_type,
		row_name=row_name,
	)
	filters: dict[str, Any] = {
		"doc_type": doctype.strip(),
		"property": property_name.strip(),
		"doctype_or_field": "DocType" if for_doctype else "DocField",
	}
	if not for_doctype:
		filters["field_name"] = fieldname.strip() if isinstance(fieldname, str) else ""

	rows = frappe.get_all(
		"Property Setter",
		filters=filters,
		fields=[
			"name",
			"doc_type",
			"doctype_or_field",
			"field_name",
			"row_name",
			"property",
			"property_type",
			"value",
			"owner",
			"is_system_generated",
			"modified",
		],
		limit=1,
	)
	if not rows:
		return None
	return dict(frappe.get_doc("Property Setter", rows[0].name).as_dict())


def check_property_setter_conflict(
	doctype: str,
	fieldname: str | None,
	property_name: str,
	*,
	for_doctype: bool = False,
	property_type: str | None = None,
	row_name: str | None = None,
	managed_setter_names: set[str] | frozenset[str] = frozenset(),
) -> dict[str, Any] | None:
	"""Detect pre-existing Property Setters and block silently overwriting platform/unrelated ones.

	Returns the existing snapshot if it is explicitly managed in ``managed_setter_names``,
	or ``None`` if no conflicting setter exists. Raises ``PermissionError`` otherwise.
	"""
	existing = snapshot_existing_property_setter(
		doctype,
		fieldname,
		property_name,
		for_doctype=for_doctype,
		property_type=property_type,
		row_name=row_name,
	)
	if not existing:
		return None
	if existing["is_system_generated"] or existing["name"] not in managed_setter_names:
		frappe.throw(
			_(
				"Existing Property Setter '{0}' on {1} ({2}) is platform-owned or unmanaged "
				"and cannot be silently replaced."
			).format(existing["name"], doctype, property_name),
			frappe.PermissionError,
		)
	return existing
