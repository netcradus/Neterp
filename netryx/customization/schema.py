"""Safe metadata resolution and effective schema builders for Netryx customization (M1).

Reads base DocType JSON definitions strictly for DocTypes allowlisted in
``FORM_REGISTRY``. Never exposes arbitrary internal, excluded, or security
DocTypes, and performs zero database writes or schema mutations.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import frappe
from frappe import _

from netryx.customization.registry import (
	FORM_REGISTRY,
	FUTURE_MODULE_FORM_MAP,
	IMPLEMENTED_MODULE_IDS,
	MODULE_FORM_MAP,
	PROTECTED_STOCK_OPERATIONS,
	STOCK_LEDGER_PROTECTED_FIELDS,
	SYSTEM_LOCKED_FIELDS,
	FormRegistryEntry,
	get_exclusion_reason,
	is_excluded_doctype,
)
from netryx.tenant_api.guards import require_tenant_admin, require_tenant_member

LAYOUT_FIELDTYPES = frozenset({"Section Break", "Column Break", "Tab Break"})
_APP_ROOT = Path(__file__).resolve().parents[1]


def require_customization_admin() -> dict:
	"""Enforce Tenant Admin (or Super Admin) authorization for customization management."""
	return require_tenant_admin()


def require_customization_reader() -> dict:
	"""Allow authenticated tenant members to read effective published schemas."""
	return require_tenant_member()


def _require_nonempty_str(value: object, label: str) -> str:
	if not isinstance(value, str):
		frappe.throw(_("{0} must be a string.").format(label), frappe.ValidationError)
	clean = value.strip()
	if not clean:
		frappe.throw(_("{0} is required.").format(label), frappe.ValidationError)
	return clean


def get_form_entry(doctype: str) -> FormRegistryEntry:
	"""Return the authoritative registry entry or raise PermissionError / ValidationError."""
	clean = _require_nonempty_str(doctype, "DocType name")
	if is_excluded_doctype(clean):
		reason = get_exclusion_reason(clean) or _("DocType is protected.")
		frappe.throw(
			_("DocType '{0}' is not customizable: {1}").format(clean, reason),
			frappe.PermissionError,
		)
	entry = FORM_REGISTRY.get(clean)
	if not entry:
		frappe.throw(
			_("DocType '{0}' is not registered as a customizable Netryx form.").format(clean),
			frappe.ValidationError,
		)
	return entry


def get_registered_forms(*, module: str | None = None) -> list[dict[str, Any]]:
	"""Return metadata summaries for registered customizable forms."""
	clean_module: str | None = None
	if module is not None:
		if not isinstance(module, str):
			frappe.throw(_("Module name must be a string."), frappe.ValidationError)
		clean_module = module.strip() or None
		if clean_module and clean_module not in IMPLEMENTED_MODULE_IDS:
			frappe.throw(
				_("Module '{0}' has no customizable forms registered.").format(clean_module),
				frappe.ValidationError,
			)

	forms: list[dict[str, Any]] = []
	for entry in FORM_REGISTRY.values():
		if clean_module and entry.module != clean_module:
			continue
		forms.append(
			{
				"doctype": entry.doctype,
				"module": entry.module,
				"label": entry.label,
				"is_submittable": entry.is_submittable,
				"allow_custom_fields": entry.allow_custom_fields,
				"supported_field_count": len(entry.supported_base_fields),
				"configurable_field_count": len(entry.configurable_fields),
				"locked_field_count": len(entry.form_locked_fields),
				"extensible_select_fields": list(entry.extensible_select_fields),
			}
		)
	return forms


def get_module_form_map(*, include_future: bool = False) -> dict[str, list[str]]:
	"""Return module-to-DocType mappings for implemented modules (and optionally future IDs)."""
	if not isinstance(include_future, bool):
		frappe.throw(_("include_future must be a boolean."), frappe.ValidationError)
	mapping: dict[str, list[str]] = {
		mod: list(doctypes) for mod, doctypes in MODULE_FORM_MAP.items()
	}
	if include_future:
		for mod, doctypes in FUTURE_MODULE_FORM_MAP.items():
			mapping[mod] = list(doctypes)
	return mapping


def get_form_policy(doctype: str) -> dict[str, Any]:
	"""Return the complete locked/configurable/extensible policy for a registered DocType."""
	entry = get_form_entry(doctype)
	return {
		"doctype": entry.doctype,
		"module": entry.module,
		"label": entry.label,
		"is_submittable": entry.is_submittable,
		"system_locked_fields": sorted(SYSTEM_LOCKED_FIELDS),
		"form_locked_fields": list(entry.form_locked_fields),
		"locked_fields": sorted(entry.locked_fields),
		"configurable_fields": list(entry.configurable_fields),
		"base_required_fields": list(entry.base_required_fields),
		"extensible_select_fields": list(entry.extensible_select_fields),
		"allowed_custom_fieldtypes": list(entry.allowed_custom_fieldtypes),
		"allowed_link_targets": list(entry.allowed_link_targets),
		"allow_custom_fields": entry.allow_custom_fields,
		"stock_ledger_protected_fields": sorted(STOCK_LEDGER_PROTECTED_FIELDS),
		"protected_stock_operations": sorted(PROTECTED_STOCK_OPERATIONS),
	}


def _load_doctype_json(entry: FormRegistryEntry) -> dict[str, Any]:
	"""Load the verified DocType JSON definition directly from the netryx app directory."""
	json_path = _APP_ROOT / entry.json_relpath
	if not json_path.is_file():
		frappe.throw(
			_("Base DocType definition file not found for '{0}'.").format(entry.doctype),
			frappe.DoesNotExistError,
		)
	with json_path.open("r", encoding="utf-8") as fh:
		data = json.load(fh)
	if data.get("name") != entry.doctype:
		frappe.throw(
			_("Base DocType definition mismatch for '{0}'.").format(entry.doctype),
			frappe.ValidationError,
		)
	return data


def _parse_select_options(options: str | None) -> list[str]:
	if not options or not isinstance(options, str):
		return []
	return [line.strip() for line in options.splitlines() if line.strip()]


def get_base_field_metadata(doctype: str) -> list[dict[str, Any]]:
	"""Resolve actual base field metadata from the registered DocType JSON definition."""
	entry = get_form_entry(doctype)
	raw_doc = _load_doctype_json(entry)
	raw_fields = raw_doc.get("fields") or []
	field_order = raw_doc.get("field_order") or []
	order_index = {fname: idx for idx, fname in enumerate(field_order)}

	locked = entry.locked_fields
	base_reqd = set(entry.base_required_fields)
	extensible = set(entry.extensible_select_fields)
	supported = set(entry.supported_base_fields)

	resolved: list[dict[str, Any]] = []
	for idx, f in enumerate(raw_fields):
		fieldname = f.get("fieldname")
		fieldtype = f.get("fieldtype")
		if not fieldname or fieldtype in LAYOUT_FIELDTYPES:
			continue
		if fieldname not in supported:
			continue

		is_locked = fieldname in locked
		is_select = fieldtype == "Select"
		resolved.append(
			{
				"fieldname": fieldname,
				"label": f.get("label") or fieldname,
				"fieldtype": fieldtype,
				"reqd": bool(int(f.get("reqd") or 0)) or (fieldname in base_reqd),
				"base_reqd": bool(int(f.get("reqd") or 0)) or (fieldname in base_reqd),
				"read_only": bool(int(f.get("read_only") or 0)),
				"hidden": bool(int(f.get("hidden") or 0)),
				"default": f.get("default"),
				"length": int(f["length"]) if f.get("length") else None,
				"options": f.get("options"),
				"select_options": _parse_select_options(f.get("options")) if is_select else [],
				"in_list_view": bool(int(f.get("in_list_view") or 0)),
				"sort_order": order_index.get(fieldname, idx),
				"is_locked": is_locked,
				"is_configurable": not is_locked and fieldname in entry.configurable_fields,
				"is_extensible_select": is_select and (fieldname in extensible),
				"is_custom": False,
			}
		)

	resolved.sort(key=lambda item: item["sort_order"])
	return resolved


def get_base_field_map(doctype: str) -> dict[str, dict[str, Any]]:
	"""Return base field metadata keyed by fieldname for a registered DocType."""
	return {field["fieldname"]: field for field in get_base_field_metadata(doctype)}


def _merge_validated_effective_schema(
	entry: FormRegistryEntry,
	base_fields: list[dict[str, Any]],
	*,
	overrides: list[dict[str, Any]],
	custom_fields: list[dict[str, Any]],
	sections: list[dict[str, Any]],
	tabs: list[dict[str, Any]],
) -> dict[str, Any]:
	"""Merge pre-validated customization records with defense-in-depth invariants.

	Role filtering is intentionally excluded from M1; in M2+ effective role
	permissions must be resolved strictly from ``frappe.session.user`` server-side,
	never from a caller-provided role string.
	"""
	locked_fields = entry.locked_fields
	base_fieldnames = {b["fieldname"] for b in base_fields}
	override_map = {str(o["fieldname"]): o for o in overrides}

	merged_fields: list[dict[str, Any]] = []
	for base in base_fields:
		fname = base["fieldname"]
		field_out = dict(base)
		if (not base["is_locked"]) and (fname not in locked_fields) and (fname in override_map):
			ov = override_map[fname]
			if ov.get("label"):
				field_out["label"] = ov["label"]
			if "hidden" in ov:
				# Defense in depth: base-required fields can never be hidden.
				field_out["hidden"] = False if base["base_reqd"] else bool(ov["hidden"])
			if "reqd" in ov and ov["reqd"] is not None:
				field_out["reqd"] = bool(base["base_reqd"] or ov["reqd"])
			if "read_only" in ov and ov["read_only"] is not None:
				field_out["read_only"] = bool(base["read_only"] or ov["read_only"])
			if "default" in ov and ov["default"] is not None:
				field_out["default"] = ov["default"]
			if "sort_order" in ov and ov["sort_order"] is not None:
				field_out["sort_order"] = int(ov["sort_order"])
			if "section_key" in ov:
				field_out["section_key"] = ov["section_key"]
			if "tab_key" in ov:
				field_out["tab_key"] = ov["tab_key"]
			if "help_text" in ov:
				field_out["help_text"] = ov["help_text"]
			if base["is_extensible_select"] and ov.get("extra_options"):
				base_opts = list(base["select_options"])
				for opt in ov["extra_options"]:
					if opt not in base_opts:
						base_opts.append(opt)
				field_out["select_options"] = base_opts
				field_out["options"] = "\n".join(base_opts)
		merged_fields.append(field_out)

	seen_custom: set[str] = set()
	for cf in custom_fields:
		fkey = cf["field_key"]
		ftype = cf["fieldtype"]
		if fkey in base_fieldnames or fkey in locked_fields or fkey in seen_custom:
			frappe.throw(
				_("Custom field key '{0}' collides with an existing or protected field.").format(fkey),
				frappe.PermissionError,
			)
		if ftype not in entry.allowed_custom_fieldtypes:
			frappe.throw(
				_("Custom field type '{0}' is not allowed on '{1}'.").format(ftype, entry.doctype),
				frappe.ValidationError,
			)
		seen_custom.add(fkey)
		merged_fields.append(
			{
				"fieldname": fkey,
				"field_key": fkey,
				"label": cf["label"],
				"fieldtype": ftype,
				"reqd": bool(cf.get("reqd", False)),
				"base_reqd": False,
				"read_only": bool(cf.get("read_only", False)),
				"hidden": bool(cf.get("hidden", False)),
				"default": cf.get("default"),
				"length": cf.get("max_length"),
				"options": "\n".join(cf["options"]) if isinstance(cf.get("options"), list) else cf.get("options"),
				"select_options": list(cf["options"]) if ftype == "Select" and isinstance(cf.get("options"), list) else [],
				"min_value": cf.get("min_value"),
				"max_value": cf.get("max_value"),
				"validation_regex": cf.get("validation_regex"),
				"validation_type": cf.get("validation_type"),
				"validation_country": cf.get("validation_country"),
				"validation_id_type": cf.get("validation_id_type"),
				"validation_fallback": cf.get("validation_fallback"),
				"validation_normalize": cf.get("validation_normalize"),
				"section_key": cf.get("section_key"),
				"tab_key": cf.get("tab_key"),
				"sort_order": int(cf.get("sort_order", 1000)),
				"help_text": cf.get("help_text"),
				"is_locked": False,
				"is_configurable": True,
				"is_extensible_select": False,
				"is_custom": True,
			}
		)

	merged_fields.sort(key=lambda item: (int(item.get("sort_order", 0)), str(item["fieldname"])))

	return {
		"doctype": entry.doctype,
		"module": entry.module,
		"label": entry.label,
		"is_submittable": entry.is_submittable,
		"fields": merged_fields,
		"sections": [dict(s) for s in sections],
		"tabs": [dict(t) for t in tabs],
		"locked_fields": sorted(locked_fields),
		"schema_mode": "m1_in_memory",
	}


def build_effective_schema(
	doctype: str,
	*,
	overrides: list[dict[str, Any]] | None = None,
	custom_fields: list[dict[str, Any]] | None = None,
	sections: list[dict[str, Any]] | None = None,
	tabs: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
	"""Validate customization inputs and build a normalized effective schema structure.

	Always runs full server-side validation via ``validate_customization_payload``
	so direct callers can never bypass locked-field, type, collision, or layout rules.
	No caller-provided role argument is accepted.
	"""
	from netryx.customization.validator import validate_customization_payload

	payload: dict[str, Any] = {"doctype": doctype}
	if overrides is not None:
		payload["overrides"] = overrides
	if custom_fields is not None:
		payload["custom_fields"] = custom_fields
	if sections is not None:
		payload["sections"] = sections
	if tabs is not None:
		payload["tabs"] = tabs

	validated = validate_customization_payload(payload)
	return validated["effective_schema"]
