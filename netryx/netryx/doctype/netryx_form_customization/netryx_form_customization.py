import json
import re

import frappe
from frappe import _
from frappe.model.document import Document

from netryx.customization.schema import get_base_field_map, get_form_entry
from netryx.customization.validator import (
	ALLOWED_SECTION_KEYS,
	ALLOWED_TAB_KEYS,
	FIELD_KEY_RE,
	MAX_SECTIONS_PER_FORM,
	MAX_TABS_PER_FORM,
	SECTION_TAB_KEY_RE,
	_validate_layout_items,
	validate_customization_payload,
)

INSERT_AFTER_RE = re.compile(r"\A[a-z][a-z0-9_]{1,139}\Z")
ALLOWED_LAYOUT_ROOT_KEYS = frozenset({"columns", "field_placements"})
ALLOWED_PLACEMENT_KEYS = frozenset({"column", "section_key", "tab_key", "sort_order"})


def _parse_json_value(raw: str | None, expected_type: type, label: str):
	if raw is None or raw == "":
		return expected_type()
	try:
		parsed = json.loads(raw)
	except (TypeError, ValueError):
		frappe.throw(_("{0} must be valid JSON.").format(label), frappe.ValidationError)
	if not isinstance(parsed, expected_type):
		frappe.throw(
			_("{0} must be a JSON {1}.").format(label, expected_type.__name__),
			frappe.ValidationError,
		)
	return parsed


class NetryxFormCustomization(Document):
	def validate(self) -> None:
		entry = get_form_entry(self.reference_doctype)
		base_map = get_base_field_map(entry.doctype)

		# Enforce single logical configuration per registered DocType server-side.
		existing = frappe.db.get_value(
			self.doctype,
			{"reference_doctype": entry.doctype, "name": ["!=", self.name or ""]},
			"name",
		)
		if existing:
			frappe.throw(
				_("A customization configuration already exists for '{0}' ({1}).").format(
					entry.doctype, existing
				),
				frappe.DuplicateEntryError,
			)

		if int(self.version or 0) < 1:
			frappe.throw(_("Configuration version must be at least 1."), frappe.ValidationError)

		if self.configuration_status == "Active":
			self.enabled = 1
		elif self.configuration_status == "Disabled":
			self.enabled = 0
		else:
			frappe.throw(_("Invalid configuration status."), frappe.ValidationError)

		tabs = _parse_json_value(self.tabs_json, list, "tabs_json")
		sections = _parse_json_value(self.sections_json, list, "sections_json")
		layout = _parse_json_value(self.layout_json, dict, "layout_json")

		# Validate tabs and sections with M1 strict rules.
		clean_tabs = _validate_layout_items(tabs, "tabs", MAX_TABS_PER_FORM, allowed_keys=ALLOWED_TAB_KEYS)
		valid_tab_keys = {t["key"] for t in clean_tabs}
		clean_sections = _validate_layout_items(
			sections,
			"sections",
			MAX_SECTIONS_PER_FORM,
			allowed_keys=ALLOWED_SECTION_KEYS,
			valid_tab_keys=valid_tab_keys,
		)
		valid_section_keys = {s["key"] for s in clean_sections}

		overrides = []
		custom_fields = []
		active_custom_keys: set[str] = set()
		seen_names: set[str] = set()

		for row in self.field_customizations or []:
			fname = (row.fieldname or "").strip() if isinstance(row.fieldname, str) else ""
			if not fname:
				frappe.throw(_("Each field customization row requires a fieldname."), frappe.ValidationError)
			if fname in seen_names:
				frappe.throw(
					_("Duplicate fieldname '{0}' in field customizations.").format(fname),
					frappe.ValidationError,
				)
			seen_names.add(fname)
			row.fieldname = fname

			is_custom = bool(int(row.is_custom_field or 0))
			is_active = bool(int(row.is_active if row.is_active is not None else 1))

			# Always validate fieldname format and locked-field rules, even for inactive rows.
			if is_custom:
				if not FIELD_KEY_RE.fullmatch(fname):
					frappe.throw(
						_("Invalid custom field key '{0}'. Must match ^cf_[a-z][a-z0-9_]{{1,48}}$.").format(fname),
						frappe.ValidationError,
					)
				if fname in base_map or fname in entry.locked_fields:
					frappe.throw(
						_("Custom field key '{0}' collides with a protected or base field on '{1}'.").format(
							fname, entry.doctype
						),
						frappe.PermissionError,
					)
			else:
				if not INSERT_AFTER_RE.fullmatch(fname):
					frappe.throw(
						_("Invalid base fieldname '{0}'.").format(fname),
						frappe.ValidationError,
					)
				if fname in entry.locked_fields:
					frappe.throw(
						_("Field '{0}' on '{1}' is protected and cannot be unlocked or modified.").format(
							fname, entry.doctype
						),
						frappe.PermissionError,
					)
				if fname not in base_map or fname not in entry.configurable_fields:
					frappe.throw(
						_("Field '{0}' is not a configurable base field on '{1}'.").format(fname, entry.doctype),
						frappe.ValidationError,
					)

			if int(row.display_order or 0) < 0:
				frappe.throw(_("display_order cannot be negative for '{0}'.").format(fname), frappe.ValidationError)

			if row.insert_after:
				ins = row.insert_after.strip() if isinstance(row.insert_after, str) else ""
				if not INSERT_AFTER_RE.fullmatch(ins):
					frappe.throw(
						_("Invalid insert_after identifier '{0}' on '{1}'.").format(row.insert_after, fname),
						frappe.ValidationError,
					)
				row.insert_after = ins

			if not is_active:
				continue

			if is_custom:
				active_custom_keys.add(fname)
				cf: dict = {
					"field_key": fname,
					"label": row.custom_label or "",
					"fieldtype": row.custom_fieldtype or "",
					"hidden": bool(int(row.hidden or 0)),
					"reqd": bool(int(row.mandatory or 0)),
					"read_only": bool(int(row.read_only or 0)),
					"sort_order": int(row.display_order or 0),
				}
				if row.default_value is not None and row.default_value != "":
					cf["default"] = self._coerce_default(row.default_value, row.custom_fieldtype or "")
				if row.custom_fieldtype == "Select":
					cf["options"] = [
						line.strip() for line in (row.select_options or "").splitlines() if line.strip()
					]
				elif row.custom_fieldtype == "Link":
					cf["options"] = (row.select_options or "").strip()
				if row.section_key:
					cf["section_key"] = row.section_key
				if row.tab_key:
					cf["tab_key"] = row.tab_key
				if row.help_text:
					cf["help_text"] = row.help_text
				custom_fields.append(cf)
			else:
				base_field = base_map[fname]
				ov: dict = {
					"fieldname": fname,
					"sort_order": int(row.display_order or 0),
				}
				if int(row.hidden or 0):
					# Always forward hidden=True so M1 blocks hiding base-required fields.
					ov["hidden"] = True
				if int(row.mandatory or 0):
					ov["reqd"] = True
				elif base_field["base_reqd"]:
					# Preserve base-required constraint when user only edits label/help/default.
					row.mandatory = 1
				if int(row.read_only or 0):
					ov["read_only"] = True
				elif base_field["read_only"]:
					# Preserve base read-only constraint on system read-only fields.
					row.read_only = 1
				if row.custom_label:
					ov["label"] = row.custom_label
				if row.default_value is not None and row.default_value != "":
					ov["default"] = self._coerce_default(row.default_value, base_field["fieldtype"])
				if row.select_options:
					ov["extra_options"] = [
						line.strip() for line in row.select_options.splitlines() if line.strip()
					]
				if row.section_key:
					ov["section_key"] = row.section_key
				if row.tab_key:
					ov["tab_key"] = row.tab_key
				if row.help_text:
					ov["help_text"] = row.help_text
				overrides.append(ov)

		# Validate layout_json against actual base + active custom fields (reject unknown & locked).
		self._validate_layout_metadata(
			layout,
			valid_tab_keys,
			valid_section_keys,
			entry=entry,
			base_map=base_map,
			active_custom_keys=active_custom_keys,
		)

		# M1 remains final validation authority for the full customization payload.
		validate_customization_payload(
			{
				"doctype": entry.doctype,
				"tabs": clean_tabs,
				"sections": clean_sections,
				"overrides": overrides,
				"custom_fields": custom_fields,
			}
		)

		self.tabs_json = json.dumps(clean_tabs, sort_keys=True)
		self.sections_json = json.dumps(clean_sections, sort_keys=True)
		self.layout_json = json.dumps(layout, sort_keys=True)

	def _validate_layout_metadata(
		self,
		layout: dict,
		valid_tab_keys: set[str],
		valid_section_keys: set[str],
		*,
		entry,
		base_map: dict,
		active_custom_keys: set[str],
	) -> None:
		unknown = set(layout.keys()) - ALLOWED_LAYOUT_ROOT_KEYS
		if unknown:
			frappe.throw(
				_("Unexpected key(s) in layout_json: {0}").format(", ".join(sorted(str(k) for k in unknown))),
				frappe.ValidationError,
			)
		if "columns" in layout:
			cols = layout["columns"]
			if isinstance(cols, bool) or not isinstance(cols, int) or cols not in (1, 2, 3):
				frappe.throw(_("layout_json.columns must be 1, 2, or 3."), frappe.ValidationError)
		if "field_placements" in layout:
			placements = layout["field_placements"]
			if not isinstance(placements, dict):
				frappe.throw(_("layout_json.field_placements must be a JSON object."), frappe.ValidationError)
			allowed_placement_fields = set(entry.configurable_fields) | active_custom_keys
			for fname, meta in placements.items():
				if not isinstance(fname, str) or not INSERT_AFTER_RE.fullmatch(fname):
					frappe.throw(_("Invalid fieldname '{0}' in layout_json.").format(fname), frappe.ValidationError)
				if fname in entry.locked_fields:
					frappe.throw(
						_("Locked field '{0}' on '{1}' cannot be repositioned via layout_json.").format(
							fname, entry.doctype
						),
						frappe.PermissionError,
					)
				if fname not in allowed_placement_fields or (fname not in base_map and fname not in active_custom_keys):
					frappe.throw(
						_("Unknown or non-configurable field '{0}' in layout_json for '{1}'.").format(
							fname, entry.doctype
						),
						frappe.ValidationError,
					)
				if not isinstance(meta, dict):
					frappe.throw(_("Placement entry for '{0}' must be an object.").format(fname), frappe.ValidationError)
				bad_keys = set(meta.keys()) - ALLOWED_PLACEMENT_KEYS
				if bad_keys:
					frappe.throw(
						_("Unexpected placement key(s) for '{0}': {1}").format(
							fname, ", ".join(sorted(str(k) for k in bad_keys))
						),
						frappe.ValidationError,
					)
				if "column" in meta and (
					isinstance(meta["column"], bool) or not isinstance(meta["column"], int) or meta["column"] not in (1, 2, 3)
				):
					frappe.throw(_("Placement column for '{0}' must be 1, 2, or 3.").format(fname), frappe.ValidationError)
				if "sort_order" in meta and (
					isinstance(meta["sort_order"], bool) or not isinstance(meta["sort_order"], int) or meta["sort_order"] < 0
				):
					frappe.throw(_("Placement sort_order for '{0}' must be a non-negative integer.").format(fname), frappe.ValidationError)
				if meta.get("tab_key") is not None:
					tk = meta["tab_key"]
					if not isinstance(tk, str) or not SECTION_TAB_KEY_RE.fullmatch(tk) or tk not in valid_tab_keys:
						frappe.throw(_("Unknown tab_key '{0}' in layout_json for '{1}'.").format(tk, fname), frappe.ValidationError)
				if meta.get("section_key") is not None:
					sk = meta["section_key"]
					if not isinstance(sk, str) or not SECTION_TAB_KEY_RE.fullmatch(sk) or sk not in valid_section_keys:
						frappe.throw(
							_("Unknown section_key '{0}' in layout_json for '{1}'.").format(sk, fname),
							frappe.ValidationError,
						)

	@staticmethod
	def _coerce_default(raw: str, fieldtype: str):
		if fieldtype == "Int":
			try:
				return int(raw)
			except ValueError:
				return raw
		if fieldtype in ("Float", "Currency"):
			try:
				return float(raw)
			except ValueError:
				return raw
		if fieldtype == "Check":
			if raw in ("0", "1"):
				return int(raw)
			return raw
		return raw
