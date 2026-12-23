"""Tenant Operational & Administrative Reports APIs."""

import csv
import datetime
import io
import re
from collections import Counter

import frappe
from frappe import _
from frappe.utils import flt

from netryx.inventory.uom_precision import coerce_quantity_value
from netryx.tenant_api.apps import _load_app_prefs
from netryx.tenant_api.guards import (
	ALL_MODULES,
	ASSIGNABLE_TENANT_ROLES,
	MODULE_ACCESS_DOCTYPE,
	get_assignable_tenant_roles,
	get_entitlement_snapshot,
	get_storage_usage_gb,
	list_tenant_user_names,
	require_tenant_admin,
)

ADMIN_REPORT_TYPES = ("user_directory", "app_usage", "workflow_approvals", "subscription_storage")
INVENTORY_REPORT_TYPES = ("stock_balances", "low_stock_items", "stock_ledger")
VALID_REPORT_TYPES = ADMIN_REPORT_TYPES + INVENTORY_REPORT_TYPES

SLE_DOCTYPE = "Netryx Stock Ledger Entry"
ITEM_DOCTYPE = "Netryx Item"
WAREHOUSE_DOCTYPE = "Netryx Warehouse"

ISO_DATE_RE = re.compile(r"\A\d{4}-\d{2}-\d{2}\Z")
DEFAULT_LEDGER_LIMIT = 50
MAX_LEDGER_LIMIT = 200
MAX_OFFSET = 1_000_000
MAX_FILTER_LENGTH = 120


def _validate_iso_date(value: object, label: str) -> str | None:
	if value in (None, ""):
		return None
	if not isinstance(value, str):
		raise ValueError(f"{label} must be in YYYY-MM-DD format.")
	clean = value.strip()
	if not clean:
		return None
	if not ISO_DATE_RE.match(clean):
		raise ValueError(f"{label} must be in YYYY-MM-DD format.")
	try:
		datetime.date.fromisoformat(clean)
	except ValueError:
		raise ValueError(f"{label} is not a valid calendar date.") from None
	return clean


def _validate_date_range(from_date: object, to_date: object) -> tuple[str | None, str | None]:
	clean_from = _validate_iso_date(from_date, "From date")
	clean_to = _validate_iso_date(to_date, "To date")
	if clean_from and clean_to and clean_from > clean_to:
		raise ValueError("From date cannot be after To date.")
	return clean_from, clean_to


def _validate_text_filter(value: object, label: str) -> str | None:
	if value is None:
		return None
	if not isinstance(value, str):
		raise ValueError(f"{label} must be plain text.")
	clean = value.strip()
	if not clean:
		return None
	if len(clean) > MAX_FILTER_LENGTH:
		raise ValueError(f"{label} must be {MAX_FILTER_LENGTH} characters or fewer.")
	return clean


def _validate_pagination(
	limit: object,
	offset: object,
	*,
	default_limit: int = DEFAULT_LEDGER_LIMIT,
	max_limit: int = MAX_LEDGER_LIMIT,
) -> tuple[int, int]:
	def _parse_int(raw: object, default: int, label: str) -> int:
		if raw in (None, ""):
			return default
		if isinstance(raw, bool):
			raise ValueError(f"{label} must be a whole number.")
		try:
			return int(raw)
		except (TypeError, ValueError):
			raise ValueError(f"{label} must be a whole number.") from None

	page_limit = _parse_int(limit, default_limit, "Page length")
	page_offset = _parse_int(offset, 0, "Page offset")
	if not 1 <= page_limit <= max_limit:
		raise ValueError(f"Page length must be between 1 and {max_limit}.")
	if page_offset < 0:
		raise ValueError("Page offset cannot be negative.")
	if page_offset > MAX_OFFSET:
		raise ValueError(f"Page offset cannot exceed {MAX_OFFSET}.")
	return page_limit, page_offset


def _next_day_start(iso_date: str) -> str:
	next_day = datetime.date.fromisoformat(iso_date) + datetime.timedelta(days=1)
	return f"{next_day.isoformat()} 00:00:00"


def _inventory_tables_available() -> bool:
	return (
		bool(frappe.db.table_exists(SLE_DOCTYPE))
		and bool(frappe.db.table_exists(ITEM_DOCTYPE))
		and bool(frappe.db.table_exists(WAREHOUSE_DOCTYPE))
	)


def _safe_csv_cell(val: object) -> str:
	text = "" if val is None else str(val)
	if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
		return f"'{text}"
	return text


def _build_csv(columns: list[dict], rows: list[dict]) -> str:
	buf = io.StringIO()
	writer = csv.writer(buf)
	writer.writerow([col["label"] for col in columns])
	for row in rows:
		writer.writerow([_safe_csv_cell(row.get(col["key"])) for col in columns])
	return buf.getvalue()


def _in_date_range(dt_val: object, from_date: str | None, to_date: str | None) -> bool:
	if not dt_val:
		return not (from_date or to_date)
	date_str = str(dt_val)[:10]
	if from_date and date_str < from_date:
		return False
	if to_date and date_str > to_date:
		return False
	return True


def _report_user_directory(from_date: str | None, to_date: str | None) -> dict:
	tenant_users = list_tenant_user_names(enabled_only=False)
	allowed_roles = set(ASSIGNABLE_TENANT_ROLES) | set(get_assignable_tenant_roles())
	columns = [
		{"key": "full_name", "label": "Full Name"},
		{"key": "email", "label": "Email"},
		{"key": "role", "label": "Assigned Role"},
		{"key": "status", "label": "Status"},
		{"key": "module_count", "label": "Modules"},
		{"key": "last_active", "label": "Last Active"},
		{"key": "creation", "label": "Created On"},
	]
	if not tenant_users:
		return {"columns": columns, "rows": [], "summary": {"total": 0, "active": 0, "inactive": 0}}

	role_rows = frappe.get_all(
		"Has Role",
		filters={"parenttype": "User", "parent": ["in", tenant_users]},
		fields=["parent", "role"],
	)
	role_map: dict[str, str] = {}
	for rr in role_rows:
		if rr.role in allowed_roles and rr.parent not in role_map:
			role_map[rr.parent] = rr.role

	mod_counts: dict[str, int] = {}
	if frappe.db.table_exists(MODULE_ACCESS_DOCTYPE):
		for m in frappe.get_all(
			MODULE_ACCESS_DOCTYPE,
			filters={"user": ["in", tenant_users], "enabled": 1},
			pluck="user",
		):
			mod_counts[m] = mod_counts.get(m, 0) + 1

	users = frappe.get_all(
		"User",
		filters={"name": ["in", tenant_users]},
		fields=["name", "full_name", "email", "enabled", "last_active", "creation"],
		order_by="creation desc",
	)
	rows = []
	active = 0
	for u in users:
		if not _in_date_range(u.creation, from_date, to_date):
			continue
		is_active = bool(u.enabled)
		if is_active:
			active += 1
		rows.append({
			"full_name": u.full_name or u.email or u.name,
			"email": u.email or u.name,
			"role": role_map.get(u.name, "Tenant Staff"),
			"status": "Active" if is_active else "Inactive",
			"module_count": mod_counts.get(u.name, 0),
			"last_active": str(u.last_active)[:19] if u.last_active else "Never",
			"creation": str(u.creation)[:10],
		})

	return {
		"columns": columns,
		"rows": rows,
		"summary": {
			"total": len(rows),
			"active": active,
			"inactive": max(0, len(rows) - active),
		},
	}


def _report_app_usage() -> dict:
	entitlement = get_entitlement_snapshot()
	entitled_set = set(entitlement["modules"])
	prefs = _load_app_prefs()
	active_users = list_tenant_user_names(enabled_only=True)
	total_active = len(active_users)

	counts: Counter[str] = Counter()
	if active_users and frappe.db.table_exists(MODULE_ACCESS_DOCTYPE):
		rows = frappe.get_all(
			MODULE_ACCESS_DOCTYPE,
			filters={"user": ["in", active_users], "enabled": 1},
			pluck="module",
		)
		counts.update(m for m in rows if m)

	columns = [
		{"key": "module", "label": "Application"},
		{"key": "entitled", "label": "Plan Status"},
		{"key": "workspace_enabled", "label": "Workspace Visibility"},
		{"key": "assigned_users", "label": "Assigned Users"},
		{"key": "adoption_pct", "label": "Adoption %"},
	]
	rows = []
	for mod in ALL_MODULES:
		is_entitled = mod in entitled_set
		pref = prefs.get(mod, {})
		visible = bool(pref.get("workspace_enabled", True)) if is_entitled else False
		assigned = counts.get(mod, 0) if is_entitled else 0
		pct = round((assigned / total_active) * 100) if total_active else 0
		rows.append({
			"module": mod,
			"entitled": "Included" if is_entitled else "Restricted",
			"workspace_enabled": "Enabled" if visible else "Hidden / Locked",
			"assigned_users": assigned,
			"adoption_pct": f"{pct}%",
		})

	return {
		"columns": columns,
		"rows": rows,
		"summary": {
			"entitled_apps": sum(1 for mod in ALL_MODULES if mod in entitled_set),
			"active_users": total_active,
		},
	}


def _report_workflow_approvals(
	from_date: str | None,
	to_date: str | None,
	status_filter: str | None = None,
) -> dict:
	columns = [
		{"key": "reference_doctype", "label": "Document Type"},
		{"key": "reference_name", "label": "Record"},
		{"key": "workflow_name", "label": "Workflow"},
		{"key": "current_stage_name", "label": "Stage"},
		{"key": "status", "label": "Status"},
		{"key": "priority", "label": "Priority"},
		{"key": "requested_by", "label": "Requested By"},
		{"key": "amount", "label": "Amount"},
		{"key": "creation", "label": "Requested On"},
	]
	if frappe.db.table_exists("Netryx Approval Request"):
		filters = {}
		if status_filter:
			filters["status"] = status_filter
		reqs = frappe.get_all(
			"Netryx Approval Request",
			filters=filters,
			fields=[
				"reference_doctype",
				"reference_name",
				"workflow_name",
				"current_stage_name",
				"status",
				"priority",
				"requested_by",
				"amount",
				"requested_on",
				"creation",
			],
			order_by="creation desc",
			limit=200,
		)
		rows = []
		pending_count = 0
		approved_count = 0
		rejected_count = 0
		for r in reqs:
			ts = r.requested_on or r.creation
			if not _in_date_range(ts, from_date, to_date):
				continue
			if r.status == "Pending":
				pending_count += 1
			elif r.status == "Approved":
				approved_count += 1
			elif r.status == "Rejected":
				rejected_count += 1
			rows.append({
				"reference_doctype": r.reference_doctype or "",
				"reference_name": r.reference_name or "",
				"workflow_name": r.workflow_name or "",
				"current_stage_name": r.current_stage_name or "",
				"status": r.status or "",
				"priority": r.priority or "Normal",
				"requested_by": r.requested_by or "",
				"amount": float(r.amount or 0),
				"creation": str(ts)[:19],
			})
		return {
			"columns": columns,
			"rows": rows,
			"summary": {
				"total": len(rows),
				"pending": pending_count,
				"approved": approved_count,
				"rejected": rejected_count,
			},
		}

	if not frappe.db.table_exists("Workflow Action"):
		return {"columns": columns, "rows": [], "summary": {"pending": 0, "approved": 0, "total": 0}}

	actions = frappe.get_all(
		"Workflow Action",
		fields=["reference_doctype", "reference_name", "workflow_state", "status", "user", "creation"],
		order_by="creation desc",
		limit=200,
	)
	rows = []
	open_count = 0
	completed_count = 0
	for a in actions:
		if not _in_date_range(a.creation, from_date, to_date):
			continue
		if status_filter and a.status != status_filter:
			continue
		if a.status == "Open":
			open_count += 1
		elif a.status == "Completed":
			completed_count += 1
		rows.append({
			"reference_doctype": a.reference_doctype or "",
			"reference_name": a.reference_name or "",
			"workflow_name": "Frappe Workflow",
			"current_stage_name": a.workflow_state or "",
			"status": a.status or "",
			"priority": "Normal",
			"requested_by": a.user or "",
			"amount": 0,
			"creation": str(a.creation)[:19],
		})

	return {
		"columns": columns,
		"rows": rows,
		"summary": {"total": len(rows), "pending": open_count, "approved": completed_count},
	}


def _report_subscription_storage() -> dict:
	entitlement = get_entitlement_snapshot()
	active_users = len(list_tenant_user_names(enabled_only=True))
	storage_used_gb = get_storage_usage_gb()

	columns = [
		{"key": "resource", "label": "Resource / File Group"},
		{"key": "count", "label": "Records / Seats"},
		{"key": "usage", "label": "Used"},
		{"key": "limit", "label": "Plan Limit"},
		{"key": "utilization", "label": "Utilization"},
	]
	user_limit = entitlement["user_limit"]
	storage_limit = entitlement["storage_limit_gb"]
	user_pct = f"{min(100, round((active_users / user_limit) * 100))}%" if user_limit > 0 else "Unlimited"
	storage_pct = f"{min(100, round((storage_used_gb / storage_limit) * 100))}%" if storage_limit > 0 else "Unlimited"

	rows = [
		{
			"resource": "Active Tenant Users",
			"count": active_users,
			"usage": f"{active_users} users",
			"limit": f"{user_limit} users" if user_limit > 0 else "Unlimited",
			"utilization": user_pct,
		},
		{
			"resource": "Uploaded Workspace Files",
			"count": frappe.db.count("File") if frappe.db.table_exists("File") else 0,
			"usage": f"{storage_used_gb:.4f} GB",
			"limit": f"{storage_limit} GB" if storage_limit > 0 else "Unlimited",
			"utilization": storage_pct,
		},
		{
			"resource": "Entitled Applications",
			"count": len(entitlement["modules"]),
			"usage": f"{len(entitlement['modules'])} active",
			"limit": f"{len(ALL_MODULES)} catalog total",
			"utilization": f"{round((len(entitlement['modules']) / len(ALL_MODULES)) * 100)}%",
		},
	]

	return {
		"columns": columns,
		"rows": rows,
		"summary": {
			"plan": entitlement["plan"],
			"status": entitlement["status"],
			"expiry_date": entitlement["expiry_date"] or "Not specified",
			"storage_used_gb": storage_used_gb,
		},
	}


def _balance_where_clause(
	item: str | None,
	warehouse: str | None,
	search: str | None,
) -> tuple[str, list]:
	conditions = ["1=1"]
	params: list = []
	if item:
		conditions.append("sle.item = %s")
		params.append(item)
	if warehouse:
		conditions.append("sle.warehouse = %s")
		params.append(warehouse)
	if search:
		pat = f"%{search}%"
		conditions.append(
			"(it.item_code LIKE %s OR it.item_name LIKE %s "
			"OR wh.warehouse_code LIKE %s OR wh.warehouse_name LIKE %s)"
		)
		params.extend([pat, pat, pat, pat])
	return " AND ".join(conditions), params


def _low_stock_union_sql(
	item: str | None,
	warehouse: str | None,
	search: str | None,
) -> tuple[str, list]:
	ledger_conditions = ["it.status = 'Active'", "it.is_stock_item = 1"]
	ledger_params: list = []
	if item:
		ledger_conditions.append("sle.item = %s")
		ledger_params.append(item)
	if warehouse:
		ledger_conditions.append("sle.warehouse = %s")
		ledger_params.append(warehouse)
	if search:
		pat = f"%{search}%"
		ledger_conditions.append(
			"(it.item_code LIKE %s OR it.item_name LIKE %s "
			"OR wh.warehouse_code LIKE %s OR wh.warehouse_name LIKE %s)"
		)
		ledger_params.extend([pat, pat, pat, pat])
	ledger_where = " AND ".join(ledger_conditions)

	zero_conditions = [
		"it.status = 'Active'",
		"it.is_stock_item = 1",
		"COALESCE(it.reorder_level, 0) > 0",
	]
	zero_params: list = []
	if item:
		zero_conditions.append("it.name = %s")
		zero_params.append(item)
	if warehouse:
		zero_conditions.append("it.default_warehouse = %s")
		zero_params.append(warehouse)
	if search:
		pat = f"%{search}%"
		zero_conditions.append(
			"(it.item_code LIKE %s OR it.item_name LIKE %s OR COALESCE(wh.warehouse_code, '') LIKE %s)"
		)
		zero_params.extend([pat, pat, pat])
	not_exists_sql = f"sle2.item = it.name"
	if warehouse:
		not_exists_sql += " AND sle2.warehouse = %s"
		zero_params.append(warehouse)
	zero_conditions.append(
		f"NOT EXISTS (SELECT 1 FROM `tab{SLE_DOCTYPE}` sle2 WHERE {not_exists_sql})"
	)
	zero_where = " AND ".join(zero_conditions)

	sql = f"""
		SELECT
			sle.item AS item,
			COALESCE(NULLIF(it.item_code, ''), sle.item) AS item_code,
			COALESCE(it.item_name, sle.item) AS item_name,
			COALESCE(NULLIF(wh.warehouse_code, ''), sle.warehouse) AS warehouse_code,
			COALESCE(NULLIF(it.uom, ''), 'Nos') AS uom,
			ROUND(COALESCE(SUM(sle.qty_delta), 0), 6) AS qty_on_hand,
			ROUND(COALESCE(it.reorder_level, 0), 6) AS reorder_level,
			ROUND(GREATEST(0, COALESCE(it.reorder_level, 0) - ROUND(COALESCE(SUM(sle.qty_delta), 0), 6)), 6) AS shortage_qty,
			MAX(sle.posting_datetime) AS last_movement
		FROM `tab{SLE_DOCTYPE}` sle
		INNER JOIN `tab{ITEM_DOCTYPE}` it ON it.name = sle.item
		LEFT JOIN `tab{WAREHOUSE_DOCTYPE}` wh ON wh.name = sle.warehouse
		WHERE {ledger_where}
		GROUP BY sle.item, sle.warehouse, it.item_code, it.item_name, it.uom, it.reorder_level, wh.warehouse_code
		HAVING COALESCE(it.reorder_level, 0) > 0
			AND ROUND(COALESCE(SUM(sle.qty_delta), 0), 6) <= COALESCE(it.reorder_level, 0)

		UNION ALL

		SELECT
			it.name AS item,
			COALESCE(NULLIF(it.item_code, ''), it.name) AS item_code,
			COALESCE(it.item_name, '') AS item_name,
			COALESCE(NULLIF(wh.warehouse_code, ''), NULLIF(it.default_warehouse, ''), 'Unassigned') AS warehouse_code,
			COALESCE(NULLIF(it.uom, ''), 'Nos') AS uom,
			0 AS qty_on_hand,
			ROUND(COALESCE(it.reorder_level, 0), 6) AS reorder_level,
			ROUND(COALESCE(it.reorder_level, 0), 6) AS shortage_qty,
			NULL AS last_movement
		FROM `tab{ITEM_DOCTYPE}` it
		LEFT JOIN `tab{WAREHOUSE_DOCTYPE}` wh ON wh.name = it.default_warehouse
		WHERE {zero_where}
	"""
	return sql, ledger_params + zero_params


def _report_stock_balances(
	item: str | None = None,
	warehouse: str | None = None,
	search: str | None = None,
	limit: int = DEFAULT_LEDGER_LIMIT,
	offset: int = 0,
	*,
	include_rows: bool = True,
) -> dict:
	columns = [
		{"key": "item_code", "label": "Item Code"},
		{"key": "item_name", "label": "Item Name"},
		{"key": "warehouse_code", "label": "Warehouse Code"},
		{"key": "warehouse_name", "label": "Warehouse Name"},
		{"key": "uom", "label": "UOM"},
		{"key": "qty_on_hand", "label": "On Hand Qty"},
		{"key": "reorder_level", "label": "Reorder Level"},
		{"key": "stock_value", "label": "Stock Value"},
		{"key": "stock_status", "label": "Status"},
		{"key": "last_movement", "label": "Last Movement"},
	]
	empty_pagination = {
		"limit": limit,
		"offset": offset,
		"returned": 0,
		"total": 0,
		"has_more": False,
		"strategy": "sql_limit_offset",
		"is_complete": True,
		"truncated": False,
	}
	if not _inventory_tables_available():
		return {
			"columns": columns,
			"rows": [],
			"available": False,
			"pagination": empty_pagination,
			"summary": {"total_rows": 0, "total_skus": 0, "total_value": 0.0, "low_stock_count": 0},
		}

	where_sql, where_params = _balance_where_clause(item, warehouse, search)
	totals_rows = frappe.db.sql(
		f"""
		SELECT
			COUNT(*) AS total_rows,
			COUNT(DISTINCT b.item) AS total_skus,
			COALESCE(SUM(b.stock_value), 0) AS total_value,
			COALESCE(SUM(CASE WHEN b.reorder_level > 0 AND b.qty_on_hand <= b.reorder_level THEN 1 ELSE 0 END), 0) AS low_stock_count
		FROM (
			SELECT
				sle.item,
				COALESCE(it.reorder_level, 0) AS reorder_level,
				ROUND(COALESCE(SUM(sle.qty_delta), 0), 6) AS qty_on_hand,
				COALESCE(SUM(sle.stock_value_delta), 0) AS stock_value
			FROM `tab{SLE_DOCTYPE}` sle
			LEFT JOIN `tab{ITEM_DOCTYPE}` it ON it.name = sle.item
			LEFT JOIN `tab{WAREHOUSE_DOCTYPE}` wh ON wh.name = sle.warehouse
			WHERE {where_sql}
			GROUP BY sle.item, sle.warehouse, it.reorder_level
		) b
		""",
		tuple(where_params),
		as_dict=True,
	)
	totals = totals_rows[0] if totals_rows else {}
	total_rows = int(totals.get("total_rows") or 0)
	total_skus = int(totals.get("total_skus") or 0)
	total_value = round(flt(totals.get("total_value"), 2), 2)
	low_stock_count = int(totals.get("low_stock_count") or 0)

	if not include_rows or total_rows == 0:
		has_more = offset < total_rows if not include_rows else False
		truncated = has_more or offset > 0
		return {
			"columns": columns,
			"rows": [],
			"available": True,
			"pagination": {
				"limit": limit,
				"offset": offset,
				"returned": 0,
				"total": total_rows,
				"has_more": has_more,
				"strategy": "sql_limit_offset",
				"is_complete": not truncated,
				"truncated": truncated,
			},
			"summary": {
				"total_rows": total_rows,
				"total_skus": total_skus,
				"total_value": total_value,
				"low_stock_count": low_stock_count,
			},
		}

	raw_rows = frappe.db.sql(
		f"""
		SELECT
			sle.item,
			it.item_code,
			it.item_name,
			it.uom,
			COALESCE(it.reorder_level, 0) AS reorder_level,
			sle.warehouse,
			wh.warehouse_code,
			wh.warehouse_name,
			ROUND(COALESCE(SUM(sle.qty_delta), 0), 6) AS qty_on_hand,
			COALESCE(SUM(sle.stock_value_delta), 0) AS stock_value,
			MAX(sle.posting_datetime) AS last_movement
		FROM `tab{SLE_DOCTYPE}` sle
		LEFT JOIN `tab{ITEM_DOCTYPE}` it ON it.name = sle.item
		LEFT JOIN `tab{WAREHOUSE_DOCTYPE}` wh ON wh.name = sle.warehouse
		WHERE {where_sql}
		GROUP BY sle.item, sle.warehouse, it.item_code, it.item_name, it.uom,
		         it.reorder_level, wh.warehouse_code, wh.warehouse_name
		ORDER BY it.item_code ASC, wh.warehouse_code ASC, sle.item ASC, sle.warehouse ASC
		LIMIT %s OFFSET %s
		""",
		tuple([*where_params, limit + 1, offset]),
		as_dict=True,
	)
	has_more = len(raw_rows) > limit
	page_source = raw_rows[:limit]
	page_rows = []
	for b in page_source:
		qty_raw = flt(b.get("qty_on_hand"), 6)
		reorder_raw = flt(b.get("reorder_level"), 6)
		val = flt(b.get("stock_value"), 2)
		is_low = bool(reorder_raw > 0 and qty_raw <= reorder_raw)
		if is_low:
			stock_status = "Low Stock"
		elif qty_raw == 0:
			stock_status = "Zero"
		else:
			stock_status = "Healthy"
		page_rows.append({
			"item_code": b.get("item_code") or b.get("item") or "",
			"item_name": b.get("item_name") or b.get("item") or "",
			"warehouse_code": b.get("warehouse_code") or b.get("warehouse") or "",
			"warehouse_name": b.get("warehouse_name") or b.get("warehouse") or "",
			"uom": b.get("uom") or "Nos",
			"qty_on_hand": coerce_quantity_value(qty_raw),
			"reorder_level": coerce_quantity_value(reorder_raw),
			"stock_value": val,
			"stock_status": stock_status,
			"last_movement": str(b.get("last_movement"))[:19] if b.get("last_movement") else "",
		})

	has_more = has_more or (offset + len(page_rows)) < total_rows
	truncated = has_more or offset > 0

	return {
		"columns": columns,
		"rows": page_rows,
		"available": True,
		"pagination": {
			"limit": limit,
			"offset": offset,
			"returned": len(page_rows),
			"total": total_rows,
			"has_more": has_more,
			"strategy": "sql_limit_offset",
			"is_complete": not truncated,
			"truncated": truncated,
		},
		"summary": {
			"total_rows": total_rows,
			"total_skus": total_skus,
			"total_value": total_value,
			"low_stock_count": low_stock_count,
		},
	}


def _report_low_stock_items(
	item: str | None = None,
	warehouse: str | None = None,
	search: str | None = None,
	limit: int = DEFAULT_LEDGER_LIMIT,
	offset: int = 0,
	*,
	include_rows: bool = True,
) -> dict:
	columns = [
		{"key": "item_code", "label": "Item Code"},
		{"key": "item_name", "label": "Item Name"},
		{"key": "warehouse_code", "label": "Warehouse Code"},
		{"key": "uom", "label": "UOM"},
		{"key": "qty_on_hand", "label": "On Hand Qty"},
		{"key": "reorder_level", "label": "Reorder Level"},
		{"key": "shortage_qty", "label": "Shortage Qty"},
		{"key": "last_movement", "label": "Last Movement"},
	]
	empty_pagination = {
		"limit": limit,
		"offset": offset,
		"returned": 0,
		"total": 0,
		"has_more": False,
		"strategy": "sql_limit_offset",
		"is_complete": True,
		"truncated": False,
	}
	if not _inventory_tables_available():
		return {
			"columns": columns,
			"rows": [],
			"available": False,
			"pagination": empty_pagination,
			"summary": {"low_stock_rows": 0, "affected_skus": 0, "total_shortage_qty": 0.0},
		}

	union_sql, union_params = _low_stock_union_sql(item, warehouse, search)
	totals_rows = frappe.db.sql(
		f"""
		SELECT
			COUNT(*) AS low_stock_rows,
			COUNT(DISTINCT ls.item) AS affected_skus,
			COALESCE(SUM(ls.shortage_qty), 0) AS total_shortage_qty
		FROM ({union_sql}) ls
		""",
		tuple(union_params),
		as_dict=True,
	)
	totals = totals_rows[0] if totals_rows else {}
	total_rows = int(totals.get("low_stock_rows") or 0)
	affected_skus = int(totals.get("affected_skus") or 0)
	total_shortage = coerce_quantity_value(round(flt(totals.get("total_shortage_qty"), 6), 6))

	if not include_rows or total_rows == 0:
		has_more = offset < total_rows if not include_rows else False
		truncated = has_more or offset > 0
		return {
			"columns": columns,
			"rows": [],
			"available": True,
			"pagination": {
				"limit": limit,
				"offset": offset,
				"returned": 0,
				"total": total_rows,
				"has_more": has_more,
				"strategy": "sql_limit_offset",
				"is_complete": not truncated,
				"truncated": truncated,
			},
			"summary": {
				"low_stock_rows": total_rows,
				"affected_skus": affected_skus,
				"total_shortage_qty": total_shortage,
			},
		}

	raw_rows = frappe.db.sql(
		f"""
		SELECT
			ls.item,
			ls.item_code,
			ls.item_name,
			ls.warehouse_code,
			ls.uom,
			ls.qty_on_hand,
			ls.reorder_level,
			ls.shortage_qty,
			ls.last_movement
		FROM ({union_sql}) ls
		ORDER BY ls.shortage_qty DESC, ls.item_code ASC, ls.warehouse_code ASC, ls.item ASC
		LIMIT %s OFFSET %s
		""",
		tuple([*union_params, limit + 1, offset]),
		as_dict=True,
	)
	has_more = len(raw_rows) > limit
	page_source = raw_rows[:limit]
	page_rows = [
		{
			"item_code": r.get("item_code") or r.get("item") or "",
			"item_name": r.get("item_name") or "",
			"warehouse_code": r.get("warehouse_code") or "Unassigned",
			"uom": r.get("uom") or "Nos",
			"qty_on_hand": coerce_quantity_value(flt(r.get("qty_on_hand"), 6)),
			"reorder_level": coerce_quantity_value(flt(r.get("reorder_level"), 6)),
			"shortage_qty": coerce_quantity_value(flt(r.get("shortage_qty"), 6)),
			"last_movement": str(r.get("last_movement"))[:19] if r.get("last_movement") else "",
		}
		for r in page_source
	]
	has_more = has_more or (offset + len(page_rows)) < total_rows
	truncated = has_more or offset > 0

	return {
		"columns": columns,
		"rows": page_rows,
		"available": True,
		"pagination": {
			"limit": limit,
			"offset": offset,
			"returned": len(page_rows),
			"total": total_rows,
			"has_more": has_more,
			"strategy": "sql_limit_offset",
			"is_complete": not truncated,
			"truncated": truncated,
		},
		"summary": {
			"low_stock_rows": total_rows,
			"affected_skus": affected_skus,
			"total_shortage_qty": total_shortage,
		},
	}


def _report_stock_ledger(
	from_date: str | None = None,
	to_date: str | None = None,
	item: str | None = None,
	warehouse: str | None = None,
	search: str | None = None,
	limit: int = DEFAULT_LEDGER_LIMIT,
	offset: int = 0,
) -> dict:
	columns = [
		{"key": "posting_datetime", "label": "Posting Time"},
		{"key": "item_code", "label": "Item Code"},
		{"key": "warehouse_code", "label": "Warehouse Code"},
		{"key": "uom", "label": "UOM"},
		{"key": "voucher_doctype", "label": "Voucher Type"},
		{"key": "voucher_name", "label": "Voucher"},
		{"key": "qty_delta", "label": "Qty Change"},
		{"key": "balance_qty_after", "label": "Balance After"},
		{"key": "valuation_rate", "label": "Valuation Rate"},
		{"key": "stock_value_delta", "label": "Value Change"},
		{"key": "is_reversal", "label": "Reversal"},
		{"key": "posted_by", "label": "Posted By"},
		{"key": "remarks", "label": "Remarks"},
	]
	empty_pagination = {
		"limit": limit,
		"offset": offset,
		"returned": 0,
		"has_more": False,
		"strategy": "sql_limit_offset",
		"is_complete": True,
		"truncated": False,
	}
	if not _inventory_tables_available():
		return {
			"columns": columns,
			"rows": [],
			"available": False,
			"pagination": empty_pagination,
			"summary": {"rows_returned": 0, "inward_qty": 0.0, "outward_qty": 0.0, "reversals": 0, "has_more": False},
		}

	filters: list = []
	if item:
		filters.append(["item", "=", item])
	if warehouse:
		filters.append(["warehouse", "=", warehouse])
	if from_date:
		filters.append(["posting_datetime", ">=", f"{from_date} 00:00:00"])
	if to_date:
		filters.append(["posting_datetime", "<", _next_day_start(to_date)])

	or_filters = None
	if search:
		pattern = f"%{search}%"
		or_filters = [
			[SLE_DOCTYPE, "voucher_name", "like", pattern],
			[SLE_DOCTYPE, "voucher_doctype", "like", pattern],
			[SLE_DOCTYPE, "item", "like", pattern],
			[SLE_DOCTYPE, "warehouse", "like", pattern],
			[SLE_DOCTYPE, "remarks", "like", pattern],
		]

	raw_rows = frappe.get_all(
		SLE_DOCTYPE,
		filters=filters,
		or_filters=or_filters,
		fields=[
			"name",
			"posting_datetime",
			"item",
			"warehouse",
			"uom",
			"voucher_doctype",
			"voucher_name",
			"qty_delta",
			"balance_qty_after",
			"valuation_rate",
			"stock_value_delta",
			"is_reversal",
			"reversal_of",
			"posted_by",
			"remarks",
		],
		order_by="posting_datetime desc, creation desc",
		limit_start=offset,
		limit_page_length=limit + 1,
	)
	has_more = len(raw_rows) > limit
	page_rows = raw_rows[:limit]

	used_item_ids = sorted({r.get("item") for r in page_rows if r.get("item")})
	used_wh_ids = sorted({r.get("warehouse") for r in page_rows if r.get("warehouse")})
	item_codes = (
		{
			r.name: r.item_code
			for r in frappe.get_all(
				ITEM_DOCTYPE,
				filters={"name": ["in", used_item_ids]},
				fields=["name", "item_code"],
			)
		}
		if used_item_ids
		else {}
	)
	wh_codes = (
		{
			r.name: r.warehouse_code
			for r in frappe.get_all(
				WAREHOUSE_DOCTYPE,
				filters={"name": ["in", used_wh_ids]},
				fields=["name", "warehouse_code"],
			)
		}
		if used_wh_ids
		else {}
	)

	rows = []
	inward_qty = 0.0
	outward_qty = 0.0
	reversals = 0
	for r in page_rows:
		delta_raw = flt(r.get("qty_delta"), 6)
		if delta_raw > 0:
			inward_qty += delta_raw
		elif delta_raw < 0:
			outward_qty += abs(delta_raw)
		is_rev = bool(int(r.get("is_reversal") or 0))
		if is_rev:
			reversals += 1
		rows.append({
			"posting_datetime": str(r.get("posting_datetime"))[:19] if r.get("posting_datetime") else "",
			"item_code": item_codes.get(r.get("item"), r.get("item") or ""),
			"warehouse_code": wh_codes.get(r.get("warehouse"), r.get("warehouse") or ""),
			"uom": r.get("uom") or "Nos",
			"voucher_doctype": r.get("voucher_doctype") or "",
			"voucher_name": r.get("voucher_name") or "",
			"qty_delta": coerce_quantity_value(delta_raw),
			"balance_qty_after": coerce_quantity_value(flt(r.get("balance_qty_after"), 6)),
			"valuation_rate": flt(r.get("valuation_rate"), 4),
			"stock_value_delta": flt(r.get("stock_value_delta"), 2),
			"is_reversal": "Yes" if is_rev else "No",
			"posted_by": r.get("posted_by") or "",
			"remarks": r.get("remarks") or "",
		})

	truncated = has_more or offset > 0
	return {
		"columns": columns,
		"rows": rows,
		"available": True,
		"pagination": {
			"limit": limit,
			"offset": offset,
			"returned": len(rows),
			"has_more": has_more,
			"strategy": "sql_limit_offset",
			"is_complete": not truncated,
			"truncated": truncated,
		},
		"summary": {
			"rows_returned": len(rows),
			"inward_qty": coerce_quantity_value(round(inward_qty, 6)),
			"outward_qty": coerce_quantity_value(round(outward_qty, 6)),
			"reversals": reversals,
			"has_more": has_more,
		},
	}


@frappe.whitelist(methods=["GET"])
def get_reports_overview(from_date: str | None = None, to_date: str | None = None) -> dict:
	"""Return high-level summary cards across tenant administrative and inventory reports."""
	require_tenant_admin()
	try:
		clean_from, clean_to = _validate_date_range(from_date, to_date)
	except ValueError as exc:
		frappe.throw(_(str(exc)), frappe.ValidationError)

	users_rep = _report_user_directory(clean_from, clean_to)
	apps_rep = _report_app_usage()
	wf_rep = _report_workflow_approvals(clean_from, clean_to)
	sub_rep = _report_subscription_storage()
	bal_rep = _report_stock_balances(include_rows=False)
	low_rep = _report_low_stock_items(include_rows=False)
	ledger_rep = _report_stock_ledger(from_date=clean_from, to_date=clean_to, limit=DEFAULT_LEDGER_LIMIT, offset=0)

	return {
		"catalog": [
			{"id": "user_directory", "title": "User Directory & Status", "summary": users_rep["summary"]},
			{"id": "app_usage", "title": "Application Adoption", "summary": apps_rep["summary"]},
			{"id": "workflow_approvals", "title": "Workflow & Approvals", "summary": wf_rep["summary"]},
			{"id": "subscription_storage", "title": "Subscription & Storage Quota", "summary": sub_rep["summary"]},
		],
		"inventory_catalog": [
			{"id": "stock_balances", "title": "Stock Balances", "summary": bal_rep["summary"]},
			{"id": "low_stock_items", "title": "Low Stock Items", "summary": low_rep["summary"]},
			{"id": "stock_ledger", "title": "Stock Ledger", "summary": ledger_rep["summary"]},
		],
		"default_report": {
			"report_type": "user_directory",
			**users_rep,
			"csv": _build_csv(users_rep["columns"], users_rep["rows"]),
		},
	}


def _resolve_csv_metadata(report_type: str, pagination: dict | None) -> tuple[str, bool, bool]:
	"""Return (csv_scope, csv_is_complete, is_truncated) for a report result."""
	page_meta = pagination or {}
	is_truncated = bool(page_meta.get("truncated"))
	if report_type not in INVENTORY_REPORT_TYPES:
		return "complete", True, False
	has_more = bool(page_meta.get("has_more"))
	offset = int(page_meta.get("offset") or 0)
	is_partial = is_truncated or has_more or offset > 0
	csv_scope = "page" if is_partial else "complete"
	return csv_scope, not is_partial, is_truncated


@frappe.whitelist(methods=["GET"])
def run_report(
	report_type: str = "user_directory",
	from_date: str | None = None,
	to_date: str | None = None,
	status: str | None = None,
	item: str | None = None,
	warehouse: str | None = None,
	search: str | None = None,
	limit: int = DEFAULT_LEDGER_LIMIT,
	offset: int = 0,
) -> dict:
	"""Execute a specific tenant-scoped report and return rows plus sanitized CSV data."""
	require_tenant_admin()

	clean_type = (report_type or "user_directory").strip()
	if clean_type not in VALID_REPORT_TYPES:
		frappe.throw(_("Invalid report type: {0}").format(clean_type))

	try:
		clean_from, clean_to = _validate_date_range(from_date, to_date)
		clean_item = _validate_text_filter(item, "Item filter")
		clean_warehouse = _validate_text_filter(warehouse, "Warehouse filter")
		clean_search = _validate_text_filter(search, "Search filter")
		clean_limit, clean_offset = _validate_pagination(limit, offset)
	except ValueError as exc:
		frappe.throw(_(str(exc)), frappe.ValidationError)

	if clean_type == "user_directory":
		result = _report_user_directory(clean_from, clean_to)
	elif clean_type == "app_usage":
		result = _report_app_usage()
	elif clean_type == "workflow_approvals":
		result = _report_workflow_approvals(clean_from, clean_to, status_filter=(status or "").strip() or None)
	elif clean_type == "subscription_storage":
		result = _report_subscription_storage()
	elif clean_type == "stock_balances":
		result = _report_stock_balances(
			item=clean_item,
			warehouse=clean_warehouse,
			search=clean_search,
			limit=clean_limit,
			offset=clean_offset,
		)
	elif clean_type == "low_stock_items":
		result = _report_low_stock_items(
			item=clean_item,
			warehouse=clean_warehouse,
			search=clean_search,
			limit=clean_limit,
			offset=clean_offset,
		)
	else:
		result = _report_stock_ledger(
			from_date=clean_from,
			to_date=clean_to,
			item=clean_item,
			warehouse=clean_warehouse,
			search=clean_search,
			limit=clean_limit,
			offset=clean_offset,
		)

	csv_scope, csv_is_complete, is_truncated = _resolve_csv_metadata(clean_type, result.get("pagination"))
	return {
		"report_type": clean_type,
		"csv_scope": csv_scope,
		"csv_is_complete": csv_is_complete,
		"is_truncated": is_truncated,
		**result,
		"csv": _build_csv(result["columns"], result["rows"]),
	}
