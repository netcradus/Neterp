"""Tenant Admin Phase 4B Master Data Foundation APIs.

Covers:
- UOM Master (Netryx UOM)
- Item Group Master (Netryx Item Group)
- Tax Rule Master (Netryx Tax Rule)
- Price List Master (Netryx Price List)
- Item Price Master (Netryx Item Price)

Permissions:
- Read endpoints: Tenant Admin, Super Admin, and Tenant Staff (read-only).
- Write/delete endpoints: Tenant Admin (or Super Admin) only; Staff strictly denied.

Tenant isolation:
- Under Netryx's site-per-tenant architecture, all records live in the active tenant's
  Frappe site database. Every linked record is validated against the same site database.
"""

from __future__ import annotations

import json
from typing import Any

import frappe
from frappe import _
from frappe.utils import cint

from netryx.inventory.uom_precision import validate_precision_int
from netryx.master_data.validators import (
	MAX_PRICE_DECIMALS,
	MAX_TAX_RATE,
	PRICE_LIST_CLASSIFICATIONS,
	TAX_TYPES,
	get_available_currencies,
	get_currency_precision,
	is_tax_rule_effective,
	normalize_code,
	normalize_text,
	parse_finite_non_negative_decimal,
	parse_iso_date,
)
from netryx.tenant_api.audit import record_admin_audit
from netryx.tenant_api.guards import require_active_entitlement, require_tenant_admin, require_tenant_member

PRICING_MASTER_CONFIG: dict[str, dict[str, Any]] = {
	"uom": {
		"doctype": "Netryx UOM",
		"label": "UOM",
		"code_field": "abbreviation",
		"name_field": "uom_name",
		"list_fields": [
			"name", "uom_name", "abbreviation", "description",
			"must_be_whole_number", "quantity_precision", "is_active", "modified",
		],
		"editable_fields": (
			"uom_name", "abbreviation", "description",
			"must_be_whole_number", "quantity_precision", "is_active",
		),
	},
	"item_group": {
		"doctype": "Netryx Item Group",
		"label": "Item Group",
		"code_field": "group_code",
		"name_field": "group_name",
		"list_fields": [
			"name", "group_name", "group_code", "parent_group",
			"description", "is_active", "modified",
		],
		"editable_fields": (
			"group_name", "group_code", "parent_group", "description", "is_active",
		),
	},
	"tax_rule": {
		"doctype": "Netryx Tax Rule",
		"label": "Tax Rule",
		"code_field": "tax_code",
		"name_field": "tax_name",
		"list_fields": [
			"name", "tax_name", "tax_code", "tax_type", "tax_rate",
			"jurisdiction", "description", "effective_from", "effective_to",
			"is_active", "modified",
		],
		"editable_fields": (
			"tax_name", "tax_code", "tax_type", "tax_rate",
			"jurisdiction", "description", "effective_from", "effective_to", "is_active",
		),
	},
	"price_list": {
		"doctype": "Netryx Price List",
		"label": "Price List",
		"code_field": "price_list_code",
		"name_field": "price_list_name",
		"list_fields": [
			"name", "price_list_name", "price_list_code", "currency",
			"classification", "description", "is_active", "modified",
		],
		"editable_fields": (
			"price_list_name", "price_list_code", "currency",
			"classification", "description", "is_active",
		),
	},
	"item_price": {
		"doctype": "Netryx Item Price",
		"label": "Item Price",
		"code_field": "item",
		"name_field": "price_list",
		"list_fields": [
			"name", "item", "price_list", "price", "currency",
			"valid_from", "valid_to", "is_active", "modified",
		],
		"editable_fields": (
			"item", "price_list", "price", "currency",
			"valid_from", "valid_to", "is_active",
		),
	},
}


def _cfg(master_type: str) -> dict[str, Any]:
	key = (master_type or "").strip().lower()
	if key not in PRICING_MASTER_CONFIG:
		frappe.throw(_("Invalid master type: {0}").format(master_type), frappe.ValidationError)
	return PRICING_MASTER_CONFIG[key]


def _parse_payload(data: dict | str | None) -> dict[str, Any]:
	if isinstance(data, str):
		try:
			parsed = json.loads(data)
		except ValueError:
			frappe.throw(_("Invalid JSON payload."), frappe.ValidationError)
		if not isinstance(parsed, dict):
			frappe.throw(_("Master payload must be an object."), frappe.ValidationError)
		return parsed
	if not isinstance(data, dict):
		frappe.throw(_("Master payload must be an object."), frappe.ValidationError)
	return data


def _parse_bool_flag(raw: Any, label: str, *, default: int = 1) -> int:
	if raw is None or raw == "":
		return default
	if isinstance(raw, bool):
		return 1 if raw else 0
	if isinstance(raw, int) and raw in (0, 1):
		return raw
	if isinstance(raw, str) and raw.strip().lower() in ("0", "1", "true", "false"):
		return 1 if raw.strip().lower() in ("1", "true") else 0
	frappe.throw(_("{0} must be true or false.").format(label), frappe.ValidationError)
	return default  # pragma: no cover


def _parse_pagination(limit: int | str | None, offset: int | str | None) -> tuple[int, int]:
	try:
		clean_limit = int(limit if limit not in (None, "") else 25)
		clean_offset = int(offset if offset not in (None, "") else 0)
	except (TypeError, ValueError):
		frappe.throw(_("Pagination parameters must be integers."), frappe.ValidationError)
	return max(1, min(clean_limit, 100)), max(0, clean_offset)


def _serialize_row(master_type: str, row: dict[str, Any], lookups: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
	out = dict(row)
	for field in ("modified", "effective_from", "effective_to", "valid_from", "valid_to"):
		if field in out and out[field] is not None:
			out[field] = str(out[field])
	if master_type == "tax_rule":
		out["is_effective"] = is_tax_rule_effective(
			out.get("is_active"),
			out.get("effective_from"),
			out.get("effective_to"),
		)
	elif master_type == "uom":
		out["must_be_whole_number"] = int(cint(out.get("must_be_whole_number")))
		out["quantity_precision"] = 0 if out["must_be_whole_number"] else int(out.get("quantity_precision") or 0)
	elif master_type == "item_price":
		curr = normalize_code(out.get("currency"))
		out["currency_precision"] = get_currency_precision(curr)
		if lookups:
			item_meta = lookups.get("items", {}).get(out.get("item") or "", {})
			pl_meta = lookups.get("price_lists", {}).get(out.get("price_list") or "", {})
			out["item_code"] = item_meta.get("item_code") or out.get("item")
			out["item_name"] = item_meta.get("item_name") or out.get("item")
			out["price_list_name"] = pl_meta.get("price_list_name") or out.get("price_list")
			out["classification"] = pl_meta.get("classification") or ""
	elif master_type == "item_group" and lookups:
		pg = out.get("parent_group")
		if pg:
			pg_meta = lookups.get("groups", {}).get(pg, {})
			out["parent_group_name"] = pg_meta.get("group_name") or pg
	return out


def _apply_validated_fields(master_type: str, doc: Any, payload: dict[str, Any], cfg: dict[str, Any]) -> None:
	for field in cfg["editable_fields"]:
		if field not in payload:
			continue
		raw = payload[field]
		if field in ("is_active", "must_be_whole_number"):
			doc.set(field, _parse_bool_flag(raw, field.replace("_", " ").title(), default=1 if field == "is_active" else 0))
		elif master_type == "uom" and field == "quantity_precision":
			# Preserve raw value type when validating strict int in controller / API.
			if raw is None or raw == "":
				frappe.throw(_("Quantity precision must be an integer between 0 and 6."), frappe.ValidationError)
			try:
				doc.set(field, validate_precision_int(raw, label="Quantity precision"))
			except ValueError as exc:
				frappe.throw(_(str(exc)), frappe.ValidationError)
		elif master_type == "tax_rule" and field == "tax_rate":
			try:
				dec = parse_finite_non_negative_decimal(
					raw,
					label="Tax rate",
					max_value=MAX_TAX_RATE,
					max_decimals=4,
				)
			except ValueError as exc:
				frappe.throw(_(str(exc)), frappe.ValidationError)
			doc.set(field, float(dec))
		elif master_type == "item_price" and field == "price":
			try:
				dec = parse_finite_non_negative_decimal(
					raw,
					label="Price",
					max_decimals=MAX_PRICE_DECIMALS,
				)
			except ValueError as exc:
				frappe.throw(_(str(exc)), frappe.ValidationError)
			doc.set(field, float(dec))
		elif field in ("effective_from", "effective_to", "valid_from", "valid_to"):
			try:
				doc.set(field, parse_iso_date(raw, label=field.replace("_", " ").title()))
			except ValueError as exc:
				frappe.throw(_(str(exc)), frappe.ValidationError)
		elif field == "parent_group":
			doc.set(field, normalize_text(raw) or None)
		else:
			doc.set(field, raw)

	if master_type == "uom" and bool(cint(doc.get("must_be_whole_number"))):
		doc.set("quantity_precision", 0)


def _build_lookups(master_type: str, rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
	lookups: dict[str, dict[str, Any]] = {}
	if master_type == "item_price" and rows:
		item_ids = sorted({r.get("item") for r in rows if r.get("item")})
		pl_ids = sorted({r.get("price_list") for r in rows if r.get("price_list")})
		if item_ids and frappe.db.table_exists("Netryx Item"):
			lookups["items"] = {
				r["name"]: r
				for r in frappe.get_all(
					"Netryx Item",
					filters={"name": ["in", item_ids]},
					fields=["name", "item_code", "item_name"],
				)
			}
		if pl_ids and frappe.db.table_exists("Netryx Price List"):
			lookups["price_lists"] = {
				r["name"]: r
				for r in frappe.get_all(
					"Netryx Price List",
					filters={"name": ["in", pl_ids]},
					fields=["name", "price_list_name", "classification", "currency"],
				)
			}
	elif master_type == "item_group" and rows:
		parent_ids = sorted({r.get("parent_group") for r in rows if r.get("parent_group")})
		if parent_ids and frappe.db.table_exists("Netryx Item Group"):
			lookups["groups"] = {
				r["name"]: r
				for r in frappe.get_all(
					"Netryx Item Group",
					filters={"name": ["in", parent_ids]},
					fields=["name", "group_name", "group_code"],
				)
			}
	return lookups


@frappe.whitelist(methods=["GET"])
def list_pricing_masters(
	master_type: str,
	search: str | None = None,
	is_active: str | int | None = None,
	classification: str | None = None,
	tax_type: str | None = None,
	item: str | None = None,
	price_list: str | None = None,
	effective_only: int = 0,
	limit: int = 25,
	offset: int = 0,
) -> dict:
	"""List Phase 4B master data records with search, filters, and pagination."""
	ctx = require_tenant_member()
	key = (master_type or "").strip().lower()
	cfg = _cfg(key)
	doctype = cfg["doctype"]
	clean_limit, clean_offset = _parse_pagination(limit, offset)

	if not frappe.db.table_exists(doctype):
		return {
			"master_type": key,
			"rows": [],
			"total": 0,
			"available": False,
			"can_edit": ctx["role_mode"] in ("admin", "super"),
		}

	filters: dict[str, Any] = {}
	if is_active not in (None, ""):
		filters["is_active"] = _parse_bool_flag(is_active, "Active filter", default=1)
	if key == "price_list" and classification and classification.strip():
		filters["classification"] = classification.strip()
	if key == "tax_rule" and tax_type and tax_type.strip():
		filters["tax_type"] = tax_type.strip()
	if key == "item_price":
		if item and item.strip():
			filters["item"] = item.strip()
		if price_list and price_list.strip():
			filters["price_list"] = price_list.strip()

	or_filters = None
	clean_search = normalize_text(search)[:100]
	if clean_search and key != "item_price":
		pat = f"%{clean_search}%"
		or_filters = [
			[doctype, cfg["code_field"], "like", pat],
			[doctype, cfg["name_field"], "like", pat],
		]
		if key == "tax_rule":
			or_filters.append([doctype, "jurisdiction", "like", pat])
	elif clean_search and key == "item_price":
		pat = f"%{clean_search}%"
		matched_items = (
			frappe.get_all(
				"Netryx Item",
				or_filters=[
					["Netryx Item", "item_code", "like", pat],
					["Netryx Item", "item_name", "like", pat],
				],
				pluck="name",
			)
			if frappe.db.table_exists("Netryx Item")
			else []
		)
		or_filters = [
			[doctype, "item", "like", pat],
			[doctype, "price_list", "like", pat],
			[doctype, "currency", "like", pat],
		]
		if matched_items:
			or_filters.append([doctype, "item", "in", matched_items])

	if key == "tax_rule" and cint(effective_only):
		all_rows = frappe.get_all(
			doctype,
			filters={**filters, "is_active": 1},
			or_filters=or_filters,
			fields=cfg["list_fields"],
			order_by="modified desc",
		)
		effective_rows = [
			r
			for r in all_rows
			if is_tax_rule_effective(r.get("is_active"), r.get("effective_from"), r.get("effective_to"))
		]
		total = len(effective_rows)
		raw_rows = effective_rows[clean_offset : clean_offset + clean_limit]
	else:
		total = len(frappe.get_all(doctype, filters=filters, or_filters=or_filters, pluck="name"))
		raw_rows = frappe.get_all(
			doctype,
			filters=filters,
			or_filters=or_filters,
			fields=cfg["list_fields"],
			order_by="modified desc",
			limit_start=clean_offset,
			limit_page_length=clean_limit,
		)

	lookups = _build_lookups(key, raw_rows)
	rows = [_serialize_row(key, r, lookups) for r in raw_rows]
	return {
		"master_type": key,
		"rows": rows,
		"total": total,
		"available": True,
		"can_edit": ctx["role_mode"] in ("admin", "super"),
	}


@frappe.whitelist(methods=["GET"])
def get_pricing_master(master_type: str, name: str) -> dict:
	"""Fetch a single Phase 4B master record by document name."""
	require_tenant_member()
	key = (master_type or "").strip().lower()
	cfg = _cfg(key)
	doctype = cfg["doctype"]
	if not name or not frappe.db.exists(doctype, name):
		frappe.throw(_("{0} not found.").format(cfg["label"]), frappe.DoesNotExistError)
	doc = frappe.get_doc(doctype, name)
	row = {field: doc.get(field) for field in cfg["list_fields"]}
	return _serialize_row(key, row, _build_lookups(key, [row]))


@frappe.whitelist(methods=["POST"])
def save_pricing_master(
	master_type: str,
	data: dict | str,
	name: str | None = None,
) -> dict:
	"""Create or update a Phase 4B master record (Tenant Admin only)."""
	ctx = require_tenant_admin()
	key = (master_type or "").strip().lower()
	cfg = _cfg(key)
	require_active_entitlement(ctx, action=f"save {cfg['label'].lower()} records")
	doctype = cfg["doctype"]
	payload = _parse_payload(data)

	if name:
		if not frappe.db.exists(doctype, name):
			frappe.throw(_("{0} not found.").format(cfg["label"]), frappe.DoesNotExistError)
		doc = frappe.get_doc(doctype, name)
		action_label = f"{cfg['label']} Updated"
	else:
		doc = frappe.new_doc(doctype)
		action_label = f"{cfg['label']} Created"

	_apply_validated_fields(key, doc, payload, cfg)

	if name:
		doc.save(ignore_permissions=True)
	else:
		doc.insert(ignore_permissions=True)

	record_admin_audit(
		"Masters",
		action_label,
		f"{action_label}: {doc.get(cfg['code_field'])} ({doc.get(cfg['name_field'])})",
		target=doc.name,
		reference_doctype=doctype,
		reference_name=doc.name,
	)
	frappe.db.commit()
	row = {field: doc.get(field) for field in cfg["list_fields"]}
	return _serialize_row(key, row, _build_lookups(key, [row]))


@frappe.whitelist(methods=["POST"])
def set_pricing_master_status(master_type: str, name: str, is_active: int | bool | str) -> dict:
	"""Activate or deactivate a Phase 4B master record (Tenant Admin only)."""
	ctx = require_tenant_admin()
	key = (master_type or "").strip().lower()
	cfg = _cfg(key)
	require_active_entitlement(ctx, action=f"update {cfg['label'].lower()} status")
	doctype = cfg["doctype"]

	if not name or not frappe.db.exists(doctype, name):
		frappe.throw(_("{0} not found.").format(cfg["label"]), frappe.DoesNotExistError)
	active_flag = _parse_bool_flag(is_active, "Is Active", default=1)
	doc = frappe.get_doc(doctype, name)
	doc.is_active = active_flag
	doc.save(ignore_permissions=True)
	record_admin_audit(
		"Masters",
		f"{cfg['label']} Status Updated",
		f"Set {doc.get(cfg['code_field'])} active={active_flag}",
		target=doc.name,
		reference_doctype=doctype,
		reference_name=doc.name,
	)
	frappe.db.commit()
	return {"name": doc.name, "is_active": int(doc.is_active)}


@frappe.whitelist(methods=["POST"])
def delete_pricing_master(master_type: str, name: str) -> dict:
	"""Delete a Phase 4B master record only if no dependent records reference it."""
	ctx = require_tenant_admin()
	key = (master_type or "").strip().lower()
	cfg = _cfg(key)
	require_active_entitlement(ctx, action=f"delete {cfg['label'].lower()} records")
	doctype = cfg["doctype"]

	if not name or not frappe.db.exists(doctype, name):
		frappe.throw(_("{0} not found.").format(cfg["label"]), frappe.DoesNotExistError)
	doc = frappe.get_doc(doctype, name)
	summary = f"{doc.get(cfg['code_field'])} ({doc.get(cfg['name_field'])})"
	frappe.delete_doc(doctype, name, ignore_permissions=True)
	record_admin_audit(
		"Masters",
		f"{cfg['label']} Deleted",
		f"Deleted {summary}",
		target=name,
		reference_doctype=doctype,
		reference_name=name,
	)
	frappe.db.commit()
	return {"deleted": True, "name": name}


@frappe.whitelist(methods=["GET"])
def resolve_active_tax_rules(on_date: str | None = None) -> dict:
	"""Return only active, non-expired Tax Rules effective on ``on_date``."""
	require_tenant_member()
	if not frappe.db.table_exists("Netryx Tax Rule"):
		return {"rows": [], "available": False}
	try:
		ref_date = parse_iso_date(on_date, label="Reference date") if on_date else None
	except ValueError as exc:
		frappe.throw(_(str(exc)), frappe.ValidationError)
	rows = frappe.get_all(
		"Netryx Tax Rule",
		filters={"is_active": 1},
		fields=[
			"name", "tax_name", "tax_code", "tax_type", "tax_rate",
			"jurisdiction", "effective_from", "effective_to", "is_active",
		],
		order_by="tax_code asc",
	)
	active_rows = [
		_serialize_row("tax_rule", r)
		for r in rows
		if is_tax_rule_effective(r.get("is_active"), r.get("effective_from"), r.get("effective_to"), on_date=ref_date)
	]
	return {"rows": active_rows, "available": True}


@frappe.whitelist(methods=["GET"])
def get_pricing_master_options() -> dict:
	"""Return dropdown options for Phase 4B master data screens."""
	require_tenant_member()
	groups = (
		frappe.get_all(
			"Netryx Item Group",
			filters={"is_active": 1},
			fields=["name", "group_name", "group_code", "parent_group"],
			order_by="group_name asc",
		)
		if frappe.db.table_exists("Netryx Item Group")
		else []
	)
	uoms = (
		frappe.get_all(
			"Netryx UOM",
			filters={"is_active": 1},
			fields=["name", "uom_name", "abbreviation", "must_be_whole_number", "quantity_precision"],
			order_by="uom_name asc",
		)
		if frappe.db.table_exists("Netryx UOM")
		else []
	)
	price_lists = (
		frappe.get_all(
			"Netryx Price List",
			filters={"is_active": 1},
			fields=["name", "price_list_name", "price_list_code", "currency", "classification"],
			order_by="price_list_name asc",
		)
		if frappe.db.table_exists("Netryx Price List")
		else []
	)
	items = (
		frappe.get_all(
			"Netryx Item",
			filters={"status": "Active"},
			fields=["name", "item_code", "item_name", "uom"],
			order_by="item_code asc",
		)
		if frappe.db.table_exists("Netryx Item")
		else []
	)
	return {
		"item_groups": groups,
		"uoms": uoms,
		"price_lists": price_lists,
		"items": items,
		"currencies": get_available_currencies(),
		"tax_types": list(TAX_TYPES),
		"classifications": list(PRICE_LIST_CLASSIFICATIONS),
	}
