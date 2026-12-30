"""Workflow Management Center APIs for the Tenant Admin app (/tenant#workflows).

Tenancy: every tenant is its own Frappe site, so all queries here are already
tenant-scoped by the site database. No endpoint accepts a tenant identifier
from the browser. Configuration endpoints require Tenant Admin; approver
endpoints require a tenant member and only ever act on tasks assigned to the
session user.
"""

import json

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, get_datetime, getdate, now_datetime, time_diff_in_hours

from netryx.tenant_api.guards import (
	get_assignable_tenant_roles,
	list_tenant_user_names,
	require_active_entitlement,
	require_tenant_admin,
	require_tenant_member,
)
from netryx.workflow_engine import engine
from netryx.workflow_engine.constants import (
	ACTION_APPROVE,
	ACTION_DELEGATE,
	ACTION_REJECT,
	ACTION_REQUEST_CHANGES,
	CONDITION_FIELD_CANDIDATES,
	CONDITION_FIELDS,
	CONDITION_FIELDTYPES,
	DECISION_ACTIONS,
	DEFINITION_DOCTYPE,
	LOG_DOCTYPE,
	MATRIX_BASES,
	MATRIX_DOCTYPE,
	MODULES,
	NUMERIC_FIELDTYPES,
	OPERATORS,
	PRIORITIES,
	REQUEST_DOCTYPE,
	REQUEST_PENDING,
	TASK_DOCTYPE,
	TASK_OPEN,
	TRIGGER_HINTS,
	TRIGGERS,
)

MAX_PAGE_LENGTH = 100
ESCALATION_ACTIONS = ("Escalated", "Reminder", "Reassigned", "Overdue", "No Approver")
DEFINITION_FIELDS = (
	"workflow_name",
	"description",
	"module",
	"document_type",
	"trigger_event",
	"watch_field",
	"condition_logic",
	"amount_field",
	"stage_source",
	"priority",
	"allow_self_approval",
	"auto_proceed",
	"sla_hours",
	"reminder_interval_hours",
	"escalation_role",
	"escalation_user",
)
STAGE_FIELDS = (
	"stage_name",
	"sequence",
	"approver_role",
	"approver_user",
	"min_approvals",
	"allowed_actions",
	"sla_hours",
	"escalation_role",
	"escalation_user",
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse(value, default=None):
	if value in (None, ""):
		return default
	if isinstance(value, str):
		try:
			return json.loads(value)
		except ValueError:
			frappe.throw(_("Invalid request payload."))
	return value


def _escape_like(value: str) -> str:
	return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _parse_paging_int(value: object, default: int, label: str, minimum: int, maximum: int) -> int:
	if value in (None, ""):
		return default
	if isinstance(value, (bool, float)):
		frappe.throw(_("{0} must be a whole number.").format(label), frappe.ValidationError)
	if isinstance(value, str):
		stripped = value.strip()
		if not stripped:
			return default
		try:
			parsed = int(stripped)
		except ValueError:
			frappe.throw(_("{0} must be a whole number.").format(label), frappe.ValidationError)
	elif isinstance(value, int):
		parsed = value
	else:
		frappe.throw(_("{0} must be a whole number.").format(label), frappe.ValidationError)
	return max(minimum, min(parsed, maximum))


def _paging(page, page_length) -> tuple[int, int, int]:
	length = _parse_paging_int(page_length, 20, "Page length", 1, MAX_PAGE_LENGTH)
	page = _parse_paging_int(page, 1, "Page", 1, 10_000)
	return page, length, (page - 1) * length


def _user_names(users) -> dict:
	users = [u for u in set(users) if u]
	if not users:
		return {}
	rows = frappe.get_all("User", filters={"name": ["in", users]}, fields=["name", "full_name"])
	return {r.name: r.full_name or r.name for r in rows}


def _desk_route(doctype: str, name: str) -> str:
	return f"/desk/{frappe.scrub(doctype).replace('_', '-')}/{name}"


def _ts(value) -> str | None:
	return str(value) if value else None


def _hours_since(value) -> float:
	return round(time_diff_in_hours(now_datetime(), value), 1) if value else 0.0


def _is_overdue(due_on) -> bool:
	return bool(due_on) and get_datetime(due_on) < now_datetime()


def _get_definition(name: str):
	if not name or not frappe.db.exists(DEFINITION_DOCTYPE, name):
		frappe.throw(_("Workflow not found."), frappe.DoesNotExistError)
	doc = frappe.get_doc(DEFINITION_DOCTYPE, name)
	if doc.document_type not in engine.allowed_workflow_doctypes():
		frappe.throw(_("This workflow is not managed by the tenant."), frappe.PermissionError)
	return doc


def _serialize_stage(row) -> dict:
	data = {f: row.get(f) for f in STAGE_FIELDS}
	data["allowed_actions"] = engine._parse_actions(row.allowed_actions) or list(DECISION_ACTIONS)
	data["min_approvals"] = cint(row.min_approvals) or 1
	data["sequence"] = cint(row.sequence)
	data["sla_hours"] = cint(row.sla_hours)
	return data


def _serialize_definition(doc, include_children: bool = True) -> dict:
	data = {f: doc.get(f) for f in DEFINITION_FIELDS}
	data.update(
		name=doc.name,
		status=doc.status,
		creation=_ts(doc.creation),
		modified=_ts(doc.modified),
		activated_on=_ts(doc.activated_on),
		activated_by=doc.activated_by,
		allow_self_approval=cint(doc.allow_self_approval),
		auto_proceed=cint(doc.auto_proceed),
		sla_hours=cint(doc.sla_hours),
		reminder_interval_hours=cint(doc.reminder_interval_hours),
	)
	stages = sorted(doc.stages or [], key=lambda r: cint(r.sequence))
	data["stage_count"] = len(stages)
	data["approvers"] = [s.approver_user or s.approver_role for s in stages]
	if include_children:
		data["stages"] = [_serialize_stage(s) for s in stages]
		data["conditions"] = [
			{"condition_field": c.condition_field, "fieldname": c.fieldname, "operator": c.operator, "value": c.value}
			for c in doc.conditions or []
		]
	return data


def _apply_stages(doc, stages) -> None:
	doc.set("stages", [])
	for idx, row in enumerate(stages or [], start=1):
		row = row or {}
		actions = row.get("allowed_actions")
		doc.append(
			"stages",
			{
				"stage_name": cstr(row.get("stage_name")).strip(),
				"sequence": cint(row.get("sequence")) or idx,
				"approver_role": row.get("approver_role") or None,
				"approver_user": row.get("approver_user") or None,
				"min_approvals": max(1, cint(row.get("min_approvals")) or 1),
				"allowed_actions": "\n".join(actions) if isinstance(actions, list) else cstr(actions),
				"sla_hours": max(0, cint(row.get("sla_hours"))),
				"escalation_role": row.get("escalation_role") or None,
				"escalation_user": row.get("escalation_user") or None,
			},
		)


def _apply_definition_payload(doc, data: dict) -> None:
	for field in DEFINITION_FIELDS:
		if field in data:
			value = data.get(field)
			if field in ("allow_self_approval", "auto_proceed", "sla_hours", "reminder_interval_hours"):
				value = cint(value)
			doc.set(field, value if value not in ("",) else None)
	if "conditions" in data:
		doc.set("conditions", [])
		for row in data.get("conditions") or []:
			doc.append(
				"conditions",
				{
					"condition_field": row.get("condition_field") or "Custom Field",
					"fieldname": cstr(row.get("fieldname")).strip(),
					"operator": row.get("operator") or "=",
					"value": cstr(row.get("value")).strip(),
				},
			)
	if "stages" in data:
		_apply_stages(doc, data.get("stages"))


def _request_row(r, task_map: dict | None = None, names: dict | None = None) -> dict:
	names = names or {}
	my_task = (task_map or {}).get(r.name)
	return {
		"name": r.name,
		"reference_doctype": r.reference_doctype,
		"reference_name": r.reference_name,
		"document_title": r.document_title,
		"document_route": _desk_route(r.reference_doctype, r.reference_name),
		"workflow_name": r.workflow_name,
		"requested_by": r.requested_by,
		"requested_by_name": names.get(r.requested_by, r.requested_by),
		"requested_on": _ts(r.requested_on),
		"amount": flt(r.amount),
		"current_stage": cint(r.current_stage),
		"current_stage_name": r.current_stage_name,
		"total_stages": cint(r.total_stages),
		"pending_hours": _hours_since(r.requested_on),
		"due_on": _ts(r.due_on),
		"is_overdue": r.status == REQUEST_PENDING and _is_overdue(r.due_on),
		"priority": r.priority,
		"status": r.status,
		"my_task": my_task,
	}


def _open_tasks_for(user: str) -> dict:
	rows = frappe.get_all(
		TASK_DOCTYPE,
		filters={"assigned_to": user, "status": TASK_OPEN},
		fields=["name", "approval_request", "allowed_actions", "stage_name", "due_on"],
	)
	return {
		r.approval_request: {
			"name": r.name,
			"stage_name": r.stage_name,
			"allowed_actions": engine._parse_actions(r.allowed_actions),
			"due_on": _ts(r.due_on),
		}
		for r in rows
	}


# ---------------------------------------------------------------------------
# Options & dashboard
# ---------------------------------------------------------------------------


@frappe.whitelist(methods=["GET"])
def get_workflow_options(document_type: str | None = None) -> dict:
	require_tenant_admin()
	allowed = engine.allowed_workflow_doctypes()
	user_names = _user_names(list_tenant_user_names(enabled_only=True))
	result = {
		"document_types": [
			{"name": dt, "module": module, "submittable": cint(frappe.get_meta(dt).is_submittable)}
			for dt, module in sorted(allowed.items())
		],
		"modules": list(MODULES),
		"triggers": [{"value": t, "hint": TRIGGER_HINTS[t]} for t in TRIGGERS],
		"condition_fields": list(CONDITION_FIELDS),
		"operators": list(OPERATORS),
		"actions": list(DECISION_ACTIONS),
		"priorities": list(PRIORITIES),
		"matrix_bases": list(MATRIX_BASES),
		"roles": get_assignable_tenant_roles(),
		"users": [{"name": u, "full_name": n} for u, n in sorted(user_names.items(), key=lambda x: x[1].lower())],
		"fields": [],
		"suggested_fields": {},
	}
	if document_type:
		if document_type not in allowed:
			frappe.throw(_("Document type {0} is not available for tenant workflows.").format(document_type), frappe.PermissionError)
		meta = frappe.get_meta(document_type)
		fields = [
			{"fieldname": df.fieldname, "label": df.label or df.fieldname, "fieldtype": df.fieldtype,
			 "numeric": df.fieldtype in NUMERIC_FIELDTYPES}
			for df in meta.fields
			if df.fieldtype in CONDITION_FIELDTYPES and not df.hidden
		]
		available = {f["fieldname"] for f in fields}
		result["fields"] = fields
		result["suggested_fields"] = {
			label: next((c for c in candidates if c in available), None)
			for label, candidates in CONDITION_FIELD_CANDIDATES.items()
		}
	return result


@frappe.whitelist(methods=["GET"])
def get_workflow_dashboard() -> dict:
	require_tenant_admin()
	definition_counts = {
		r.status: r.count
		for r in frappe.get_all(DEFINITION_DOCTYPE, fields=["status", {"COUNT": "*", "as": "count"}], group_by="status")
	}
	request_counts = {
		r.status: r.count
		for r in frappe.get_all(REQUEST_DOCTYPE, fields=["status", {"COUNT": "*", "as": "count"}], group_by="status")
	}
	now = now_datetime()
	overdue_tasks = frappe.get_all(
		TASK_DOCTYPE,
		filters={"status": TASK_OPEN, "due_on": ["<", now]},
		fields=["name", "approval_request", "reference_doctype", "reference_name", "stage_name", "assigned_to", "due_on"],
		order_by="due_on asc",
	)
	avg = frappe.db.sql(
		f"""select avg(timestampdiff(second, requested_on, completed_on)) from `tab{REQUEST_DOCTYPE}`
		where status='Approved' and completed_on is not null and requested_on is not null"""
	)
	avg_hours = round(flt(avg[0][0]) / 3600, 1) if avg and avg[0][0] is not None else None

	queue = frappe.get_all(
		REQUEST_DOCTYPE,
		filters={"status": REQUEST_PENDING},
		fields=["*"],
		order_by="requested_on asc",
		limit=8,
	)
	recent = frappe.get_all(
		LOG_DOCTYPE,
		fields=["name", "action", "actor", "reference_doctype", "reference_name", "workflow_name", "stage_name", "comments", "creation"],
		order_by="creation desc",
		limit=10,
	)
	names = _user_names(
		[r.requested_by for r in queue] + [r.actor for r in recent] + [t.assigned_to for t in overdue_tasks]
	)
	return {
		"kpis": {
			"total_workflows": sum(definition_counts.values()),
			"active_workflows": definition_counts.get("Active", 0),
			"draft_workflows": definition_counts.get("Draft", 0),
			"inactive_workflows": definition_counts.get("Inactive", 0),
			"pending_approvals": request_counts.get(REQUEST_PENDING, 0),
			"overdue_approvals": len({t.approval_request for t in overdue_tasks}),
			"completed_approvals": request_counts.get("Approved", 0),
			"avg_approval_hours": avg_hours,
		},
		"status_summary": [
			{"status": s, "count": request_counts.get(s, 0)}
			for s in ("Pending", "Approved", "Rejected", "Changes Requested", "Cancelled")
		],
		"pending_queue": [_request_row(r, names=names) for r in queue],
		"overdue_tasks": [
			{
				"task": t.name,
				"approval_request": t.approval_request,
				"reference_doctype": t.reference_doctype,
				"reference_name": t.reference_name,
				"stage_name": t.stage_name,
				"assigned_to": t.assigned_to,
				"assigned_to_name": names.get(t.assigned_to, t.assigned_to),
				"overdue_hours": _hours_since(t.due_on),
			}
			for t in overdue_tasks[:8]
		],
		"recent_activity": [
			{**r, "creation": _ts(r.creation), "actor_name": names.get(r.actor, r.actor)} for r in recent
		],
	}


# ---------------------------------------------------------------------------
# Workflow definitions
# ---------------------------------------------------------------------------


@frappe.whitelist(methods=["GET"])
def get_workflow_definitions(
	search: str | None = None,
	status: str | None = None,
	module: str | None = None,
	document_type: str | None = None,
	page: int = 1,
	page_length: int = 20,
) -> dict:
	require_tenant_admin()
	page, length, start = _paging(page, page_length)
	allowed = list(engine.allowed_workflow_doctypes())
	filters: dict = {"document_type": ["in", allowed or ["__none__"]]}
	if status:
		filters["status"] = status
	if module:
		filters["module"] = module
	if document_type:
		filters["document_type"] = document_type
	or_filters = None
	if search and search.strip():
		term = f"%{search.strip()}%"
		or_filters = {"workflow_name": ["like", term], "document_type": ["like", term], "description": ["like", term]}

	total = len(frappe.get_all(DEFINITION_DOCTYPE, filters=filters, or_filters=or_filters, pluck="name"))
	names = frappe.get_all(
		DEFINITION_DOCTYPE,
		filters=filters,
		or_filters=or_filters,
		pluck="name",
		order_by="modified desc",
		start=start,
		page_length=length,
	)
	pending = {
		r.workflow_definition: r.count
		for r in frappe.get_all(
			REQUEST_DOCTYPE,
			filters={"status": REQUEST_PENDING, "workflow_definition": ["in", names or ["__none__"]]},
			fields=["workflow_definition", {"COUNT": "*", "as": "count"}],
			group_by="workflow_definition",
		)
	}
	rows = []
	for name in names:
		item = _serialize_definition(frappe.get_doc(DEFINITION_DOCTYPE, name), include_children=False)
		item["pending_requests"] = pending.get(name, 0)
		rows.append(item)
	return {"rows": rows, "total": total, "page": page, "page_length": length}


@frappe.whitelist(methods=["GET"])
def get_workflow_definition(name: str) -> dict:
	require_tenant_admin()
	return _serialize_definition(_get_definition(name))


@frappe.whitelist(methods=["POST"])
def create_workflow(data: dict | str | None = None, activate: int = 0) -> dict:
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="create workflows")
	data = _parse(data, {}) or {}
	doc = frappe.new_doc(DEFINITION_DOCTYPE)
	_apply_definition_payload(doc, data)
	doc.status = "Active" if cint(activate) else "Draft"
	doc.insert(ignore_permissions=True)
	engine.log_event("Definition Created", definition=doc, new_status=doc.status)
	if doc.status == "Active":
		engine.log_event("Activated", definition=doc, previous_status="Draft", new_status="Active")
	return _serialize_definition(doc)


@frappe.whitelist(methods=["POST"])
def update_workflow(name: str, data: dict | str | None = None, activate: int = 0) -> dict:
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="update workflows")
	data = _parse(data, {}) or {}
	doc = _get_definition(name)
	previous = doc.status
	_apply_definition_payload(doc, data)
	if cint(activate):
		doc.status = "Active"
	doc.save(ignore_permissions=True)
	engine.log_event("Definition Updated", definition=doc, previous_status=previous, new_status=doc.status)
	if previous != doc.status:
		engine.log_event("Activated", definition=doc, previous_status=previous, new_status=doc.status)
	return _serialize_definition(doc)


@frappe.whitelist(methods=["POST"])
def activate_workflow(name: str) -> dict:
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="activate workflows")
	doc = _get_definition(name)
	if doc.status == "Active":
		return _serialize_definition(doc)
	previous = doc.status
	doc.status = "Active"
	doc.save(ignore_permissions=True)
	engine.log_event("Activated", definition=doc, previous_status=previous, new_status="Active")
	return _serialize_definition(doc)


@frappe.whitelist(methods=["POST"])
def deactivate_workflow(name: str) -> dict:
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="deactivate workflows")
	doc = _get_definition(name)
	if doc.status != "Active":
		frappe.throw(_("Only active workflows can be deactivated."))
	doc.status = "Inactive"
	doc.save(ignore_permissions=True)
	engine.log_event(
		"Deactivated",
		definition=doc,
		previous_status="Active",
		new_status="Inactive",
		comments=_("Requests already in progress continue with their recorded stages."),
	)
	return _serialize_definition(doc)


@frappe.whitelist(methods=["POST"])
def duplicate_workflow(name: str) -> dict:
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="duplicate workflows")
	source = _get_definition(name)
	base = _("Copy of {0}").format(source.workflow_name)
	new_name, n = base, 2
	while frappe.db.exists(DEFINITION_DOCTYPE, {"workflow_name": new_name}):
		new_name, n = f"{base} ({n})", n + 1
	doc = frappe.copy_doc(source)
	doc.workflow_name = new_name
	doc.status = "Draft"
	doc.activated_on = None
	doc.activated_by = None
	doc.insert(ignore_permissions=True)
	engine.log_event("Definition Created", definition=doc, new_status="Draft", comments=_("Duplicated from {0}").format(source.workflow_name))
	return _serialize_definition(doc)


@frappe.whitelist(methods=["POST"])
def delete_workflow(name: str) -> dict:
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="delete workflows")
	doc = _get_definition(name)
	if doc.status != "Draft":
		frappe.throw(_("Only draft workflows can be deleted."))
	engine.log_event("Deleted", definition=doc, previous_status="Draft")
	frappe.delete_doc(DEFINITION_DOCTYPE, doc.name, ignore_permissions=True)
	return {"name": name, "deleted": True}


# ---------------------------------------------------------------------------
# Approval matrix
# ---------------------------------------------------------------------------


@frappe.whitelist(methods=["GET"])
def get_approval_matrix(document_type: str | None = None) -> dict:
	require_tenant_admin()
	allowed = engine.allowed_workflow_doctypes()
	filters = {"document_type": ["in", list(allowed) or ["__none__"]]}
	if document_type:
		filters["document_type"] = document_type
	rules = []
	for name in frappe.get_all(MATRIX_DOCTYPE, filters=filters, pluck="name", order_by="document_type asc, rule_order asc, min_value asc"):
		rule = frappe.get_doc(MATRIX_DOCTYPE, name)
		rules.append(
			{
				"name": rule.name,
				"document_type": rule.document_type,
				"rule_name": rule.rule_name,
				"enabled": cint(rule.enabled),
				"rule_order": cint(rule.rule_order),
				"basis": rule.basis,
				"basis_field": rule.basis_field,
				"min_value": flt(rule.min_value),
				"max_value": flt(rule.max_value),
				"stages": [_serialize_stage(s) for s in sorted(rule.stages, key=lambda r: cint(r.sequence))],
			}
		)
	users_of_matrix = frappe.get_all(
		DEFINITION_DOCTYPE,
		filters={"stage_source": "Approval Matrix"},
		fields=["name", "workflow_name", "document_type", "status"],
	)
	return {"rules": rules, "workflows_using_matrix": users_of_matrix}


@frappe.whitelist(methods=["POST"])
def update_approval_matrix(document_type: str, rules: list | str | None = None) -> dict:
	"""Replace the matrix rules of one document type (all-or-nothing)."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="update approval matrix rules")
	if document_type not in engine.allowed_workflow_doctypes():
		frappe.throw(_("Document type {0} is not available for tenant workflows.").format(document_type), frappe.PermissionError)
	rules = _parse(rules, []) or []
	if not isinstance(rules, list):
		frappe.throw(_("Invalid matrix payload."))

	for name in frappe.get_all(MATRIX_DOCTYPE, filters={"document_type": document_type}, pluck="name"):
		frappe.delete_doc(MATRIX_DOCTYPE, name, ignore_permissions=True, force=True)

	saved = []
	for idx, row in enumerate(rules, start=1):
		doc = frappe.new_doc(MATRIX_DOCTYPE)
		doc.document_type = document_type
		doc.rule_name = cstr(row.get("rule_name")).strip() or _("Rule {0}").format(idx)
		doc.enabled = cint(row.get("enabled", 1))
		doc.rule_order = cint(row.get("rule_order")) or idx * 10
		doc.basis = row.get("basis") or "Amount"
		doc.basis_field = cstr(row.get("basis_field")).strip()
		doc.min_value = flt(row.get("min_value"))
		doc.max_value = flt(row.get("max_value"))
		_apply_stages(doc, row.get("stages"))
		doc.insert(ignore_permissions=True)
		saved.append(doc.name)

	engine.clear_definition_cache()
	frappe.get_doc(
		{
			"doctype": LOG_DOCTYPE,
			"action": "Matrix Updated",
			"actor": frappe.session.user,
			"reference_doctype": document_type,
			"comments": _("{0} rule(s) saved").format(len(saved)),
		}
	).insert(ignore_permissions=True)
	return get_approval_matrix(document_type)


# ---------------------------------------------------------------------------
# Approver inbox
# ---------------------------------------------------------------------------


@frappe.whitelist(methods=["GET"])
def get_pending_approvals(
	search: str | None = None,
	document_type: str | None = None,
	priority: str | None = None,
	page: int = 1,
	page_length: int = 20,
) -> dict:
	"""Admin: every pending request. Staff: only requests with a task assigned to them."""
	ctx = require_tenant_member()
	user = ctx["user"]
	page, length, start = _paging(page, page_length)
	my_tasks = _open_tasks_for(user)

	filters: dict = {"status": REQUEST_PENDING}
	if ctx["role_mode"] == "staff":
		filters["name"] = ["in", list(my_tasks) or ["__none__"]]
	if document_type:
		filters["reference_doctype"] = document_type
	if priority:
		filters["priority"] = priority
	or_filters = None
	if search and search.strip():
		term = f"%{search.strip()}%"
		or_filters = {"reference_name": ["like", term], "document_title": ["like", term], "workflow_name": ["like", term], "name": ["like", term]}

	total = len(frappe.get_all(REQUEST_DOCTYPE, filters=filters, or_filters=or_filters, pluck="name"))
	rows = frappe.get_all(
		REQUEST_DOCTYPE,
		filters=filters,
		or_filters=or_filters,
		fields=["*"],
		order_by="requested_on asc",
		start=start,
		page_length=length,
	)
	names = _user_names([r.requested_by for r in rows])
	return {
		"rows": [_request_row(r, my_tasks, names) for r in rows],
		"total": total,
		"page": page,
		"page_length": length,
		"can_view_all": ctx["role_mode"] != "staff",
	}


MY_TASK_BUCKETS = {
	"pending": {"status": TASK_OPEN},
	"overdue": {"status": TASK_OPEN},
	"completed": {"status": ["in", ["Approved", "Changes Requested", "Skipped"]]},
	"rejected": {"status": "Rejected"},
	"delegated": {"status": ["in", ["Delegated", "Reassigned"]]},
}


@frappe.whitelist(methods=["GET"])
def get_my_tasks(bucket: str = "pending", page: int = 1, page_length: int = 20) -> dict:
	"""Tasks assigned to the session user only (plus tasks delegated to them)."""
	ctx = require_tenant_member()
	user = ctx["user"]
	bucket = bucket if bucket in MY_TASK_BUCKETS else "pending"
	page, length, start = _paging(page, page_length)
	now = now_datetime()

	def _filters(name):
		f = {"assigned_to": user, **MY_TASK_BUCKETS[name]}
		if name == "overdue":
			f["due_on"] = ["<", now]
		return f

	counts = {name: frappe.db.count(TASK_DOCTYPE, _filters(name)) for name in MY_TASK_BUCKETS}
	counts["delegated"] += frappe.db.count(TASK_DOCTYPE, {"delegated_from": user, "assigned_to": ["!=", user]})
	if bucket == "delegated":
		rows = frappe.get_all(
			TASK_DOCTYPE,
			or_filters=[
				[TASK_DOCTYPE, "delegated_from", "=", user],
				[TASK_DOCTYPE, "assigned_to", "=", user],
			],
			filters={"status": ["in", ["Delegated", "Reassigned", TASK_OPEN, "Approved", "Rejected", "Changes Requested"]]},
			fields=["*"],
			order_by="modified desc",
			start=start,
			page_length=length,
		)
		rows = [r for r in rows if r.delegated_from == user or r.status in ("Delegated", "Reassigned")]
	else:
		rows = frappe.get_all(
			TASK_DOCTYPE,
			filters=_filters(bucket),
			fields=["*"],
			order_by="due_on asc" if bucket in ("pending", "overdue") else "acted_on desc",
			start=start,
			page_length=length,
		)
	request_info = {
		r.name: r
		for r in frappe.get_all(
			REQUEST_DOCTYPE,
			filters={"name": ["in", [t.approval_request for t in rows] or ["__none__"]]},
			fields=["name", "status", "amount", "priority", "requested_by", "document_title", "current_stage"],
		)
	}
	names = _user_names([t.delegated_from for t in rows] + [t.assigned_to for t in rows] + [r.requested_by for r in request_info.values()])
	items = []
	for t in rows:
		req = request_info.get(t.approval_request) or frappe._dict()
		actionable = (
			t.status == TASK_OPEN
			and t.assigned_to == user
			and req.status == REQUEST_PENDING
			and cint(req.current_stage) == cint(t.stage_number)
		)
		items.append(
			{
				"name": t.name,
				"approval_request": t.approval_request,
				"reference_doctype": t.reference_doctype,
				"reference_name": t.reference_name,
				"document_title": req.document_title,
				"document_route": _desk_route(t.reference_doctype, t.reference_name),
				"workflow_name": t.workflow_name,
				"stage_name": t.stage_name,
				"status": t.status,
				"request_status": req.status,
				"amount": flt(req.amount),
				"priority": req.priority,
				"requested_by": req.requested_by,
				"requested_by_name": names.get(req.requested_by, req.requested_by),
				"assigned_to": t.assigned_to,
				"assigned_to_name": names.get(t.assigned_to, t.assigned_to),
				"delegated_from": t.delegated_from,
				"delegated_from_name": names.get(t.delegated_from, t.delegated_from),
				"is_escalation": cint(t.is_escalation),
				"due_on": _ts(t.due_on),
				"is_overdue": t.status == TASK_OPEN and _is_overdue(t.due_on),
				"acted_on": _ts(t.acted_on),
				"comments": t.comments,
				"assigned_on": _ts(t.creation),
				"actionable": actionable,
				"allowed_actions": engine._parse_actions(t.allowed_actions) if actionable else [],
			}
		)
	return {"rows": items, "counts": counts, "bucket": bucket, "total": counts.get(bucket, len(items)), "page": page, "page_length": length}


@frappe.whitelist(methods=["GET"])
def get_approval_detail(name: str) -> dict:
	ctx = require_tenant_member()
	user = ctx["user"]
	if not name or not frappe.db.exists(REQUEST_DOCTYPE, name):
		frappe.throw(_("Approval request not found."), frappe.DoesNotExistError)
	request = frappe.get_doc(REQUEST_DOCTYPE, name)
	involved = request.requested_by == user or frappe.db.exists(
		TASK_DOCTYPE, {"approval_request": name, "assigned_to": user}
	) or frappe.db.exists(TASK_DOCTYPE, {"approval_request": name, "delegated_from": user})
	if ctx["role_mode"] == "staff" and not involved:
		frappe.throw(_("You are not involved in this approval."), frappe.PermissionError)

	tasks = frappe.get_all(TASK_DOCTYPE, filters={"approval_request": name}, fields=["*"], order_by="creation asc")
	logs = frappe.get_all(
		LOG_DOCTYPE,
		filters={"approval_request": name},
		fields=["action", "actor", "stage_name", "previous_status", "new_status", "comments", "target_user", "creation"],
		order_by="creation asc",
	)
	names = _user_names([t.assigned_to for t in tasks] + [l.actor for l in logs] + [l.target_user for l in logs] + [request.requested_by])
	stages = []
	for idx, stage in enumerate(engine._stages(request), start=1):
		stage_tasks = [t for t in tasks if cint(t.stage_number) == idx]
		if request.status == REQUEST_PENDING and idx == cint(request.current_stage):
			state = "In Progress"
		elif idx < cint(request.current_stage) or (request.status == "Approved"):
			state = "Approved"
		elif idx == cint(request.current_stage):
			state = request.status
		else:
			state = "Waiting"
		stages.append(
			{
				**stage,
				"number": idx,
				"state": state,
				"tasks": [
					{
						"name": t.name,
						"assigned_to": t.assigned_to,
						"assigned_to_name": names.get(t.assigned_to, t.assigned_to),
						"status": t.status,
						"acted_on": _ts(t.acted_on),
						"comments": t.comments,
						"is_escalation": cint(t.is_escalation),
						"delegated_from": t.delegated_from,
						"due_on": _ts(t.due_on),
					}
					for t in stage_tasks
				],
			}
		)
	my_task = _open_tasks_for(user).get(name)
	todo_detail = None
	if request.reference_doctype == "ToDo" and request.reference_name and frappe.db.exists("ToDo", request.reference_name):
		from netryx.tenant_api.workspace import _split_todo_description

		todo_doc = frappe.db.get_value(
			"ToDo",
			request.reference_name,
			["name", "description", "priority", "date", "status", "owner", "allocated_to"],
			as_dict=True,
		)
		if todo_doc:
			subj, body = _split_todo_description(todo_doc.get("description"))
			owner_names = _user_names([todo_doc.get("owner"), todo_doc.get("allocated_to")])
			todo_detail = {
				"name": todo_doc.get("name"),
				"subject": subj or todo_doc.get("name"),
				"description": body,
				"priority": todo_doc.get("priority") or "Medium",
				"due_date": str(todo_doc["date"]) if todo_doc.get("date") else "",
				"status": todo_doc.get("status") or "",
				"owner": todo_doc.get("owner") or "",
				"owner_name": owner_names.get(todo_doc.get("owner"), todo_doc.get("owner") or ""),
				"allocated_to": todo_doc.get("allocated_to") or "",
				"allocated_to_name": owner_names.get(todo_doc.get("allocated_to"), todo_doc.get("allocated_to") or ""),
			}

	return {
		"request": _request_row(request, {name: my_task} if my_task else {}, names)
		| {
			"watch_field": request.watch_field,
			"previous_value": request.previous_value,
			"proposed_value": request.proposed_value,
			"final_comment": request.final_comment,
			"completed_on": _ts(request.completed_on),
			"escalation_level": cint(request.escalation_level),
			"trigger_event": request.trigger_event,
		},
		"stages": stages,
		"history": [
			{**l, "creation": _ts(l.creation), "actor_name": names.get(l.actor, l.actor),
			 "target_user_name": names.get(l.target_user, l.target_user)}
			for l in logs
		],
		"is_admin": ctx["role_mode"] != "staff",
		"todo_detail": todo_detail,
	}


@frappe.whitelist(methods=["GET"])
def get_delegate_candidates(task: str) -> dict:
	ctx = require_tenant_member()
	if not isinstance(task, str) or not task.strip():
		frappe.throw(_("Approval task ID is required."), frappe.ValidationError)
	task = task.strip()
	if not frappe.db.exists(TASK_DOCTYPE, {"name": task, "assigned_to": ctx["user"], "status": TASK_OPEN}):
		if ctx["role_mode"] == "staff":
			frappe.throw(_("This approval task is not assigned to you."), frappe.PermissionError)
	request_name = frappe.db.get_value(TASK_DOCTYPE, task, "approval_request")
	if not request_name:
		frappe.throw(_("Approval task not found."), frappe.DoesNotExistError)
	requested_by, allow_self = frappe.db.get_value(REQUEST_DOCTYPE, request_name, ["requested_by", "allow_self_approval"])
	busy = set(frappe.get_all(TASK_DOCTYPE, filters={"approval_request": request_name, "status": TASK_OPEN}, pluck="assigned_to"))
	exclude = busy | {ctx["user"]} | (set() if cint(allow_self) else {requested_by})
	users = [u for u in list_tenant_user_names(enabled_only=True) if u not in exclude]
	names = _user_names(users)
	return {"users": [{"name": u, "full_name": names.get(u, u)} for u in users]}


def _decide(task: str, action: str, comment: str | None, delegate_to: str | None = None) -> dict:
	ctx = require_tenant_member()
	require_active_entitlement(ctx, action="act on workflow approvals")
	result = engine.act_on_task(task, action, comment, delegate_to)
	return result


@frappe.whitelist(methods=["POST"])
def approve_workflow(task: str, comment: str | None = None) -> dict:
	return _decide(task, ACTION_APPROVE, comment)


@frappe.whitelist(methods=["POST"])
def reject_workflow(task: str, comment: str | None = None) -> dict:
	return _decide(task, ACTION_REJECT, comment)


@frappe.whitelist(methods=["POST"])
def request_workflow_changes(task: str, comment: str | None = None) -> dict:
	return _decide(task, ACTION_REQUEST_CHANGES, comment)


@frappe.whitelist(methods=["POST"])
def delegate_workflow(task: str, delegate_to: str, comment: str | None = None) -> dict:
	return _decide(task, ACTION_DELEGATE, comment, delegate_to)


# ---------------------------------------------------------------------------
# History & escalations (Tenant Admin)
# ---------------------------------------------------------------------------


@frappe.whitelist(methods=["GET"])
def get_workflow_history(
	search: str | None = None,
	action: str | None = None,
	document_type: str | None = None,
	from_date: str | None = None,
	to_date: str | None = None,
	page: int = 1,
	page_length: int = 25,
) -> dict:
	ctx = require_tenant_admin()
	is_super = isinstance(ctx, dict) and ctx.get("role_mode") == "super"
	page, length, start = _paging(page, page_length)

	clean_action = ""
	if action is not None:
		if not isinstance(action, str):
			frappe.throw(_("Action filter must be plain text."), frappe.ValidationError)
		clean_action = action.strip()
		if len(clean_action) > 60:
			frappe.throw(_("Action filter must be 60 characters or fewer."), frappe.ValidationError)

	clean_doctype = ""
	if document_type is not None:
		if not isinstance(document_type, str):
			frappe.throw(_("Document type filter must be plain text."), frappe.ValidationError)
		clean_doctype = document_type.strip()
		if len(clean_doctype) > 140:
			frappe.throw(_("Document type filter must be 140 characters or fewer."), frappe.ValidationError)

	parsed_from = None
	if from_date not in (None, ""):
		if not isinstance(from_date, str):
			frappe.throw(_("Invalid from_date value."), frappe.ValidationError)
		try:
			parsed_from = getdate(from_date)
		except Exception:
			frappe.throw(_("Invalid from_date value."), frappe.ValidationError)

	parsed_to = None
	if to_date not in (None, ""):
		if not isinstance(to_date, str):
			frappe.throw(_("Invalid to_date value."), frappe.ValidationError)
		try:
			parsed_to = getdate(to_date)
		except Exception:
			frappe.throw(_("Invalid to_date value."), frappe.ValidationError)

	if parsed_from and parsed_to and parsed_from > parsed_to:
		frappe.throw(_("From date cannot be after to date."), frappe.ValidationError)

	clean_search = ""
	if search is not None:
		if not isinstance(search, str):
			frappe.throw(_("Search filter must be plain text."), frappe.ValidationError)
		clean_search = search.strip()
		if len(clean_search) > 120:
			frappe.throw(_("Search filter must be 120 characters or fewer."), frappe.ValidationError)

	tenant_users: list[str] | None = None
	tenant_user_set: set[str] | None = None
	if not is_super:
		tenant_users = list_tenant_user_names(enabled_only=False)
		tenant_user_set = set(tenant_users)
		if not tenant_users:
			return {"rows": [], "total": 0, "page": page, "page_length": length, "actions": []}

	filters: list = []
	if tenant_users is not None:
		filters.append([LOG_DOCTYPE, "actor", "in", tenant_users])
	if clean_action:
		filters.append([LOG_DOCTYPE, "action", "=", clean_action])
	if clean_doctype:
		filters.append([LOG_DOCTYPE, "reference_doctype", "=", clean_doctype])
	if parsed_from:
		filters.append([LOG_DOCTYPE, "creation", ">=", f"{parsed_from} 00:00:00"])
	if parsed_to:
		filters.append([LOG_DOCTYPE, "creation", "<=", f"{parsed_to} 23:59:59"])

	or_filters = None
	if clean_search:
		term = f"%{_escape_like(clean_search)}%"
		or_filters = {
			"reference_name": ["like", term],
			"workflow_name": ["like", term],
			"approval_request": ["like", term],
			"comments": ["like", term],
			"actor": ["like", term],
		}

	count_rows = frappe.get_all(
		LOG_DOCTYPE,
		filters=filters,
		or_filters=or_filters,
		fields=[{"COUNT": "name", "as": "total"}],
		limit_page_length=1,
	)
	total = cint(count_rows[0].get("total")) if count_rows else 0
	rows = frappe.get_all(
		LOG_DOCTYPE,
		filters=filters,
		or_filters=or_filters,
		fields=["name", "action", "actor", "approval_request", "workflow_name", "reference_doctype", "reference_name",
				"stage_name", "previous_status", "new_status", "target_user", "comments", "creation"],
		order_by="creation desc",
		start=start,
		page_length=length,
	)
	if tenant_user_set is not None:
		rows = [r for r in rows if r.actor in tenant_user_set]
	visible_target_users = [
		r.target_user
		for r in rows
		if r.target_user and (tenant_user_set is None or r.target_user in tenant_user_set)
	]
	names = _user_names([r.actor for r in rows] + visible_target_users)
	action_filters = [[LOG_DOCTYPE, "actor", "in", tenant_users]] if tenant_users is not None else []
	actions = frappe.get_all(LOG_DOCTYPE, filters=action_filters, pluck="action", distinct=True, order_by="action asc")
	serialized_rows = []
	for r in rows:
		target_visible = bool(
			r.target_user and (tenant_user_set is None or r.target_user in tenant_user_set)
		)
		serialized_rows.append({
			**r,
			"creation": _ts(r.creation),
			"actor_name": names.get(r.actor, r.actor),
			"target_user": r.target_user if target_visible else None,
			"target_user_name": names.get(r.target_user, r.target_user) if target_visible else None,
		})
	return {
		"rows": serialized_rows,
		"total": total,
		"page": page,
		"page_length": length,
		"actions": actions,
	}


@frappe.whitelist(methods=["GET"])
def get_escalations() -> dict:
	require_tenant_admin()
	now = now_datetime()
	overdue = frappe.get_all(
		TASK_DOCTYPE,
		filters={"status": TASK_OPEN, "due_on": ["<", now]},
		fields=["name", "approval_request", "reference_doctype", "reference_name", "stage_name", "assigned_to",
				"due_on", "escalation_raised", "is_escalation", "workflow_name"],
		order_by="due_on asc",
		limit=100,
	)
	pending = frappe.get_all(REQUEST_DOCTYPE, filters={"status": REQUEST_PENDING}, fields=["*"])
	staffed = set(
		frappe.get_all(TASK_DOCTYPE, filters={"status": TASK_OPEN, "approval_request": ["in", [p.name for p in pending] or ["__none__"]]}, pluck="approval_request")
	)
	unassigned = [p for p in pending if p.name not in staffed]
	history = frappe.get_all(
		LOG_DOCTYPE,
		filters={"action": ["in", list(ESCALATION_ACTIONS)]},
		fields=["name", "action", "actor", "approval_request", "reference_doctype", "reference_name", "stage_name",
				"target_user", "comments", "creation"],
		order_by="creation desc",
		limit=50,
	)
	rules = frappe.get_all(
		DEFINITION_DOCTYPE,
		filters={"status": "Active"},
		fields=["name", "workflow_name", "document_type", "sla_hours", "reminder_interval_hours", "escalation_role", "escalation_user"],
		order_by="workflow_name asc",
	)
	names = _user_names(
		[t.assigned_to for t in overdue] + [h.actor for h in history] + [h.target_user for h in history]
		+ [p.requested_by for p in unassigned] + [r.escalation_user for r in rules]
	)
	return {
		"overdue": [
			{
				**t,
				"due_on": _ts(t.due_on),
				"overdue_hours": _hours_since(t.due_on),
				"assigned_to_name": names.get(t.assigned_to, t.assigned_to),
				"escalation_raised": cint(t.escalation_raised),
				"is_escalation": cint(t.is_escalation),
			}
			for t in overdue
		],
		"unassigned": [_request_row(p, names=names) for p in unassigned],
		"history": [
			{**h, "creation": _ts(h.creation), "actor_name": names.get(h.actor, h.actor),
			 "target_user_name": names.get(h.target_user, h.target_user)}
			for h in history
		],
		"rules": [{**r, "escalation_user_name": names.get(r.escalation_user, r.escalation_user)} for r in rules],
		"users": [{"name": u, "full_name": n} for u, n in _user_names(list_tenant_user_names(enabled_only=True)).items()],
	}


@frappe.whitelist(methods=["POST"])
def reassign_approval(to_user: str, comment: str, task: str | None = None, request: str | None = None) -> dict:
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="reassign workflow approvals")
	return engine.reassign(task, request, to_user, comment)


@frappe.whitelist(methods=["POST"])
def run_escalation_check() -> dict:
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="run workflow escalations")
	return engine.run_escalations()
