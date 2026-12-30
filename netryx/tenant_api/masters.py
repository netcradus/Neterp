"""Tenant ERP Master Data APIs (Customer, Supplier, Item, Warehouse).

Permissions:
- Read endpoints: Tenant Admin, Super Admin, and Tenant Staff (read-only).
- Write endpoints: Tenant Admin (or Super Admin) only; Staff strictly blocked.
"""

import json
import re
from typing import Any

import frappe
from frappe import _
from frappe.utils import cint, flt

from netryx.customization.field_validation import build_validation_descriptor, validate_and_normalize_value
from netryx.customization.registry import ALLOWED_LINK_TARGETS, FORM_REGISTRY
from netryx.customization.schema import get_base_field_map, get_form_entry
from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.guards import (
	require_active_entitlement,
	require_doctype_permission,
	require_module_access,
	require_tenant_admin,
)

_FORM_CFG_DOCTYPE = "Netryx Form Customization"
_VERSION_DOCTYPE = "Netryx Customization Version"
_SLE_DOCTYPE = "Netryx Stock Ledger Entry"
_STOCK_TRANSFER_DOCTYPE = "Netryx Stock Transfer"
_STOCK_ADJUSTMENT_DOCTYPE = "Netryx Stock Adjustment"
_STOCK_LINE_DOCTYPE = "Netryx Stock Line"
_CUSTOM_FIELD_KEY_RE = re.compile(r"\Acf_[a-z][a-z0-9_]{1,48}\Z")
_SYSTEM_FIELDS = frozenset({"name", "owner", "creation", "modified", "modified_by", "docstatus", "idx"})
_TEXT_FIELDTYPES = frozenset({"Data", "Small Text", "Long Text", "Select", "Date", "Datetime", "Link"})

MASTER_CONFIG: dict[str, dict[str, Any]] = {
	"customer": {
		"doctype": "Netryx Customer",
		"code_field": "customer_code",
		"name_field": "customer_name",
		"list_fields": [
			"name", "customer_code", "customer_name", "status", "email", "phone",
			"credit_limit", "payment_terms_days", "tax_id", "billing_address",
			"shipping_address", "notes", "modified",
		],
		"editable_fields": (
			"customer_code", "customer_name", "status", "email", "phone",
			"credit_limit", "payment_terms_days", "tax_id", "billing_address",
			"shipping_address", "notes",
		),
		"allowed_statuses": ("Active", "On Hold", "Inactive"),
		"label": "Customer",
	},
	"supplier": {
		"doctype": "Netryx Supplier",
		"code_field": "supplier_code",
		"name_field": "supplier_name",
		"list_fields": [
			"name", "supplier_code", "supplier_name", "status", "email", "phone",
			"lead_time_days", "payment_terms_days", "tax_id", "address", "notes", "modified",
		],
		"editable_fields": (
			"supplier_code", "supplier_name", "status", "email", "phone",
			"lead_time_days", "payment_terms_days", "tax_id", "address", "notes",
		),
		"allowed_statuses": ("Active", "On Hold", "Inactive"),
		"label": "Supplier",
	},
	"item": {
		"doctype": "Netryx Item",
		"code_field": "item_code",
		"name_field": "item_name",
		"list_fields": [
			"name", "item_code", "item_name", "item_group", "uom", "status",
			"is_stock_item", "standard_buy_rate", "standard_sell_rate",
			"reorder_level", "default_warehouse", "description", "modified",
		],
		"editable_fields": (
			"item_code", "item_name", "item_group", "uom", "status",
			"is_stock_item", "standard_buy_rate", "standard_sell_rate",
			"reorder_level", "default_warehouse", "description",
		),
		"allowed_statuses": ("Active", "Inactive"),
		"label": "Item",
	},
	"warehouse": {
		"doctype": "Netryx Warehouse",
		"code_field": "warehouse_code",
		"name_field": "warehouse_name",
		"list_fields": [
			"name", "warehouse_code", "warehouse_name", "status",
			"is_default", "address", "notes", "modified",
		],
		"editable_fields": (
			"warehouse_code", "warehouse_name", "status", "is_default", "address", "notes",
		),
		"allowed_statuses": ("Active", "Inactive"),
		"label": "Warehouse",
	},
}


def _cfg(master_type: str) -> dict[str, Any]:
	key = (master_type or "").strip().lower()
	if key not in MASTER_CONFIG:
		frappe.throw(_("Invalid master type: {0}").format(master_type))
	return MASTER_CONFIG[key]


def _parse_data(data: dict | str | None) -> dict:
	if isinstance(data, str):
		try:
			parsed = json.loads(data)
		except ValueError:
			frappe.throw(_("Invalid JSON payload."))
		if not isinstance(parsed, dict):
			frappe.throw(_("Master payload must be an object."))
		return parsed
	if not isinstance(data, dict):
		frappe.throw(_("Master payload must be an object."))
	return data


def _parse_lines(raw: str | None) -> list[str]:
	if not raw or not isinstance(raw, str):
		return []
	return [line.strip() for line in raw.splitlines() if line.strip()]


def _get_active_customization_policy(doctype: str) -> dict[str, Any]:
	"""Load active tenant customization overrides and verified live custom fields.

	Returns empty policy cleanly when customization storage is missing, disabled,
	or not configured so default master behavior remains unchanged.
	"""
	empty = {"active": False, "overrides": {}, "custom_fields": []}
	if doctype not in FORM_REGISTRY:
		return empty
	if not frappe.db.table_exists(_FORM_CFG_DOCTYPE):
		return empty
	if not frappe.db.exists(_FORM_CFG_DOCTYPE, doctype):
		return empty

	cfg_doc = frappe.get_doc(_FORM_CFG_DOCTYPE, doctype)
	if not cint(cfg_doc.enabled) or cfg_doc.configuration_status != "Active":
		return empty

	entry = get_form_entry(doctype)
	base_map = get_base_field_map(doctype)
	locked_fields = entry.locked_fields | _SYSTEM_FIELDS

	live_cfs = {
		row.fieldname: row
		for row in frappe.get_all(
			"Custom Field",
			filters={"dt": doctype},
			fields=[
				"fieldname", "fieldtype", "label", "options", "default",
				"reqd", "read_only", "hidden", "description",
			],
		)
		if row.fieldname
	}

	# Read active version snapshot server-side for custom-field validation rules (Option A — zero DDL).
	snapshot_cf_map: dict[str, dict[str, Any]] = {}
	if frappe.db.table_exists(_VERSION_DOCTYPE):
		active_snap_raw = frappe.db.get_value(
			_VERSION_DOCTYPE,
			{"reference_doctype": doctype, "status": ["in", ["Active", "Restored"]]},
			"new_snapshot",
			order_by="version_number desc",
		)
		if active_snap_raw:
			try:
				parsed_snap = json.loads(active_snap_raw)
			except (TypeError, ValueError):
				parsed_snap = None
			if isinstance(parsed_snap, dict) and parsed_snap.get("doctype") in (None, doctype):
				for cf_def in parsed_snap.get("custom_fields") or []:
					if isinstance(cf_def, dict) and cf_def.get("field_key"):
						snapshot_cf_map[str(cf_def["field_key"])] = cf_def

	overrides: dict[str, dict[str, Any]] = {}
	custom_fields: list[dict[str, Any]] = []
	for row in cfg_doc.field_customizations or []:
		fname = (row.fieldname or "").strip()
		if not fname or not cint(row.is_active):
			continue
		if cint(row.is_custom_field):
			if (
				not _CUSTOM_FIELD_KEY_RE.fullmatch(fname)
				or fname in base_map
				or fname in locked_fields
			):
				continue
			live_cf = live_cfs.get(fname)
			if not live_cf or cint(live_cf.hidden):
				# Still expose non-hidden active custom fields that exist in live metadata.
				if not live_cf:
					continue
			fieldtype = live_cf.fieldtype or row.custom_fieldtype or "Data"
			if fieldtype not in entry.allowed_custom_fieldtypes:
				continue
			raw_options = live_cf.options if live_cf.options not in (None, "") else (row.select_options or "")
			if fieldtype == "Link" and raw_options and raw_options.strip() not in ALLOWED_LINK_TARGETS:
				continue
			custom_fields.append(
				{
					"fieldname": fname,
					"label": row.custom_label or live_cf.label or fname,
					"fieldtype": fieldtype,
					"reqd": bool(cint(row.mandatory) or cint(live_cf.reqd)),
					"read_only": bool(cint(row.read_only) or cint(live_cf.read_only)),
					"hidden": bool(cint(row.hidden) or cint(live_cf.hidden)),
					"default": row.default_value if row.default_value not in (None, "") else live_cf.default,
					"options": raw_options or "",
					"select_options": _parse_lines(raw_options) if fieldtype == "Select" else [],
					"help_text": row.help_text or live_cf.description or "",
					"validation": build_validation_descriptor(snapshot_cf_map.get(fname)),
				}
			)
		else:
			if fname in locked_fields or fname not in entry.configurable_fields:
				continue
			base = base_map.get(fname)
			if not base:
				continue
			extra_opts = _parse_lines(row.select_options) if base.get("is_extensible_select") else []
			merged_opts = list(base.get("select_options") or [])
			for opt in extra_opts:
				if opt not in merged_opts:
					merged_opts.append(opt)
			overrides[fname] = {
				"fieldname": fname,
				"label": row.custom_label or base["label"],
				"fieldtype": base["fieldtype"],
				"reqd": bool(base["base_reqd"] or cint(row.mandatory)),
				"read_only": bool(base["read_only"] or cint(row.read_only)),
				"hidden": False if base["base_reqd"] else bool(cint(row.hidden)),
				"default": row.default_value if row.default_value not in (None, "") else base.get("default"),
				"select_options": merged_opts,
			}

	return {"active": True, "overrides": overrides, "custom_fields": custom_fields}


def _coerce_field_value(value: Any, fieldtype: str, label: str, *, select_options: list[str] | None = None) -> Any:
	"""Coerce incoming JSON form values cleanly according to Frappe fieldtype."""
	if fieldtype == "Check":
		if isinstance(value, str):
			return 1 if value.strip().lower() in ("1", "true", "yes", "on") else 0
		return 1 if value else 0
	if value is None or (isinstance(value, str) and value.strip() == ""):
		return 0 if fieldtype in ("Int", "Float", "Currency") else ""
	if fieldtype == "Int":
		try:
			return int(float(value))
		except (TypeError, ValueError):
			frappe.throw(_("{0} must be a whole number.").format(label), frappe.ValidationError)
	if fieldtype in ("Float", "Currency"):
		try:
			return flt(value)
		except (TypeError, ValueError):
			frappe.throw(_("{0} must be a valid number.").format(label), frappe.ValidationError)
	if fieldtype in _TEXT_FIELDTYPES:
		clean = str(value).strip() if fieldtype in ("Data", "Select", "Date", "Link") else str(value)
		if fieldtype == "Select" and clean and select_options and clean not in select_options:
			frappe.throw(_("Invalid value '{0}' for {1}.").format(clean, label), frappe.ValidationError)
		if fieldtype == "Datetime" and "T" in clean:
			clean = clean.replace("T", " ")
		return clean
	return value


def _is_empty_required_value(value: Any, fieldtype: str) -> bool:
	if value is None:
		return True
	if fieldtype == "Check":
		return False
	if fieldtype in ("Int", "Float", "Currency"):
		return False
	return str(value).strip() == ""


def _master_response_fields(cfg: dict[str, Any], policy: dict[str, Any]) -> list[str]:
	fields = list(cfg["list_fields"])
	for cf in policy["custom_fields"]:
		if cf["fieldname"] not in fields:
			fields.append(cf["fieldname"])
	return fields


def _serialize_master_doc(doc, fields: list[str]) -> dict[str, Any]:
	data = {field: doc.get(field) for field in fields}
	if "modified" in data and data["modified"] is not None:
		data["modified"] = str(data["modified"])
	return data


_REGISTERED_MASTER_DOCTYPES = tuple(cfg["doctype"] for cfg in MASTER_CONFIG.values())


def _normalize_link_value(value: Any) -> str:
	if value is None:
		return ""
	return str(value).strip()


def _validate_link_references(
	doc,
	cfg: dict[str, Any],
	policy: dict[str, Any],
	*,
	prev_doc=None,
) -> None:
	"""Validate new or changed base and custom Link fields reference Active allowed masters.

	Unchanged references on existing records are skipped so unrelated edits remain
	possible even if a previously saved linked master has since been deactivated.
	"""
	doctype = cfg["doctype"]
	base_map = get_base_field_map(doctype)
	overrides = policy.get("overrides") or {}
	candidates: list[tuple[str, str, str]] = []

	for field in cfg["editable_fields"]:
		base = base_map.get(field)
		if not base or base.get("fieldtype") != "Link":
			continue
		target_dt = (base.get("options") or "").strip()
		ov = overrides.get(field)
		label = ov["label"] if ov and ov.get("label") else (base.get("label") or field)
		candidates.append((field, target_dt, label))

	for cf in policy.get("custom_fields") or []:
		if cf.get("fieldtype") != "Link":
			continue
		target_dt = (cf.get("options") or "").strip()
		candidates.append((cf["fieldname"], target_dt, cf.get("label") or cf["fieldname"]))

	for fieldname, target_dt, label in candidates:
		new_val = _normalize_link_value(doc.get(fieldname))
		if not new_val:
			continue
		if prev_doc is not None and new_val == _normalize_link_value(prev_doc.get(fieldname)):
			continue
		if target_dt not in ALLOWED_LINK_TARGETS:
			frappe.throw(
				_("Invalid link target '{0}' for {1}.").format(target_dt or "none", label),
				frappe.ValidationError,
			)
		if not frappe.db.exists(target_dt, new_val):
			frappe.throw(
				_("{0}: referenced {1} '{2}' does not exist.").format(label, target_dt, new_val),
				frappe.ValidationError,
			)
		target_status = frappe.db.get_value(target_dt, new_val, "status")
		if target_status != "Active":
			frappe.throw(
				_("{0}: referenced {1} '{2}' is {3}. Only Active records can be selected.").format(
					label, target_dt, new_val, target_status or "unavailable"
				),
				frappe.ValidationError,
			)


def _assert_can_deactivate(doctype: str, name: str) -> None:
	"""Block unsafe transitions to Inactive when active dependencies exist."""
	if doctype == "Netryx Warehouse":
		if cint(frappe.db.get_value("Netryx Warehouse", name, "is_default")):
			frappe.throw(
				_("Cannot deactivate Warehouse '{0}' because it is marked as the default warehouse.").format(name),
				frappe.ValidationError,
			)
		item_ref = frappe.db.get_value(
			"Netryx Item",
			{"default_warehouse": name, "status": "Active"},
			"name",
		)
		if item_ref:
			frappe.throw(
				_("Cannot deactivate Warehouse '{0}' because active Item '{1}' uses it as Default Warehouse.").format(
					name, item_ref
				),
				frappe.ValidationError,
			)

	if doctype in ("Netryx Item", "Netryx Warehouse") and frappe.db.table_exists(_SLE_DOCTYPE):
		sle_col = "item" if doctype == "Netryx Item" else "warehouse"
		rows = frappe.db.sql(
			f"SELECT COALESCE(SUM(qty_delta), 0) FROM `tab{_SLE_DOCTYPE}` WHERE `{sle_col}` = %s",
			(name,),
		)
		balance = flt(rows[0][0] if rows else 0.0, 6)
		if balance != 0:
			frappe.throw(
				_("Cannot deactivate {0} '{1}' because it has a non-zero stock balance ({2}).").format(
					doctype, name, balance
				),
				frappe.ValidationError,
			)

	if doctype == "Netryx Warehouse" and frappe.db.table_exists(_STOCK_TRANSFER_DOCTYPE):
		rows = frappe.db.sql(
			f"SELECT name FROM `tab{_STOCK_TRANSFER_DOCTYPE}` "
			"WHERE docstatus = 0 AND (from_warehouse = %s OR to_warehouse = %s) LIMIT 1",
			(name, name),
		)
		if rows:
			frappe.throw(
				_("Cannot deactivate Warehouse '{0}' because it is referenced by draft Stock Transfer '{1}'.").format(
					name, rows[0][0]
				),
				frappe.ValidationError,
			)

	if (
		doctype == "Netryx Item"
		and frappe.db.table_exists(_STOCK_TRANSFER_DOCTYPE)
		and frappe.db.table_exists(_STOCK_LINE_DOCTYPE)
	):
		rows = frappe.db.sql(
			f"SELECT t.name FROM `tab{_STOCK_TRANSFER_DOCTYPE}` t "
			f"INNER JOIN `tab{_STOCK_LINE_DOCTYPE}` l "
			"ON l.parent = t.name AND l.parenttype = %s AND l.parentfield = 'items' "
			"WHERE t.docstatus = 0 AND l.item = %s LIMIT 1",
			(_STOCK_TRANSFER_DOCTYPE, name),
		)
		if rows:
			frappe.throw(
				_("Cannot deactivate Item '{0}' because it is referenced by draft Stock Transfer '{1}'.").format(
					name, rows[0][0]
				),
				frappe.ValidationError,
			)

	if doctype == "Netryx Warehouse" and frappe.db.table_exists(_STOCK_ADJUSTMENT_DOCTYPE):
		rows = frappe.db.sql(
			f"SELECT name FROM `tab{_STOCK_ADJUSTMENT_DOCTYPE}` "
			"WHERE docstatus = 0 AND warehouse = %s LIMIT 1",
			(name,),
		)
		if rows:
			frappe.throw(
				_("Cannot deactivate Warehouse '{0}' because it is referenced by draft Stock Adjustment '{1}'.").format(
					name, rows[0][0]
				),
				frappe.ValidationError,
			)

	if (
		doctype == "Netryx Item"
		and frappe.db.table_exists(_STOCK_ADJUSTMENT_DOCTYPE)
		and frappe.db.table_exists(_STOCK_LINE_DOCTYPE)
	):
		rows = frappe.db.sql(
			f"SELECT t.name FROM `tab{_STOCK_ADJUSTMENT_DOCTYPE}` t "
			f"INNER JOIN `tab{_STOCK_LINE_DOCTYPE}` l "
			"ON l.parent = t.name AND l.parenttype = %s AND l.parentfield = 'items' "
			"WHERE t.docstatus = 0 AND l.item = %s LIMIT 1",
			(_STOCK_ADJUSTMENT_DOCTYPE, name),
		)
		if rows:
			frappe.throw(
				_("Cannot deactivate Item '{0}' because it is referenced by draft Stock Adjustment '{1}'.").format(
					name, rows[0][0]
				),
				frappe.ValidationError,
			)

	custom_links = frappe.get_all(
		"Custom Field",
		filters={
			"dt": ["in", list(_REGISTERED_MASTER_DOCTYPES)],
			"fieldtype": "Link",
			"options": doctype,
			"hidden": 0,
		},
		fields=["dt", "fieldname", "label"],
	)
	for cf in custom_links:
		source_dt = (cf.get("dt") or "").strip()
		cf_name = (cf.get("fieldname") or "").strip()
		if source_dt not in _REGISTERED_MASTER_DOCTYPES or not _CUSTOM_FIELD_KEY_RE.fullmatch(cf_name):
			continue
		if not frappe.db.has_column(source_dt, cf_name):
			continue
		ref_filters: dict[str, Any] = {cf_name: name, "status": "Active"}
		if source_dt == doctype:
			ref_filters["name"] = ["!=", name]
		ref_name = frappe.db.get_value(source_dt, ref_filters, "name")
		if ref_name:
			frappe.throw(
				_("Cannot deactivate {0} '{1}' because active {2} '{3}' references it via field '{4}'.").format(
					doctype, name, source_dt, ref_name, cf.get("label") or cf_name
				),
				frappe.ValidationError,
			)


def _require_master_read(master_type: str) -> dict:
	key = (master_type or "").strip().lower()
	if key == "customer":
		return require_module_access(("Masters", "Sales"), allow_sales_role=True)
	if key in ("item", "warehouse"):
		return require_module_access(("Masters", "Inventory"))
	if key == "supplier":
		return require_module_access(("Masters", "Purchasing"))
	return require_module_access("Masters")


@frappe.whitelist(methods=["GET"])
def list_masters(
	master_type: str,
	search: str | None = None,
	status: str | None = None,
	limit: int = 25,
	offset: int = 0,
) -> dict:
	"""List Customer, Supplier, Item, or Warehouse records with search and pagination."""
	ctx = _require_master_read(master_type)
	cfg = _cfg(master_type)
	doctype = cfg["doctype"]
	perms = require_doctype_permission(doctype, "read", ctx=ctx)

	clean_limit = max(1, min(int(limit or 25), 100))
	clean_offset = max(0, int(offset or 0))

	filters: dict[str, Any] = {}
	if ctx.get("role_mode") == "staff" and perms.get("if_owner"):
		filters["owner"] = ctx["user"]
	if status and status.strip():
		filters["status"] = status.strip()

	or_filters = None
	clean_search = (search or "").strip()[:100]
	if clean_search:
		escaped = clean_search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
		pat = f"%{escaped}%"
		or_filters = [
			[doctype, cfg["code_field"], "like", pat],
			[doctype, cfg["name_field"], "like", pat],
		]

	policy = _get_active_customization_policy(doctype)
	response_fields = _master_response_fields(cfg, policy)

	total = len(frappe.get_all(doctype, filters=filters, or_filters=or_filters, pluck="name"))
	rows = frappe.get_all(
		doctype,
		filters=filters,
		or_filters=or_filters,
		fields=response_fields,
		order_by="modified desc",
		limit_start=clean_offset,
		limit_page_length=clean_limit,
	)
	for row in rows:
		row["modified"] = str(row["modified"])

	return {
		"master_type": master_type,
		"rows": rows,
		"total": total,
		"permissions": perms,
		"can_edit": ctx["role_mode"] in ("admin", "super") or bool(perms.get("write") or perms.get("create")),
	}


@frappe.whitelist(methods=["GET"])
def get_master(master_type: str, name: str) -> dict:
	"""Fetch one master record by docname."""
	ctx = _require_master_read(master_type)
	cfg = _cfg(master_type)
	if not name or not frappe.db.exists(cfg["doctype"], name):
		frappe.throw(_("{0} not found.").format(cfg["label"]), frappe.DoesNotExistError)
	doc = frappe.get_doc(cfg["doctype"], name)
	require_doctype_permission(cfg["doctype"], "read", ctx=ctx, owner=doc.owner)
	policy = _get_active_customization_policy(cfg["doctype"])
	return _serialize_master_doc(doc, _master_response_fields(cfg, policy))


def _authorize_master_mutation(master_type: str, ptype: str, *, owner: str | None = None) -> dict:
	"""Allow Admin/Super always; allow Staff only on Customer with module + live DocPerm."""
	try:
		ctx = require_tenant_admin()
	except frappe.PermissionError as admin_err:
		if (master_type or "").strip().lower() != "customer":
			raise admin_err
		ctx = require_module_access(("Masters", "Sales"), allow_sales_role=True)
		require_doctype_permission("Netryx Customer", ptype, ctx=ctx, owner=owner)
	require_active_entitlement(ctx, action=f"modify {master_type} master records")
	return ctx


@frappe.whitelist(methods=["POST"])
def save_master(
	master_type: str,
	data: dict | str,
	name: str | None = None,
) -> dict:
	"""Create or update a Customer, Supplier, Item, or Warehouse record."""
	cfg = _cfg(master_type)
	doctype = cfg["doctype"]
	if name:
		ctx = _authorize_master_mutation(master_type, "write")
		if not frappe.db.exists(doctype, name):
			frappe.throw(_("{0} not found.").format(cfg["label"]), frappe.DoesNotExistError)
		doc = frappe.get_doc(doctype, name)
		if ctx.get("role_mode") == "staff":
			require_doctype_permission("Netryx Customer", "write", ctx=ctx, owner=doc.owner)
	else:
		_authorize_master_mutation(master_type, "create")
		doc = None

	payload = _parse_data(data)
	policy = _get_active_customization_policy(doctype)
	overrides = policy["overrides"]
	custom_fields = policy["custom_fields"]

	if name:
		prev_status = doc.get("status")
		tracked_fields = set(cfg["editable_fields"]) | {cf["fieldname"] for cf in custom_fields}
		prev_snapshot = {field: doc.get(field) for field in tracked_fields}
		action_label = f"{cfg['label']} Updated"
	else:
		doc = frappe.new_doc(doctype)
		prev_status = None
		prev_snapshot = None
		action_label = f"{cfg['label']} Created"

	for field in cfg["editable_fields"]:
		ov = overrides.get(field)
		if ov and ov["read_only"] and name:
			continue
		if field in payload:
			val = payload[field]
			if field == "status" and val and val not in cfg["allowed_statuses"]:
				frappe.throw(_("Invalid status '{0}' for {1}.").format(val, cfg["label"]))
			if ov and ov["fieldtype"] == "Select":
				val = _coerce_field_value(val, "Select", ov["label"], select_options=ov["select_options"])
			doc.set(field, val)
		elif not name and ov and ov.get("default") not in (None, ""):
			doc.set(field, _coerce_field_value(ov["default"], ov["fieldtype"], ov["label"], select_options=ov["select_options"]))

		if ov and ov["reqd"] and _is_empty_required_value(doc.get(field), ov["fieldtype"]):
			frappe.throw(_("{0} is required.").format(ov["label"]), frappe.ValidationError)

	for cf in custom_fields:
		fname = cf["fieldname"]
		v_spec = cf.get("validation")
		if cf["read_only"] and name:
			continue
		if cf["read_only"] and not name:
			if cf.get("default") not in (None, ""):
				coerced_def = _coerce_field_value(cf["default"], cf["fieldtype"], cf["label"], select_options=cf["select_options"])
				if v_spec and v_spec.get("validation_type") != "none":
					coerced_def = validate_and_normalize_value(coerced_def, v_spec, field_label=cf["label"], required=False)
				doc.set(fname, coerced_def)
		elif fname in payload:
			raw_val = payload[fname]
			if v_spec and v_spec.get("validation_type") != "none":
				raw_val = validate_and_normalize_value(
					raw_val,
					v_spec,
					field_label=cf["label"],
					required=bool(cf["reqd"]),
				)
			coerced = _coerce_field_value(
				raw_val,
				cf["fieldtype"],
				cf["label"],
				select_options=cf["select_options"],
			)
			doc.set(fname, coerced)
		elif not name and cf.get("default") not in (None, ""):
			coerced_def = _coerce_field_value(cf["default"], cf["fieldtype"], cf["label"], select_options=cf["select_options"])
			if v_spec and v_spec.get("validation_type") != "none":
				coerced_def = validate_and_normalize_value(coerced_def, v_spec, field_label=cf["label"], required=False)
			doc.set(fname, coerced_def)

		if cf["reqd"] and not cf["read_only"] and _is_empty_required_value(doc.get(fname), cf["fieldtype"]):
			frappe.throw(_("{0} is required.").format(cf["label"]), frappe.ValidationError)

	_validate_link_references(doc, cfg, policy, prev_doc=prev_snapshot)
	if name and prev_status != "Inactive" and doc.get("status") == "Inactive":
		_assert_can_deactivate(doctype, name)

	if name:
		doc.save(ignore_permissions=True)
	else:
		doc.insert(ignore_permissions=True)

	code = doc.get(cfg["code_field"])
	label_name = doc.get(cfg["name_field"])
	record_admin_audit(
		"Masters",
		action_label,
		f"{action_label}: {code} ({label_name})",
		target=doc.name,
		reference_doctype=doctype,
		reference_name=doc.name,
	)
	frappe.db.commit()
	return _serialize_master_doc(doc, _master_response_fields(cfg, policy))


@frappe.whitelist(methods=["POST"])
def set_master_status(master_type: str, name: str, status: str) -> dict:
	"""Change a master record's status (Admin always; Staff on Customer with Write perm)."""
	ctx = _authorize_master_mutation(master_type, "write")
	cfg = _cfg(master_type)
	doctype = cfg["doctype"]

	if not name or not frappe.db.exists(doctype, name):
		frappe.throw(_("{0} not found.").format(cfg["label"]), frappe.DoesNotExistError)
	doc = frappe.get_doc(doctype, name)
	if ctx.get("role_mode") == "staff":
		require_doctype_permission("Netryx Customer", "write", ctx=ctx, owner=doc.owner)
	clean_status = (status or "").strip()
	if clean_status not in cfg["allowed_statuses"]:
		frappe.throw(_("Invalid status '{0}' for {1}.").format(clean_status, cfg["label"]))

	prev_status = doc.get("status")
	if prev_status != "Inactive" and clean_status == "Inactive":
		_assert_can_deactivate(doctype, name)
	doc.status = clean_status
	doc.save(ignore_permissions=True)
	record_admin_audit(
		"Masters",
		f"{cfg['label']} Status Updated",
		f"Set {doc.get(cfg['code_field'])} status to {clean_status}",
		target=doc.name,
		reference_doctype=doctype,
		reference_name=doc.name,
	)
	frappe.db.commit()
	return {"name": doc.name, "status": doc.status}


@frappe.whitelist(methods=["POST"])
def delete_master(master_type: str, name: str) -> dict:
	"""Delete a master record when role Delete permission and integrity rules allow it."""
	ctx = _authorize_master_mutation(master_type, "delete")
	cfg = _cfg(master_type)
	doctype = cfg["doctype"]
	if not name or not frappe.db.exists(doctype, name):
		frappe.throw(_("{0} not found.").format(cfg["label"]), frappe.DoesNotExistError)
	doc = frappe.get_doc(doctype, name)
	if ctx.get("role_mode") == "staff":
		require_doctype_permission("Netryx Customer", "delete", ctx=ctx, owner=doc.owner)
	_assert_can_deactivate(doctype, name)
	code = doc.get(cfg["code_field"]) or doc.name
	frappe.delete_doc(doctype, doc.name, ignore_permissions=True)
	record_admin_audit(
		"Masters",
		f"{cfg['label']} Deleted",
		f"Deleted {cfg['label']}: {code}",
		target=name,
		reference_doctype=doctype,
		reference_name=name,
	)
	frappe.db.commit()
	return {"deleted": name}


@frappe.whitelist(methods=["GET"])
def get_master_options() -> dict:
	"""Return active Warehouses and stock-maintained Items for Inventory forms."""
	require_module_access(("Masters", "Inventory", "Purchasing", "Sales", "Reports"), allow_sales_role=True)
	warehouses = frappe.get_all(
		"Netryx Warehouse",
		filters={"status": "Active"},
		fields=["name", "warehouse_code", "warehouse_name", "is_default"],
		order_by="is_default desc, warehouse_code asc",
	)
	items = frappe.get_all(
		"Netryx Item",
		filters={"status": "Active"},
		fields=["name", "item_code", "item_name", "uom", "is_stock_item", "standard_buy_rate", "default_warehouse"],
		order_by="item_code asc",
	)
	return {"warehouses": warehouses, "items": items}
