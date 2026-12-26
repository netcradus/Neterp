"""M2.2 Tenant Customization Persistence Service (Frappe metadata-backed).

Responsibilities:
- Site-scoped, session-authorized read/write/history/restore operations.
- Site-scoped Redis locking (bounded timeout) + optimistic expected_version check.
- Complete M1 preflight validation & Property Setter conflict detection BEFORE any DDL.
- Controlled Custom Field (create/update/hide-and-deactivate — never DROP/delete)
  and allowlisted Property Setter application (is_system_generated=0).
- Post-application live metadata verification via ``frappe.get_meta(doctype, cached=False)``.
- Compensating recovery from pre-apply snapshots on failure:
    * Recovery verified  -> version marked ``Failed`` (prior Active version stays Active).
    * Recovery failed    -> version marked ``RECOVERY_REQUIRED`` (config disabled, never Active).
- Restore previous valid configuration strictly through a new monotonic version record.

NOTE: Never uses ``ignore_validate=True``, never touches Super Admin, never drops
database columns/tables, and never accepts client-supplied role/user/tenant/audit identity.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Any

import frappe
from frappe import _
from frappe.utils import flt, now_datetime

from netryx.customization.field_validation import build_validation_descriptor
from netryx.customization.metadata_policy import (
	CUSTOM_FIELD_REMOVAL_POLICY,
	assert_allowed_property_setter,
	check_property_setter_conflict,
	snapshot_existing_property_setter,
)
from netryx.customization.schema import (
	get_base_field_map,
	get_base_field_metadata,
	get_form_entry,
	_load_doctype_json,
	require_customization_admin,
	require_customization_reader,
)
from netryx.tenant_api.guards import require_active_entitlement
from netryx.customization.validator import (
	_check_plain_text,
	validate_customization_payload,
)

FORM_CFG_DOCTYPE = "Netryx Form Customization"
VERSION_DOCTYPE = "Netryx Customization Version"

LOCK_TIMEOUT_SECONDS = 30.0
LOCK_BLOCKING_TIMEOUT_SECONDS = 5.0

FORBIDDEN_CALLER_KEYS = frozenset(
	{"user", "role", "roles", "tenant_id", "tenant", "changed_by", "changed_on", "owner", "modified_by", "site"}
)
ALLOWED_LAYOUT_JSON_KEYS = frozenset({"columns", "field_placements", "field_order"})

_FIELDTYPE_TO_PROPERTY_TYPE = {
	"Data": "Data",
	"Small Text": "Small Text",
	"Long Text": "Text",
	"Int": "Int",
	"Float": "Float",
	"Currency": "Currency",
	"Date": "Date",
	"Datetime": "Datetime",
	"Check": "Check",
	"Select": "Data",
	"Link": "Data",
}


class CustomizationPersistenceError(frappe.ValidationError):
	"""Raised when metadata persistence, locking, or verification fails."""


class VersionConflictError(frappe.ValidationError):
	"""Raised when expected_version does not match the current persisted version."""


class CustomizationLockError(frappe.ValidationError):
	"""Raised when the per-DocType site Redis lock cannot be acquired in time."""


# --- Guards & Locking --------------------------------------------------------


def _reject_spoofed_caller_keys(payload: dict[str, Any] | None) -> None:
	if not isinstance(payload, dict):
		return
	bad = set(payload.keys()) & FORBIDDEN_CALLER_KEYS
	if bad:
		frappe.throw(
			_("Caller-supplied identity/tenancy fields are forbidden: {0}").format(
				", ".join(sorted(str(k) for k in bad))
			),
			frappe.PermissionError,
		)


def _site_lock_key(doctype: str) -> str:
	site = getattr(getattr(frappe, "local", None), "site", "unknown")
	slug = doctype.strip().lower().replace(" ", "_")
	return f"netryx:customization:{site}:{slug}"


@contextmanager
def _acquire_doctype_lock(
	doctype: str,
	*,
	timeout: float = LOCK_TIMEOUT_SECONDS,
	blocking_timeout: float = LOCK_BLOCKING_TIMEOUT_SECONDS,
):
	"""Acquire a site-scoped Redis lock per target DocType with bounded wait."""
	lock_key = _site_lock_key(doctype)
	lock = frappe.cache.lock(
		lock_key,
		timeout=timeout,
		blocking=True,
		blocking_timeout=blocking_timeout,
		raise_on_release_error=False,
	)
	acquired = lock.acquire(blocking=True, blocking_timeout=blocking_timeout)
	if not acquired:
		frappe.throw(
			_("Another customization update is already running for '{0}'. Please retry shortly.").format(
				doctype
			),
			CustomizationLockError,
		)
	try:
		yield lock_key
	finally:
		try:
			lock.release()
		except Exception:
			pass


# --- Read Helpers ------------------------------------------------------------


def _get_latest_active_version_doc(doctype: str):
	name = frappe.db.get_value(
		VERSION_DOCTYPE,
		{"reference_doctype": doctype, "status": ["in", ["Active", "Restored"]]},
		"name",
		order_by="version_number desc",
	)
	return frappe.get_doc(VERSION_DOCTYPE, name) if name else None


def _get_latest_version_doc(doctype: str):
	name = frappe.db.get_value(
		VERSION_DOCTYPE,
		{"reference_doctype": doctype},
		"name",
		order_by="version_number desc",
	)
	return frappe.get_doc(VERSION_DOCTYPE, name) if name else None


def _assert_not_recovery_required(doctype: str) -> None:
	"""Block writes while any immutable version records an unresolved recovery incident."""
	recovery_name = frappe.db.get_value(
		VERSION_DOCTYPE,
		{"reference_doctype": doctype, "status": "RECOVERY_REQUIRED"},
		"name",
		order_by="version_number desc",
	)
	if recovery_name:
		recovery = frappe.get_doc(VERSION_DOCTYPE, recovery_name)
		cfg = frappe.db.get_value(
			FORM_CFG_DOCTYPE,
			doctype,
			["enabled", "configuration_status"],
			as_dict=True,
		)
		if cfg and (int(cfg.enabled or 0) or cfg.configuration_status != "Disabled"):
			frappe.throw(
				_("Customization '{0}' has an unresolved recovery incident and must remain disabled.").format(doctype),
				CustomizationPersistenceError,
			)
		frappe.throw(
			_("Customization '{0}' is blocked by version {1} in RECOVERY_REQUIRED status.").format(
				doctype, recovery.version_number
				),
				CustomizationPersistenceError,
			)


def _get_next_version_number(doctype: str) -> int:
	res = frappe.db.sql(
		f"SELECT COALESCE(MAX(version_number), 0) FROM `tab{VERSION_DOCTYPE}` WHERE reference_doctype=%s",
		(doctype,),
	)
	return int(res[0][0] or 0) + 1 if res else 1


def _setter_target_key(doctype: str, fieldname: str | None, property_name: str, *, for_doctype: bool) -> str:
	scope = "DocType" if for_doctype else "DocField"
	fname = "" if for_doctype else (fieldname or "").strip()
	return f"{doctype}|{fname}|{property_name}|{scope}"


def _property_setter_name(doctype: str, fieldname: str | None, property_name: str) -> str:
	return f"{doctype}-{fieldname or 'main'}-{property_name}"


def _resolve_managed_setter_names(doctype: str, managed_keys: set[str], version_doc=None) -> set[str]:
	"""Resolve only exact, verifiable Netryx-owned Property Setter identities."""
	if not managed_keys:
		return set()
	markers = {}
	if version_doc and version_doc.new_snapshot:
		try:
			markers = (json.loads(version_doc.new_snapshot).get("_managed") or {}).get("setter_markers") or {}
		except (TypeError, ValueError, AttributeError):
			markers = {}
	rows = frappe.get_all(
		"Property Setter",
		filters={"doc_type": doctype},
		fields=[
			"name",
			"doc_type",
			"field_name",
			"row_name",
			"property",
			"doctype_or_field",
			"module",
			"is_system_generated",
		],
	)
	matched: set[str] = set()
	for r in rows:
		key = _setter_target_key(
			r.doc_type,
			r.field_name,
			r.property,
			for_doctype=(r.doctype_or_field == "DocType"),
		)
		if key in managed_keys:
			if int(r.is_system_generated or 0):
				frappe.throw(
					_("Property Setter '{0}' is system-generated and cannot be managed by Netryx.").format(r.name),
					frappe.PermissionError,
				)
			for_doctype = r.doctype_or_field == "DocType"
			if r.row_name:
				frappe.throw(
					_("Managed Property Setter '{0}' has an unsupported row target.").format(r.name),
					frappe.PermissionError,
				)
			fname = None if for_doctype else r.field_name
			if r.name != _property_setter_name(doctype, fname, r.property):
				frappe.throw(
					_("Property Setter identity for '{0}.{1}' is ambiguous; refusing metadata writes.").format(
						fname or doctype, r.property
					),
					frappe.PermissionError,
				)
			marker = markers.get(key)
			# Historical key lists are not an ownership marker. If the explicit
			# Netryx module marker is absent, treat the target as ambiguous.
			if not marker or (
				marker.get("name") != r.name
				or marker.get("module") != "Netryx"
				or r.module != "Netryx"
			):
				frappe.throw(
					_("Netryx ownership marker mismatch for Property Setter '{0}'.").format(r.name),
					frappe.PermissionError,
				)
			if r.module not in (None, "", "Netryx"):
				frappe.throw(
					_("Property Setter '{0}' is owned by another module.").format(r.name),
					frappe.PermissionError,
				)
			matched.add(r.name)
	return matched


def _extract_managed_names(version_doc) -> tuple[set[str], set[str]]:
	"""Return (managed_custom_field_keys, managed_property_setter_keys) from version snapshot."""
	if not version_doc or not version_doc.new_snapshot:
		return set(), set()
	try:
		snap = json.loads(version_doc.new_snapshot)
	except (TypeError, ValueError):
		return set(), set()
	if not isinstance(snap, dict):
		return set(), set()
	meta = snap.get("_managed") or {}
	return set(meta.get("custom_fields") or []), set(meta.get("property_setter_keys") or [])


def _extract_setter_originals(version_doc) -> dict[str, dict[str, Any]]:
	if not version_doc or not version_doc.new_snapshot:
		return {}
	try:
		managed = (json.loads(version_doc.new_snapshot).get("_managed") or {})
	except (TypeError, ValueError, AttributeError):
		return {}
	originals = managed.get("setter_originals") or {}
	return originals if isinstance(originals, dict) else {}


def _doc_to_config_dict(cfg_doc) -> dict[str, Any]:
	"""Convert a Netryx Form Customization document into a clean JSON-safe snapshot dict."""
	tabs = json.loads(cfg_doc.tabs_json or "[]")
	sections = json.loads(cfg_doc.sections_json or "[]")
	layout = json.loads(cfg_doc.layout_json or "{}")
	rows = []
	for row in cfg_doc.field_customizations or []:
		rows.append(
			{
				"fieldname": row.fieldname,
				"is_custom_field": int(row.is_custom_field or 0),
				"custom_fieldtype": row.custom_fieldtype or "",
				"custom_label": row.custom_label or "",
				"is_active": int(row.is_active if row.is_active is not None else 1),
				"hidden": int(row.hidden or 0),
				"mandatory": int(row.mandatory or 0),
				"read_only": int(row.read_only or 0),
				"default_value": row.default_value or "",
				"display_order": int(row.display_order or 0),
				"insert_after": row.insert_after or "",
				"section_key": row.section_key or "",
				"tab_key": row.tab_key or "",
				"select_options": row.select_options or "",
				"help_text": row.help_text or "",
			}
		)
	return {
		"doctype": cfg_doc.reference_doctype,
		"version": int(cfg_doc.version or 0),
		"enabled": int(cfg_doc.enabled or 0),
		"configuration_status": cfg_doc.configuration_status,
		"tabs": tabs,
		"sections": sections,
		"layout": layout,
		"field_customizations": rows,
	}


def get_form_customization(doctype: str) -> dict[str, Any]:
	"""Read current config, registered base fields, and the active editable payload."""
	reader = require_customization_reader()
	can_manage = reader.get("role_mode") in ("admin", "super")
	entry = get_form_entry(doctype)
	available_fields = get_base_field_metadata(entry.doctype)
	form_storage_available = frappe.db.table_exists(FORM_CFG_DOCTYPE)
	version_storage_available = frappe.db.table_exists(VERSION_DOCTYPE)
	storage_available = form_storage_available and version_storage_available
	if not form_storage_available or not frappe.db.exists(FORM_CFG_DOCTYPE, entry.doctype):
		return {
			"doctype": entry.doctype,
			"exists": False,
			"storage_available": storage_available,
			"version": 0,
			"enabled": 0,
			"configuration_status": "Not Configured" if storage_available else "Unavailable",
			"tabs": [],
			"sections": [],
			"layout": {},
			"field_customizations": [],
			"available_fields": available_fields,
			"edit_payload": {
				"doctype": entry.doctype,
				"tabs": [],
				"sections": [],
				"overrides": [],
				"custom_fields": [],
				"layout": {},
			} if can_manage else None,
			"removal_policy": CUSTOM_FIELD_REMOVAL_POLICY,
		}
	cfg_doc = frappe.get_doc(FORM_CFG_DOCTYPE, entry.doctype)
	data = _doc_to_config_dict(cfg_doc)
	data["available_fields"] = available_fields
	data["storage_available"] = storage_available
	active_version = _get_latest_active_version_doc(entry.doctype) if version_storage_available else None
	has_recovery_incident = bool(
		can_manage
		and version_storage_available
		and frappe.db.exists(VERSION_DOCTYPE, {"reference_doctype": entry.doctype, "status": "RECOVERY_REQUIRED"})
	)
	field_validations: dict[str, dict[str, Any]] = {}
	snapshot = None
	if active_version and active_version.new_snapshot:
		try:
			parsed = json.loads(active_version.new_snapshot)
		except (TypeError, ValueError):
			parsed = None
		if isinstance(parsed, dict) and parsed.get("doctype") in (None, entry.doctype):
			snapshot = parsed
			for cf in snapshot.get("custom_fields") or []:
				if isinstance(cf, dict) and cf.get("field_key"):
					field_validations[str(cf["field_key"])] = build_validation_descriptor(cf)
	data["field_validations"] = field_validations
	data["edit_payload"] = None
	if can_manage and snapshot is not None:
		data["edit_payload"] = {
			"doctype": entry.doctype,
			"tabs": snapshot.get("tabs") or [],
			"sections": snapshot.get("sections") or [],
			"overrides": snapshot.get("overrides") or [],
			"custom_fields": snapshot.get("custom_fields") or [],
			"layout": snapshot.get("layout") or {},
		}
	elif (
		can_manage
		and version_storage_available
		and not active_version
		and not has_recovery_incident
		and not int(cfg_doc.enabled or 0)
		and cfg_doc.configuration_status == "Disabled"
	):
		data["version"] = 0
		data["edit_payload"] = {
			"doctype": entry.doctype,
			"tabs": [],
			"sections": [],
			"overrides": [],
			"custom_fields": [],
			"layout": {},
		}
	data["exists"] = True
	data["removal_policy"] = CUSTOM_FIELD_REMOVAL_POLICY
	return data


def get_customization_history(doctype: str, *, limit: int = 50) -> dict[str, Any]:
	"""Return version history metadata for a registered DocType (Tenant Admin only)."""
	require_customization_admin()
	entry = get_form_entry(doctype)
	clean_limit = max(1, min(int(limit or 50), 200))
	if not frappe.db.table_exists(VERSION_DOCTYPE):
		return {
			"doctype": entry.doctype,
			"versions": [],
			"total": 0,
			"available": False,
			"reason": "Customization version storage is not installed on this site.",
		}

	# Frappe v16's permission-aware metadata/query path can require Read access to
	# the global DocType DocType. Tenant Admin authorization above is the boundary;
	# query only this registered target's version rows and return safe history fields.
	rows = frappe.db.sql(
		f"""SELECT `name`, `reference_doctype`, `form_customization`, `version_number`,
				  `status`, `changed_by`, `changed_on`, `change_summary`
			FROM `tab{VERSION_DOCTYPE}`
			WHERE `reference_doctype` = %s
			  AND `form_customization` = %s
			ORDER BY `version_number` DESC
			LIMIT %s""",
		(entry.doctype, entry.doctype, clean_limit),
		as_dict=True,
	)
	for r in rows:
		r["changed_on"] = str(r["changed_on"]) if r.get("changed_on") else None
	return {"doctype": entry.doctype, "versions": rows, "total": len(rows), "available": True}


# --- Payload Normalization Helpers -------------------------------------------


def _serialize_default(val: Any) -> str:
	if val is None:
		return ""
	if isinstance(val, bool):
		return "1" if val else "0"
	return str(val)


def _format_options_text(options: Any) -> str:
	if options is None:
		return ""
	if isinstance(options, list):
		return "\n".join(str(o) for o in options)
	return str(options)


def _validated_payload_to_rows(validated: dict[str, Any], existing_rows: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
	"""Build Netryx Field Customization rows from validated M1 output.

	Existing custom fields omitted from the new payload are preserved with
	``is_active=0`` and ``hidden=1`` (hide/deactivate policy — never dropped).
	"""
	rows: list[dict[str, Any]] = []
	active_keys: set[str] = set()

	for ov in validated["overrides"]:
		fname = ov["fieldname"]
		active_keys.add(fname)
		rows.append(
			{
				"fieldname": fname,
				"is_custom_field": 0,
				"custom_fieldtype": "",
				"custom_label": ov.get("label") or "",
				"is_active": 1,
				"hidden": 1 if ov.get("hidden") else 0,
				"mandatory": 1 if ov.get("reqd") else 0,
				"read_only": 1 if ov.get("read_only") else 0,
				"default_value": _serialize_default(ov.get("default")),
				"display_order": int(ov.get("sort_order") or 0),
				"insert_after": ov.get("insert_after") or "",
				"section_key": ov.get("section_key") or "",
				"tab_key": ov.get("tab_key") or "",
				"select_options": _format_options_text(ov.get("extra_options")),
				"help_text": ov.get("help_text") or "",
			}
		)

	for cf in validated["custom_fields"]:
		fkey = cf["field_key"]
		active_keys.add(fkey)
		rows.append(
			{
				"fieldname": fkey,
				"is_custom_field": 1,
				"custom_fieldtype": cf["fieldtype"],
				"custom_label": cf["label"],
				"is_active": 1,
				"hidden": 1 if cf.get("hidden") else 0,
				"mandatory": 1 if cf.get("reqd") else 0,
				"read_only": 1 if cf.get("read_only") else 0,
				"default_value": _serialize_default(cf.get("default")),
				"display_order": int(cf.get("sort_order") or 1000),
				"insert_after": cf.get("insert_after") or "",
				"section_key": cf.get("section_key") or "",
				"tab_key": cf.get("tab_key") or "",
				"select_options": _format_options_text(cf.get("options")),
				"help_text": cf.get("help_text") or "",
			}
		)

	# Preserve previously persisted custom fields as deactivated (hide/deactivate policy).
	for old in existing_rows or []:
		if int(old.get("is_custom_field") or 0) and old["fieldname"] not in active_keys:
			deactivated = dict(old)
			deactivated["is_active"] = 0
			deactivated["hidden"] = 1
			deactivated["mandatory"] = 0
			rows.append(deactivated)

	return rows


def _extract_insert_after_and_strip(raw_payload: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
	"""Separate optional insert_after placement hints from strict M1 validation payload."""
	insert_after_map: dict[str, str] = {}
	cleaned = dict(raw_payload)

	for section_key, name_key in (("overrides", "fieldname"), ("custom_fields", "field_key")):
		items = cleaned.get(section_key)
		if isinstance(items, list):
			new_items = []
			for item in items:
				if isinstance(item, dict) and "insert_after" in item:
					copy = dict(item)
					val = copy.pop("insert_after")
					if val is not None and val != "":
						if not isinstance(val, str):
							frappe.throw(_("insert_after must be a string."), frappe.ValidationError)
						insert_after_map[str(copy.get(name_key) or "")] = val.strip()
					new_items.append(copy)
				else:
					new_items.append(item)
			cleaned[section_key] = new_items

	return cleaned, insert_after_map


# --- Metadata Snapshot, Apply, Verify & Compensating Recovery ----------------


def _snapshot_custom_field(doctype: str, fieldname: str) -> dict[str, Any] | None:
	name = frappe.db.get_value("Custom Field", {"dt": doctype, "fieldname": fieldname}, "name")
	if not name:
		return None
	doc = frappe.get_doc("Custom Field", name)
	return {
		"name": doc.name,
		"dt": doc.dt,
		"fieldname": doc.fieldname,
		"fieldtype": doc.fieldtype,
		"label": doc.label,
		"options": doc.options or "",
		"default": doc.default if doc.default is not None else "",
		"reqd": int(doc.reqd or 0),
		"read_only": int(doc.read_only or 0),
		"hidden": int(doc.hidden or 0),
		"description": doc.description or "",
		"insert_after": doc.insert_after or "",
	}


def _property_setter_specs_from_keys(doctype: str, keys: set[str]) -> list[dict[str, Any]]:
	"""Resolve previous active setter targets without broad or ambiguous identity matching."""
	result: list[dict[str, Any]] = []
	for key in sorted(keys):
		parts = key.split("|")
		if len(parts) != 4 or parts[0] != doctype or parts[3] not in ("DocField", "DocType"):
			frappe.throw(_("Stored Netryx Property Setter identity is invalid."), frappe.PermissionError)
		_, fieldname, prop, scope = parts
		for_doctype = scope == "DocType"
		name = _property_setter_name(doctype, fieldname or None, prop)
		if not frappe.db.exists("Property Setter", name):
			continue
		snapshot = snapshot_existing_property_setter(
			doctype,
			None if for_doctype else fieldname,
			prop,
			for_doctype=for_doctype,
		)
		if not snapshot or snapshot.get("name") != name:
			frappe.throw(
				_("Property Setter identity for '{0}.{1}' is ambiguous; refusing metadata writes.").format(
					fieldname or doctype, prop
				),
				frappe.PermissionError,
			)
		result.append(
			{
				"fieldname": None if for_doctype else fieldname,
				"property": prop,
				"value": snapshot.get("value") or "",
				"property_type": snapshot.get("property_type") or "Data",
				"for_doctype": for_doctype,
			}
		)
	return result


def _base_property_snapshot(doctype: str, spec: dict[str, Any]) -> dict[str, Any]:
	"""Read underlying app DocType JSON before any Property Setter overlay is applied."""
	base_doc = _load_doctype_json(get_form_entry(doctype))
	if spec["for_doctype"]:
		if spec["property"] == "field_order":
			value = json.dumps(base_doc.get("field_order") or [])
		else:
			value = base_doc.get(spec["property"])
		fieldtype = "Data"
	else:
		field = next(
			(item for item in (base_doc.get("fields") or []) if item.get("fieldname") == spec["fieldname"]),
			None,
		)
		if field is None:
			frappe.throw(
				_("Base field '{0}' no longer exists on '{1}'.").format(spec["fieldname"], doctype),
				frappe.ValidationError,
			)
		value = field.get(spec["property"])
		fieldtype = _FIELDTYPE_TO_PROPERTY_TYPE.get(field.get("fieldtype"), "Data")
	if isinstance(value, bool):
		value = "1" if value else "0"
	elif value is None:
		value = ""
	elif isinstance(value, (list, dict)):
		value = json.dumps(value)
	else:
		value = str(value)
	return {"value": value, "property_type": spec.get("property_type") or fieldtype}


def _normalize_metadata_value(value: Any, property_type: str) -> Any:
	if property_type in ("Float", "Currency"):
		return flt(value or 0)
	if property_type == "Int":
		return int(value or 0)
	if property_type == "Check":
		return bool(int(value or 0))
	if value is None:
		return ""
	return str(value)


def _same_metadata_value(actual: Any, expected: Any, property_type: str) -> bool:
	try:
		return _normalize_metadata_value(actual, property_type) == _normalize_metadata_value(expected, property_type)
	except (TypeError, ValueError):
		return False


def _desired_property_setters(
	doctype: str,
	entry,
	base_map: dict[str, dict[str, Any]],
	validated: dict[str, Any],
	form_field_order: list[str] | None,
) -> list[dict[str, Any]]:
	"""Build allowlisted Property Setter specs from validated M1 overrides."""
	specs: list[dict[str, Any]] = []
	for ov in validated["overrides"]:
		fname = ov["fieldname"]
		base = base_map[fname]
		if "label" in ov:
			specs.append(
				{"fieldname": fname, "property": "label", "value": str(ov["label"]), "property_type": "Data", "for_doctype": False}
			)
		if "hidden" in ov:
			specs.append(
				{"fieldname": fname, "property": "hidden", "value": "1" if ov["hidden"] else "0", "property_type": "Check", "for_doctype": False}
			)
		if "reqd" in ov:
			specs.append(
				{"fieldname": fname, "property": "reqd", "value": "1" if ov["reqd"] else "0", "property_type": "Check", "for_doctype": False}
			)
		if "read_only" in ov:
			specs.append(
				{"fieldname": fname, "property": "read_only", "value": "1" if ov["read_only"] else "0", "property_type": "Check", "for_doctype": False}
			)
		if "default" in ov and ov["default"] is not None:
			ptype = _FIELDTYPE_TO_PROPERTY_TYPE.get(base["fieldtype"], "Data")
			specs.append(
				{"fieldname": fname, "property": "default", "value": _serialize_default(ov["default"]), "property_type": ptype, "for_doctype": False}
			)
		if "help_text" in ov:
			specs.append(
				{"fieldname": fname, "property": "description", "value": str(ov["help_text"]), "property_type": "Small Text", "for_doctype": False}
			)
		if "extra_options" in ov and ov["extra_options"] and fname in entry.extensible_select_fields:
			base_opts = list(base.get("select_options") or [])
			for opt in ov["extra_options"]:
				if opt not in base_opts:
					base_opts.append(opt)
			specs.append(
				{"fieldname": fname, "property": "options", "value": "\n".join(base_opts), "property_type": "Text", "for_doctype": False}
			)

	if form_field_order:
		specs.append(
			{
				"fieldname": None,
				"property": "field_order",
				"value": json.dumps(form_field_order),
				"property_type": "Data",
				"for_doctype": True,
			}
		)
	return specs


def _capture_metadata_state(
	doctype: str,
	target_custom_fieldnames: set[str],
	setter_specs: list[dict[str, Any]],
) -> dict[str, Any]:
	cf_states: dict[str, dict[str, Any] | None] = {
		fname: _snapshot_custom_field(doctype, fname) for fname in sorted(target_custom_fieldnames)
	}
	ps_states: list[dict[str, Any]] = []
	meta = frappe.get_meta(doctype, cached=False)
	fields_by_name = {field.fieldname: field for field in meta.fields if field.fieldname}
	field_metadata: dict[str, dict[str, Any]] = {}
	for spec in setter_specs:
		snap = snapshot_existing_property_setter(
			doctype,
			spec["fieldname"],
			spec["property"],
			for_doctype=spec["for_doctype"],
			property_type=spec["property_type"],
		)
		ps_states.append({"spec": spec, "existing": snap})
		if not spec["for_doctype"] and spec["fieldname"] in fields_by_name:
			field = fields_by_name[spec["fieldname"]]
			field_metadata.setdefault(spec["fieldname"], {})[spec["property"]] = field.get(spec["property"])
	return {
		"custom_fields": cf_states,
		"property_setters": ps_states,
		"field_metadata": field_metadata,
		"field_order": [field.fieldname for field in meta.fields if field.fieldname],
	}


def _apply_metadata_changes(
	doctype: str,
	validated: dict[str, Any],
	deactivated_custom_keys: set[str],
	setter_specs: list[dict[str, Any]],
	removed_setter_specs: list[dict[str, Any]],
	insert_after_map: dict[str, str],
	managed_setter_names: set[str],
	applied_cfs: list[str],
	applied_setters: list[str],
) -> None:
	"""Apply metadata while recording each completed write in caller-owned collections."""

	for cf in validated["custom_fields"]:
		fkey = cf["field_key"]
		options_str = _format_options_text(cf.get("options"))
		default_str = _serialize_default(cf.get("default"))
		insert_after = insert_after_map.get(fkey) or ""
		existing_name = frappe.db.get_value("Custom Field", {"dt": doctype, "fieldname": fkey}, "name")

		if existing_name:
			doc = frappe.get_doc("Custom Field", existing_name)
			doc.label = cf["label"]
			doc.options = options_str
			doc.default = default_str
			doc.reqd = 1 if cf.get("reqd") else 0
			doc.read_only = 1 if cf.get("read_only") else 0
			doc.hidden = 1 if cf.get("hidden") else 0
			doc.description = cf.get("help_text") or ""
			if insert_after:
				doc.insert_after = insert_after
			doc.save(ignore_permissions=True)
			applied_cfs.append(doc.name)
		else:
			payload: dict[str, Any] = {
				"doctype": "Custom Field",
				"dt": doctype,
				"fieldname": fkey,
				"fieldtype": cf["fieldtype"],
				"label": cf["label"],
				"options": options_str,
				"default": default_str,
				"reqd": 1 if cf.get("reqd") else 0,
				"read_only": 1 if cf.get("read_only") else 0,
				"hidden": 1 if cf.get("hidden") else 0,
				"description": cf.get("help_text") or "",
				"insert_after": insert_after or "append",
			}
			doc = frappe.get_doc(payload).insert(ignore_permissions=True)
			applied_cfs.append(doc.name)

	# Hide/deactivate removed custom fields — NEVER delete Custom Field or SQL column.
	for old_key in sorted(deactivated_custom_keys):
		existing_name = frappe.db.get_value("Custom Field", {"dt": doctype, "fieldname": old_key}, "name")
		if existing_name:
			doc = frappe.get_doc("Custom Field", existing_name)
			doc.hidden = 1
			doc.reqd = 0
			doc.save(ignore_permissions=True)
			applied_cfs.append(doc.name)

	for spec in setter_specs:
		assert_allowed_property_setter(
			doctype,
			spec["fieldname"],
			spec["property"],
			for_doctype=spec["for_doctype"],
			property_type=spec["property_type"],
		)
		setter_name = _property_setter_name(doctype, spec["fieldname"], spec["property"])
		current = snapshot_existing_property_setter(
			doctype,
			spec["fieldname"],
			spec["property"],
			for_doctype=spec["for_doctype"],
			property_type=spec["property_type"],
		)
		if current and (
			current["name"] != setter_name
			or current["name"] not in managed_setter_names
			or current.get("module") != "Netryx"
			or int(current.get("is_system_generated") or 0)
		):
			frappe.throw(
				_("Existing Property Setter '{0}' is not verified as Netryx-owned.").format(current["name"]),
				frappe.PermissionError,
			)
		if frappe.db.exists("Property Setter", setter_name) and not current:
			frappe.throw(
				_("Property Setter identity '{0}' is occupied by an unrelated record.").format(setter_name),
				frappe.PermissionError,
			)
		payload = {
			"doctype": "Property Setter",
			"name": setter_name,
			"doctype_or_field": "DocType" if spec["for_doctype"] else "DocField",
			"doc_type": doctype,
			"field_name": spec["fieldname"],
			"property": spec["property"],
			"value": spec["value"],
			"property_type": spec["property_type"],
			"is_system_generated": 0,
			"module": "Netryx",
		}
		# PropertySetter.validate() deletes matching targets on insert. Update an
		# exact, marker-verified document in place; insert only into a proven empty
		# target slot after the full conflict preflight above.
		ps_doc = frappe.get_doc("Property Setter", setter_name) if current else frappe.get_doc(payload)
		if current:
			for fieldname, value in payload.items():
				if fieldname not in ("doctype", "name"):
					ps_doc.set(fieldname, value)
			ps_doc.flags.ignore_permissions = True
			ps_doc.flags.validate_fields_for_doctype = True
			ps_doc.save()
		else:
			ps_doc.flags.ignore_permissions = True
			ps_doc.flags.validate_fields_for_doctype = True
			ps_doc.insert()
		applied_setters.append(ps_doc.name)

	for spec in removed_setter_specs:
		current = snapshot_existing_property_setter(
			doctype,
			spec["fieldname"],
			spec["property"],
			for_doctype=spec["for_doctype"],
			property_type=spec["property_type"],
		)
		if not current:
			continue
		setter_name = _property_setter_name(doctype, spec["fieldname"], spec["property"])
		if (
			current["name"] != setter_name
			or setter_name not in managed_setter_names
			or int(current.get("is_system_generated") or 0)
			or current.get("module") != "Netryx"
		):
			frappe.throw(
				_("Property Setter '{0}' ownership changed during reconciliation; refusing deletion.").format(
					current["name"]
				),
				frappe.PermissionError,
			)
		frappe.delete_doc("Property Setter", setter_name, ignore_permissions=True, force=True)
		applied_setters.append(setter_name)

	frappe.clear_cache(doctype=doctype)


def _verify_live_metadata(
	doctype: str,
	validated: dict[str, Any],
	deactivated_custom_keys: set[str],
	setter_specs: list[dict[str, Any]],
	custom_field_insert_after: dict[str, str],
	removed_setter_specs: list[dict[str, Any]],
	setter_originals: dict[str, dict[str, Any]],
) -> list[str]:
	"""Verify every supported live property, including form-level field order."""
	frappe.clear_cache(doctype=doctype)
	meta = frappe.get_meta(doctype, cached=False)
	fields_by_name = {f.fieldname: f for f in meta.fields if f.fieldname}
	mismatches: list[str] = []

	for cf in validated["custom_fields"]:
		fkey = cf["field_key"]
		fmeta = fields_by_name.get(fkey)
		if not fmeta:
			mismatches.append(f"Missing Custom Field '{fkey}' in live meta.")
			continue
		if fmeta.fieldtype != cf["fieldtype"]:
			mismatches.append(f"'{fkey}' fieldtype expected '{cf['fieldtype']}', got '{fmeta.fieldtype}'.")
		if (fmeta.label or "") != cf["label"]:
			mismatches.append(f"'{fkey}' label expected '{cf['label']}', got '{fmeta.label}'.")
		if bool(int(fmeta.reqd or 0)) != bool(cf.get("reqd")):
			mismatches.append(f"'{fkey}' reqd mismatch.")
		if bool(int(fmeta.read_only or 0)) != bool(cf.get("read_only")):
			mismatches.append(f"'{fkey}' read_only mismatch.")
		if bool(int(fmeta.hidden or 0)) != bool(cf.get("hidden")):
			mismatches.append(f"'{fkey}' hidden mismatch.")
		expected_opts = _format_options_text(cf.get("options"))
		if (fmeta.options or "") != expected_opts:
			mismatches.append(f"'{fkey}' options mismatch.")
		expected_def = _serialize_default(cf.get("default"))
		if not _same_metadata_value(fmeta.default, expected_def, cf["fieldtype"]):
			mismatches.append(f"'{fkey}' default mismatch.")
		expected_description = cf.get("help_text") or ""
		if (fmeta.description or "") != expected_description:
			mismatches.append(f"'{fkey}' description mismatch.")
		expected_insert_after = custom_field_insert_after.get(fkey)
		if expected_insert_after is not None and (fmeta.insert_after or "") != expected_insert_after:
			mismatches.append(f"'{fkey}' insert_after mismatch.")

	for old_key in sorted(deactivated_custom_keys):
		fmeta = fields_by_name.get(old_key)
		if fmeta and (not int(fmeta.hidden or 0) or int(fmeta.reqd or 0)):
			mismatches.append(f"Deactivated Custom Field '{old_key}' is not hidden/optional.")

	for spec in setter_specs:
		prop = spec["property"]
		setter = snapshot_existing_property_setter(
			doctype,
			spec["fieldname"],
			prop,
			for_doctype=spec["for_doctype"],
			property_type=spec["property_type"],
		)
		if not setter or setter.get("name") != _property_setter_name(doctype, spec["fieldname"], prop):
			mismatches.append(f"Property Setter for '{spec['fieldname'] or doctype}.{prop}' is missing or has the wrong identity.")
		elif setter.get("module") != "Netryx" or int(setter.get("is_system_generated") or 0):
			mismatches.append(f"Property Setter for '{spec['fieldname'] or doctype}.{prop}' lacks the Netryx ownership marker.")
		if spec["for_doctype"]:
			if prop == "field_order":
				expected = json.loads(spec["value"])
				actual = [field.fieldname for field in meta.fields if field.fieldname]
				if actual != expected:
					mismatches.append("Form-level field_order does not match the requested order.")
			else:
				actual = getattr(meta, prop, None)
				if not _same_metadata_value(actual, spec["value"], spec["property_type"]):
					mismatches.append(f"Form-level '{prop}' mismatch.")
			continue
		fmeta = fields_by_name.get(spec["fieldname"])
		if not fmeta:
			mismatches.append(f"Missing target field '{spec['fieldname']}' in live meta.")
			continue
		actual = getattr(fmeta, prop, None)
		if not _same_metadata_value(actual, spec["value"], spec["property_type"]):
			mismatches.append(f"'{spec['fieldname']}.{prop}' mismatch.")

	for spec in removed_setter_specs:
		prop = spec["property"]
		key = _setter_target_key(doctype, spec["fieldname"], prop, for_doctype=spec["for_doctype"])
		current = snapshot_existing_property_setter(
			doctype,
			spec["fieldname"],
			prop,
			for_doctype=spec["for_doctype"],
			property_type=spec["property_type"],
		)
		if current:
			mismatches.append(f"Removed Property Setter '{current['name']}' is still present.")
			continue
		original = setter_originals.get(key) or {}
		base = original.get("base") or _base_property_snapshot(doctype, spec)
		if spec["for_doctype"]:
			if prop == "field_order":
				actual = [field.fieldname for field in meta.fields if field.fieldname]
			else:
				actual = getattr(meta, prop, None)
		else:
			field = fields_by_name.get(spec["fieldname"])
			actual = field.get(prop) if field else None
		if not _same_metadata_value(actual, base.get("value"), base.get("property_type") or spec["property_type"]):
			mismatches.append(f"Removed Property Setter '{spec['fieldname'] or doctype}.{prop}' did not restore its original value.")

	return mismatches


def _recover_metadata_from_snapshot(doctype: str, pre_state: dict[str, Any], created_setter_names: list[str]) -> list[str]:
	"""Compensating recovery using exact snapshots; never deletes Custom Fields/columns."""
	errors: list[str] = []

	# Restore Custom Fields (newly created ones are hidden/deactivated, never dropped).
	for fkey, snap in (pre_state.get("custom_fields") or {}).items():
		try:
			existing_name = frappe.db.get_value("Custom Field", {"dt": doctype, "fieldname": fkey}, "name")
			if not existing_name:
				continue
			doc = frappe.get_doc("Custom Field", existing_name)
			if snap is None:
				doc.hidden = 1
				doc.reqd = 0
				doc.save(ignore_permissions=True)
			else:
				for fieldname in (
					"fieldtype",
					"label",
					"options",
					"default",
					"reqd",
					"read_only",
					"hidden",
					"description",
					"insert_after",
				):
					doc.set(fieldname, snap.get(fieldname))
				doc.save(ignore_permissions=True)
		except Exception as exc:
			errors.append(f"Custom Field '{fkey}' recovery failed: {exc}")

	# Restore exact Property Setter documents; never let an insert delete an unrelated row.
	for item in pre_state.get("property_setters") or []:
		spec = item["spec"]
		prev = item["existing"]
		try:
			current = snapshot_existing_property_setter(
				doctype,
				spec["fieldname"],
				spec["property"],
				for_doctype=spec["for_doctype"],
				property_type=spec["property_type"],
			)
			if prev is None:
				if current:
					expected_name = _property_setter_name(doctype, spec["fieldname"], spec["property"])
					if (
						current["name"] != expected_name
						or current.get("module") != "Netryx"
						or int(current.get("is_system_generated") or 0)
					):
						raise frappe.PermissionError(
							f"Property Setter '{current['name']}' is not verified as Netryx-owned during recovery."
						)
					frappe.delete_doc("Property Setter", current["name"], ignore_permissions=True, force=True)
				elif _property_setter_name(doctype, spec["fieldname"], spec["property"]) in created_setter_names:
					# The setter may have been deleted as part of reconciliation; there is nothing to remove.
					pass
				continue

			expected_name = prev.get("name") or _property_setter_name(doctype, spec["fieldname"], spec["property"])
			if current and current.get("name") != expected_name:
				raise frappe.PermissionError("Property Setter identity changed during recovery.")
			if current and (
				current.get("module") != "Netryx"
				or int(current.get("is_system_generated") or 0)
			):
				raise frappe.PermissionError("Property Setter ownership changed during recovery.")
			if current:
				doc = frappe.get_doc("Property Setter", current["name"])
				for fieldname, value in prev.items():
					if fieldname not in ("doctype", "name", "creation", "owner", "modified", "modified_by", "docstatus", "idx"):
						doc.set(fieldname, value)
				doc.flags.ignore_permissions = True
				doc.flags.validate_fields_for_doctype = True
				doc.save()
				for fieldname in ("creation", "owner", "modified", "modified_by", "docstatus", "idx"):
					if prev.get(fieldname) is not None:
						frappe.db.set_value("Property Setter", doc.name, fieldname, prev[fieldname], update_modified=False)
			else:
				conflicts = frappe.get_all(
					"Property Setter",
					filters={"doc_type": doctype, "property": spec["property"], "field_name": spec["fieldname"]},
					fields=["name", "doctype_or_field", "row_name"],
				)
				if conflicts:
					raise frappe.PermissionError("An unrelated Property Setter appeared during recovery.")
				payload = {
					fieldname: value
					for fieldname, value in prev.items()
					if fieldname not in ("doctype", "name", "creation", "owner", "modified", "modified_by", "docstatus", "idx")
				}
				payload["doctype"] = "Property Setter"
				doc = frappe.get_doc(payload)
				doc.flags.ignore_permissions = True
				doc.flags.validate_fields_for_doctype = True
				doc.insert()
				if doc.name != expected_name:
					raise frappe.ValidationError("Property Setter recovery produced a different document identity.")
				for fieldname in ("creation", "owner", "modified", "modified_by", "docstatus", "idx"):
					if prev.get(fieldname) is not None:
						frappe.db.set_value("Property Setter", doc.name, fieldname, prev[fieldname], update_modified=False)
		except Exception as exc:
			errors.append(f"Property Setter '{spec['property']}' recovery failed: {exc}")

	frappe.clear_cache(doctype=doctype)
	return errors


def _verify_recovered_state(doctype: str, pre_state: dict[str, Any]) -> list[str]:
	frappe.clear_cache(doctype=doctype)
	meta = frappe.get_meta(doctype, cached=False)
	fields_by_name = {f.fieldname: f for f in meta.fields if f.fieldname}
	mismatches: list[str] = []

	for fkey, snap in (pre_state.get("custom_fields") or {}).items():
		fmeta = fields_by_name.get(fkey)
		if snap is None:
			if fmeta and (not int(fmeta.hidden or 0) or int(fmeta.reqd or 0)):
				mismatches.append(f"New Custom Field '{fkey}' was not deactivated during recovery.")
		elif not fmeta:
			mismatches.append(f"Previously existing Custom Field '{fkey}' is missing after recovery.")
		else:
			for prop in ("fieldtype", "label", "hidden", "reqd", "read_only", "options", "default", "description", "insert_after"):
				actual = fmeta.get(prop)
				prop_type = snap["fieldtype"] if prop == "default" else ("Check" if prop in ("hidden", "reqd", "read_only") else "Data")
				if not _same_metadata_value(actual, snap.get(prop), prop_type):
					mismatches.append(f"Custom Field '{fkey}' property '{prop}' was not restored.")

	for item in pre_state.get("property_setters") or []:
		spec = item["spec"]
		prev = item["existing"]
		cur = snapshot_existing_property_setter(
			doctype,
			spec["fieldname"],
			spec["property"],
			for_doctype=spec["for_doctype"],
			property_type=spec["property_type"],
		)
		if prev is None and cur is not None:
			mismatches.append(f"Property Setter '{spec['fieldname'] or doctype}.{spec['property']}' still present after recovery.")
		elif prev is not None and cur is None:
			mismatches.append(f"Property Setter '{spec['fieldname'] or doctype}.{spec['property']}' is missing after recovery.")
		elif prev is not None:
			for prop in ("name", "doc_type", "doctype_or_field", "field_name", "row_name", "property", "property_type", "value", "default_value", "module", "owner", "is_system_generated", "creation", "modified", "modified_by"):
				if str(cur.get(prop) or "") != str(prev.get(prop) or ""):
					mismatches.append(f"Property Setter '{prev.get('name')}' property '{prop}' was not restored.")

	for fieldname, properties in (pre_state.get("field_metadata") or {}).items():
		fmeta = fields_by_name.get(fieldname)
		if not fmeta:
			mismatches.append(f"Field '{fieldname}' disappeared during recovery.")
			continue
		for prop, expected in properties.items():
			field_type = fmeta.fieldtype if prop == "default" else ("Check" if prop in ("hidden", "reqd", "read_only") else "Data")
			if not _same_metadata_value(fmeta.get(prop), expected, field_type):
				mismatches.append(f"Field '{fieldname}.{prop}' metadata was not restored.")

	retained_new_cfs = {
		fkey
		for fkey, snap in (pre_state.get("custom_fields") or {}).items()
		if snap is None
	}
	actual_field_order = [
		field.fieldname
		for field in meta.fields
		if field.fieldname and field.fieldname not in retained_new_cfs
	]
	if actual_field_order != (pre_state.get("field_order") or []):
		mismatches.append("Form-level field_order was not restored.")

	return mismatches


def _validate_restore_version_owner(target_doc, doctype: str, parent_reference: str | None) -> None:
	"""Validate both immutable version ownership links before using its snapshot."""
	if target_doc.reference_doctype != doctype:
		frappe.throw(
			_("The selected customization version does not belong to this form."),
			frappe.PermissionError,
		)
	if not target_doc.form_customization or parent_reference != doctype:
		frappe.throw(
			_("The selected customization version has an invalid form ownership reference."),
			frappe.PermissionError,
		)
	if target_doc.status not in ("Active", "Superseded", "Restored"):
		frappe.throw(
			_("Version {0} has status '{1}' and cannot be restored.").format(
				target_doc.version_number, target_doc.status
			),
			frappe.ValidationError,
		)


def _parse_restore_snapshot(target_doc, doctype: str) -> dict[str, Any]:
	"""Decode and validate the stored snapshot envelope before constructing a write payload."""
	try:
		snap = json.loads(target_doc.new_snapshot)
	except (TypeError, ValueError):
		frappe.throw(
			_("The selected customization version contains an invalid snapshot."),
			CustomizationPersistenceError,
		)
	if not isinstance(snap, dict) or snap.get("doctype") not in (None, doctype):
		frappe.throw(
			_("The selected customization version contains data for another form."),
			frappe.PermissionError,
		)
	for key in ("tabs", "sections", "overrides", "custom_fields"):
		if key in snap and not isinstance(snap[key], list):
			frappe.throw(
				_("The selected customization version contains an invalid snapshot."),
				CustomizationPersistenceError,
			)
	if "layout" in snap and not isinstance(snap["layout"], dict):
		frappe.throw(
			_("The selected customization version contains an invalid snapshot."),
			CustomizationPersistenceError,
		)
	return snap


# --- Public Persistence Service Functions ------------------------------------


def save_form_customization(
	payload: dict[str, Any],
	*,
	expected_version: int,
	change_summary: str,
	layout: dict[str, Any] | None = None,
	_target_status: str = "Active",
) -> dict[str, Any]:
	"""Validate, lock, version, apply, verify, and persist a tenant form customization.

	Returns a structured result dict (``ok``, ``status``, ``version``, ``version_name``, ...).
	Never reports ``ok=True`` when metadata verification fails.
	"""
	admin_ctx = require_customization_admin()
	require_active_entitlement(admin_ctx, action="save form customizations")
	_reject_spoofed_caller_keys(payload)

	if not isinstance(payload, dict):
		frappe.throw(_("Customization payload must be an object."), frappe.ValidationError)
	if isinstance(expected_version, bool) or not isinstance(expected_version, int) or expected_version < 0:
		frappe.throw(_("expected_version must be a non-negative integer."), frappe.ValidationError)
	clean_summary = _check_plain_text(change_summary or "", "change_summary", 500)
	if not clean_summary:
		frappe.throw(_("change_summary is required."), frappe.ValidationError)

	clean_layout = layout if layout is not None else {}
	if not isinstance(clean_layout, dict):
		frappe.throw(_("layout must be an object."), frappe.ValidationError)
	bad_layout_keys = set(clean_layout.keys()) - ALLOWED_LAYOUT_JSON_KEYS
	if bad_layout_keys:
		frappe.throw(
			_("Unexpected key(s) in layout: {0}").format(", ".join(sorted(str(k) for k in bad_layout_keys))),
			frappe.ValidationError,
		)

	# Separate optional insert_after placement hints before strict M1 validation.
	m1_payload, insert_after_map = _extract_insert_after_and_strip(payload)
	entry = get_form_entry(m1_payload.get("doctype"))
	if not (frappe.db.table_exists(FORM_CFG_DOCTYPE) and frappe.db.table_exists(VERSION_DOCTYPE)):
		frappe.throw(
			_("Customization storage is not installed on this site."),
			frappe.ValidationError,
		)
	validated = validate_customization_payload(m1_payload)
	base_map = get_base_field_map(entry.doctype)
	form_field_order = clean_layout.get("field_order")
	if form_field_order is not None:
		if (
			not isinstance(form_field_order, list)
			or any(not isinstance(name, str) or not name.strip() for name in form_field_order)
			or len(form_field_order) != len(set(form_field_order))
		):
			frappe.throw(_("layout.field_order must be a list of unique field names."), frappe.ValidationError)

	# Lock per DocType (site-scoped Redis lock with bounded timeout).
	with _acquire_doctype_lock(entry.doctype):
		_assert_not_recovery_required(entry.doctype)
		# Re-read authoritative state & check optimistic expected_version inside lock.
		cfg_exists = bool(frappe.db.exists(FORM_CFG_DOCTYPE, entry.doctype))
		cfg_doc = frappe.get_doc(FORM_CFG_DOCTYPE, entry.doctype) if cfg_exists else None
		prev_active_version = _get_latest_active_version_doc(entry.doctype)
		current_version = int(prev_active_version.version_number) if prev_active_version else 0
		if expected_version != current_version:
			frappe.throw(
				_(
					"Stale customization version for '{0}': expected {1}, current is {2}."
				).format(entry.doctype, expected_version, current_version),
				VersionConflictError,
			)

		prev_managed_cfs, prev_managed_setter_keys = _extract_managed_names(prev_active_version)
		prev_setter_originals = _extract_setter_originals(prev_active_version)
		prev_managed_setter_names = _resolve_managed_setter_names(
			entry.doctype, prev_managed_setter_keys, prev_active_version
		)
		prev_config_dict = _doc_to_config_dict(cfg_doc) if cfg_doc else {}

		existing_rows = prev_config_dict.get("field_customizations") or []
		new_active_custom_keys = {cf["field_key"] for cf in validated["custom_fields"]}
		old_custom_keys = {r["fieldname"] for r in existing_rows if int(r.get("is_custom_field") or 0)}
		deactivated_custom_keys = old_custom_keys - new_active_custom_keys

		# Build Property Setter specs and check ALL conflicts BEFORE any metadata write.
		if form_field_order is not None:
			meta_fieldnames = [field.fieldname for field in frappe.get_meta(entry.doctype, cached=False).fields if field.fieldname]
			all_expected_fields = set(meta_fieldnames) | new_active_custom_keys
			if set(form_field_order) != all_expected_fields:
				frappe.throw(
					_("layout.field_order must contain every live field exactly once."),
					frappe.ValidationError,
				)

		setter_specs = _desired_property_setters(
			entry.doctype, entry, base_map, validated, form_field_order
		)
		new_setter_keys = {
			_setter_target_key(
				entry.doctype,
				spec["fieldname"],
				spec["property"],
				for_doctype=spec["for_doctype"],
			)
			for spec in setter_specs
		}
		removed_setter_keys = prev_managed_setter_keys - new_setter_keys
		removed_setter_specs = _property_setter_specs_from_keys(entry.doctype, removed_setter_keys)
		for spec in setter_specs:
			check_property_setter_conflict(
				entry.doctype,
				spec["fieldname"],
				spec["property"],
				for_doctype=spec["for_doctype"],
				property_type=spec["property_type"],
				managed_setter_names=prev_managed_setter_names,
			)

		planned_setter_keys = new_setter_keys
		planned_cf_keys = prev_managed_cfs | new_active_custom_keys
		setter_originals: dict[str, dict[str, Any]] = {}
		reconciliation_originals = dict(prev_setter_originals)
		for spec in setter_specs:
			key = _setter_target_key(
				entry.doctype, spec["fieldname"], spec["property"], for_doctype=spec["for_doctype"]
			)
			if key in prev_setter_originals:
				setter_originals[key] = prev_setter_originals[key]
			else:
				setter_originals[key] = {
					"original_setter": None,
					"base": _base_property_snapshot(entry.doctype, spec),
					"identity": _property_setter_name(entry.doctype, spec["fieldname"], spec["property"]),
				}
			reconciliation_originals[key] = setter_originals[key]
		for spec in removed_setter_specs:
			key = _setter_target_key(
				entry.doctype, spec["fieldname"], spec["property"], for_doctype=spec["for_doctype"]
			)
			if key not in reconciliation_originals:
				reconciliation_originals[key] = {
					"original_setter": None,
					"base": _base_property_snapshot(entry.doctype, spec),
					"identity": _property_setter_name(entry.doctype, spec["fieldname"], spec["property"]),
				}

		# Capture complete pre-apply metadata snapshot.
		pre_state = _capture_metadata_state(
			entry.doctype,
			new_active_custom_keys | old_custom_keys,
			setter_specs + removed_setter_specs,
		)

		# Build & validate parent config rows (never uses ignore_validate).
		merged_rows = _validated_payload_to_rows(validated, existing_rows=existing_rows)
		live_field_order = list(pre_state.get("field_order") or [])
		for r in merged_rows:
			if r["fieldname"] in insert_after_map and r["is_active"]:
				r["insert_after"] = insert_after_map[r["fieldname"]]
		for r in merged_rows:
			if int(r.get("is_custom_field") or 0) and int(r.get("is_active", 1)):
				fkey = r["fieldname"]
				raw_target = r.get("insert_after") or ""
				if not raw_target:
					existing_cf = (pre_state.get("custom_fields") or {}).get(fkey)
					old_row = next((old for old in existing_rows if old.get("fieldname") == fkey), None)
					raw_target = (existing_cf or {}).get("insert_after") or (old_row or {}).get("insert_after") or "append"
				if raw_target == "append":
					# Frappe 16 resolves insert_after="append" to the last existing fieldname.
					candidates = [name for name in live_field_order if name != fkey]
					raw_target = candidates[-1] if candidates else ""
				r["insert_after"] = raw_target
				if raw_target:
					insert_after_map[fkey] = raw_target
				if fkey not in live_field_order:
					live_field_order.append(fkey)

		next_version = _get_next_version_number(entry.doctype)
		if not cfg_doc:
			cfg_doc = frappe.get_doc(
				{
					"doctype": FORM_CFG_DOCTYPE,
					"reference_doctype": entry.doctype,
					"version": next_version,
					"configuration_status": "Disabled",
					"enabled": 0,
					"tabs_json": json.dumps(validated["tabs"], sort_keys=True),
					"sections_json": json.dumps(validated["sections"], sort_keys=True),
					"layout_json": json.dumps(clean_layout, sort_keys=True),
					"field_customizations": merged_rows,
				}
			).insert(ignore_permissions=True)
		else:
			# Validate proposed config via M2.1 controller before applying metadata.
			probe_doc = frappe.get_doc(FORM_CFG_DOCTYPE, entry.doctype)
			probe_doc.tabs_json = json.dumps(validated["tabs"], sort_keys=True)
			probe_doc.sections_json = json.dumps(validated["sections"], sort_keys=True)
			probe_doc.layout_json = json.dumps(clean_layout, sort_keys=True)
			probe_doc.set("field_customizations", merged_rows)
			probe_doc.validate()

		new_snapshot = {
			"doctype": entry.doctype,
			"version": next_version,
			"tabs": validated["tabs"],
			"sections": validated["sections"],
			"layout": clean_layout,
			"overrides": validated["overrides"],
			"custom_fields": validated["custom_fields"],
			"field_customizations": merged_rows,
			"_managed": {
				"custom_fields": sorted(planned_cf_keys),
				"property_setter_keys": sorted(planned_setter_keys),
				"setter_originals": setter_originals,
				"setter_markers": {
					_setter_target_key(
						entry.doctype,
						spec["fieldname"],
						spec["property"],
						for_doctype=spec["for_doctype"],
					): {
						"name": _property_setter_name(entry.doctype, spec["fieldname"], spec["property"]),
						"module": "Netryx",
					}
					for spec in setter_specs
				},
			},
		}

		# Create version strictly as Pending first (audit fields enforced server-side).
		version_doc = frappe.get_doc(
			{
				"doctype": VERSION_DOCTYPE,
				"reference_doctype": entry.doctype,
				"form_customization": cfg_doc.name,
				"version_number": next_version,
				"status": "Pending",
				"previous_snapshot": json.dumps(prev_config_dict, sort_keys=True),
				"new_snapshot": json.dumps(new_snapshot, sort_keys=True),
				"change_summary": clean_summary,
			}
		).insert(ignore_permissions=True)

		applied_cfs: list[str] = []
		applied_setters: list[str] = []
		custom_field_insert_after = {
			r["fieldname"]: r.get("insert_after") or ""
			for r in merged_rows
			if int(r.get("is_custom_field") or 0) and int(r.get("is_active", 1))
		}
		try:
			_apply_metadata_changes(
				entry.doctype,
				validated,
				deactivated_custom_keys,
				setter_specs,
				removed_setter_specs,
				insert_after_map,
				prev_managed_setter_names,
				applied_cfs,
				applied_setters,
			)
			mismatches = _verify_live_metadata(
				entry.doctype,
				validated,
				deactivated_custom_keys,
				setter_specs,
				custom_field_insert_after,
				removed_setter_specs,
				reconciliation_originals,
			)
			if mismatches:
				raise CustomizationPersistenceError(
					_("Metadata verification failed: {0}").format("; ".join(mismatches))
				)
		except Exception as apply_exc:
			recovery_errors = _recover_metadata_from_snapshot(entry.doctype, pre_state, applied_setters)
			recovery_mismatches = _verify_recovered_state(entry.doctype, pre_state)
			all_rec_errors = recovery_errors + recovery_mismatches

			if all_rec_errors:
				version_doc.reload()
				version_doc.status = "RECOVERY_REQUIRED"
				version_doc.save(ignore_permissions=True)
				cfg_doc = frappe.get_doc(FORM_CFG_DOCTYPE, entry.doctype)
				cfg_doc.configuration_status = "Disabled"
				cfg_doc.enabled = 0
				cfg_doc.save(ignore_permissions=True)
				frappe.log_error(
					f"Apply error: {apply_exc}\nRecovery errors: {all_rec_errors}",
					f"Netryx Customization RECOVERY_REQUIRED ({entry.doctype} v{next_version})",
				)
				frappe.db.commit()
				return {
					"ok": False,
					"doctype": entry.doctype,
					"status": "RECOVERY_REQUIRED",
					"recovered": False,
					"version": current_version,
					"version_name": version_doc.name,
					"error": _("Metadata application failed and automatic recovery requires manual review."),
				}

			version_doc.reload()
			version_doc.status = "Failed"
			version_doc.save(ignore_permissions=True)
			frappe.log_error(
				f"Apply error (recovered cleanly): {apply_exc}",
				f"Netryx Customization Failed ({entry.doctype} v{next_version})",
			)
			frappe.db.commit()
			return {
				"ok": False,
				"doctype": entry.doctype,
				"status": "Failed",
				"recovered": True,
				"version": current_version,
				"version_name": version_doc.name,
				"error": _("Metadata application failed; previous state was restored."),
			}

		# Verification passed: supersede prior active version, activate new version & parent config.
		if prev_active_version:
			prev_active_version.reload()
			prev_active_version.status = "Superseded"
			prev_active_version.save(ignore_permissions=True)

		version_doc.reload()
		version_doc.status = "Restored" if _target_status == "Restored" else "Active"
		version_doc.save(ignore_permissions=True)

		cfg_doc = frappe.get_doc(FORM_CFG_DOCTYPE, entry.doctype)
		cfg_doc.version = next_version
		cfg_doc.configuration_status = "Active"
		cfg_doc.enabled = 1
		cfg_doc.tabs_json = json.dumps(validated["tabs"], sort_keys=True)
		cfg_doc.sections_json = json.dumps(validated["sections"], sort_keys=True)
		cfg_doc.layout_json = json.dumps(clean_layout, sort_keys=True)
		cfg_doc.set("field_customizations", merged_rows)
		cfg_doc.save(ignore_permissions=True)

		frappe.clear_cache(doctype=entry.doctype)
		frappe.db.commit()

		return {
			"ok": True,
			"doctype": entry.doctype,
			"status": version_doc.status,
			"version": next_version,
			"version_name": version_doc.name,
			"managed_custom_fields": sorted(planned_cf_keys),
			"managed_property_setters": sorted(set(applied_setters)),
			"effective_schema": validated["effective_schema"],
			"removal_policy": CUSTOM_FIELD_REMOVAL_POLICY,
		}


def restore_customization_version(
	doctype: str,
	version_number: int,
	*,
	expected_version: int,
	change_summary: str | None = None,
) -> dict[str, Any]:
	"""Restore a previous valid customization snapshot strictly as a new monotonic version."""
	admin_ctx = require_customization_admin()
	require_active_entitlement(admin_ctx, action="restore form customization versions")
	entry = get_form_entry(doctype)
	if not (frappe.db.table_exists(FORM_CFG_DOCTYPE) and frappe.db.table_exists(VERSION_DOCTYPE)):
		frappe.throw(
			_("Customization storage is not installed on this site."),
			frappe.ValidationError,
		)
	_assert_not_recovery_required(entry.doctype)
	if isinstance(version_number, bool) or not isinstance(version_number, int) or version_number < 1:
		frappe.throw(_("version_number must be a positive integer."), frappe.ValidationError)

	target_name = frappe.db.get_value(
		VERSION_DOCTYPE,
		{"reference_doctype": entry.doctype, "version_number": version_number},
		"name",
	)
	if not target_name:
		frappe.throw(
			_("Version {0} not found for '{1}'.").format(version_number, entry.doctype),
			frappe.DoesNotExistError,
		)
	target_doc = frappe.get_doc(VERSION_DOCTYPE, target_name)
	parent_reference = None
	if target_doc.form_customization:
		parent_reference = frappe.db.get_value(
			FORM_CFG_DOCTYPE,
			target_doc.form_customization,
			"reference_doctype",
		)
	_validate_restore_version_owner(target_doc, entry.doctype, parent_reference)
	snap = _parse_restore_snapshot(target_doc, entry.doctype)
	restore_payload = {
		"doctype": entry.doctype,
		"tabs": snap.get("tabs") or [],
		"sections": snap.get("sections") or [],
		"overrides": snap.get("overrides") or [],
		"custom_fields": snap.get("custom_fields") or [],
	}
	summary = change_summary or f"Restored customization from version {version_number}"
	return save_form_customization(
		restore_payload,
		expected_version=expected_version,
		change_summary=summary,
		layout=snap.get("layout") or {},
		_target_status="Restored",
	)
