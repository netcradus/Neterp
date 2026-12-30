"""Core of the Netryx workflow engine.

Responsibilities:
- validate workflow definitions and approval matrix rules,
- decide whether a business document needs approval (document event hooks),
- run approval requests through their stages (approve / reject / request changes / delegate),
- escalate overdue tasks (never approving anything automatically),
- write an append-only approval log for every decision.

Every function here trusts only the server-side session user. Callers in
``netryx.tenant_api.workflow_center`` perform the role checks for the HTTP APIs.
"""

import json

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, cstr, flt, get_datetime, now_datetime, time_diff_in_hours

from netryx.tenant_api.guards import (
	PROTECTED_PLATFORM_ROLES,
	get_assignable_tenant_roles,
	list_tenant_user_names,
)
from netryx.workflow_engine.constants import (
	ACTION_APPROVE,
	ACTION_DELEGATE,
	ACTION_REJECT,
	ACTION_REQUEST_CHANGES,
	ACTIVE_DOCTYPES_CACHE_KEY,
	COMMENT_REQUIRED_ACTIONS,
	CONDITION_FIELDTYPES,
	DECISION_ACTIONS,
	DEFINITION_DOCTYPE,
	ENGINE_DOCTYPES,
	LOG_DOCTYPE,
	MATRIX_DOCTYPE,
	NUMERIC_FIELDTYPES,
	NUMERIC_OPERATORS,
	OPERATORS,
	REQUEST_APPROVED,
	REQUEST_CANCELLED,
	REQUEST_CHANGES,
	REQUEST_DOCTYPE,
	REQUEST_PENDING,
	REQUEST_REJECTED,
	SUBMIT_TRIGGERS,
	TASK_DOCTYPE,
	TASK_OPEN,
	TRIGGERS,
	VALUE_CHANGE_TRIGGER,
	WORKFLOW_DOCTYPE_MODULES,
)


class ApprovalRequiredError(frappe.ValidationError):
	"""Raised when a document action is blocked until approval completes."""


# ---------------------------------------------------------------------------
# Registry helpers
# ---------------------------------------------------------------------------


def allowed_workflow_doctypes() -> dict[str, str]:
	"""Business DocTypes installed on this site that may carry a tenant workflow -> module."""
	registry = dict(WORKFLOW_DOCTYPE_MODULES)
	# Tests register a throwaway submittable DocType through this flag.
	registry.update(frappe.flags.get("netryx_extra_workflow_doctypes") or {})
	return {dt: module for dt, module in registry.items() if frappe.db.exists("DocType", dt)}


def clear_definition_cache() -> None:
	frappe.cache.delete_value(ACTIVE_DOCTYPES_CACHE_KEY)


def get_active_doctypes() -> set[str]:
	"""DocTypes with at least one Active definition (cached; checked on every document save)."""

	def _load():
		if not frappe.db.table_exists(DEFINITION_DOCTYPE):
			return []
		return frappe.get_all(DEFINITION_DOCTYPE, filters={"status": "Active"}, pluck="document_type", distinct=True)

	return set(frappe.cache.get_value(ACTIVE_DOCTYPES_CACHE_KEY, generator=_load) or [])


def _field_meta(doctype: str, fieldname: str):
	meta = frappe.get_meta(doctype)
	df = meta.get_field(fieldname)
	if df:
		return df
	if fieldname in ("name", "owner", "modified_by"):
		return frappe._dict(fieldname=fieldname, fieldtype="Data", label=fieldname.title())
	return None


def tenant_users_with_role(role: str) -> list[str]:
	if not role:
		return []
	tenant_users = list_tenant_user_names(enabled_only=True)
	if not tenant_users:
		return []
	return sorted(
		set(
			frappe.get_all(
				"Has Role",
				filters={"parenttype": "User", "role": role, "parent": ["in", tenant_users]},
				pluck="parent",
			)
		)
	)


def is_enabled_tenant_user(user: str) -> bool:
	return bool(user) and user in set(list_tenant_user_names(enabled_only=True))


# ---------------------------------------------------------------------------
# Validation of configuration
# ---------------------------------------------------------------------------


def _validate_role(role: str, label: str) -> None:
	if not role:
		return
	if role in PROTECTED_PLATFORM_ROLES or role not in get_assignable_tenant_roles():
		frappe.throw(_("{0}: role {1} is not a tenant role.").format(label, role), frappe.PermissionError)


def _validate_user(user: str, label: str) -> None:
	if user and not is_enabled_tenant_user(user):
		frappe.throw(_("{0}: {1} is not an active user of this tenant.").format(label, user))


def _parse_actions(raw) -> list[str]:
	if isinstance(raw, list | tuple):
		items = raw
	else:
		items = cstr(raw).replace(",", "\n").split("\n")
	actions = []
	for item in items:
		item = cstr(item).strip()
		if item and item not in actions:
			actions.append(item)
	return actions


def validate_stage_rows(rows, label: str, required: bool) -> None:
	"""Validate and normalise stage child rows in place (sequence 1..n, clean action list)."""
	if required and not rows:
		frappe.throw(_("{0}: add at least one approval stage.").format(label))

	ordered = sorted(rows, key=lambda r: (cint(r.sequence) or 9999, r.idx or 0))
	for position, row in enumerate(ordered, start=1):
		row_label = _("{0}, stage {1}").format(label, position)
		row.sequence = position
		row.stage_name = cstr(row.stage_name).strip()
		if not row.stage_name:
			frappe.throw(_("{0}: stage name is required.").format(row_label))
		if not row.approver_role and not row.approver_user:
			frappe.throw(_("{0}: choose an approver role or a specific approver.").format(row_label))
		_validate_role(row.approver_role, row_label)
		_validate_user(row.approver_user, row_label)
		_validate_role(row.escalation_role, row_label)
		_validate_user(row.escalation_user, row_label)
		if cint(row.min_approvals) < 1:
			row.min_approvals = 1
		if cint(row.sla_hours) < 0:
			frappe.throw(_("{0}: SLA hours cannot be negative.").format(row_label))
		actions = _parse_actions(row.allowed_actions) or list(DECISION_ACTIONS)
		unknown = [a for a in actions if a not in DECISION_ACTIONS]
		if unknown:
			frappe.throw(_("{0}: unknown approval action {1}.").format(row_label, ", ".join(unknown)))
		if ACTION_APPROVE not in actions or ACTION_REJECT not in actions:
			frappe.throw(_("{0}: Approve and Reject must always be allowed.").format(row_label))
		row.allowed_actions = "\n".join(a for a in DECISION_ACTIONS if a in actions)
	for position, row in enumerate(ordered, start=1):
		row.idx = position


def validate_definition(doc, for_activation: bool) -> None:
	doc.workflow_name = cstr(doc.workflow_name).strip()
	if not doc.workflow_name:
		frappe.throw(_("Workflow name is required."))

	allowed = allowed_workflow_doctypes()
	if doc.document_type not in allowed:
		frappe.throw(
			_("Document type {0} is not available for tenant workflows.").format(doc.document_type),
			frappe.PermissionError,
		)
	if not doc.module:
		doc.module = allowed[doc.document_type]
	if doc.trigger_event not in TRIGGERS:
		frappe.throw(_("Unknown workflow trigger {0}.").format(doc.trigger_event))

	meta = frappe.get_meta(doc.document_type)
	if doc.trigger_event in SUBMIT_TRIGGERS and not meta.is_submittable:
		frappe.throw(
			_("{0} documents are not submitted, so trigger {1} cannot apply. Use On Value Change.").format(
				doc.document_type, doc.trigger_event
			)
		)
	if doc.trigger_event == VALUE_CHANGE_TRIGGER:
		if not doc.watch_field:
			frappe.throw(_("Choose the field whose change needs approval."))
		if not _field_meta(doc.document_type, doc.watch_field):
			frappe.throw(_("Field {0} does not exist on {1}.").format(doc.watch_field, doc.document_type))
	else:
		doc.watch_field = None

	if doc.amount_field:
		df = _field_meta(doc.document_type, doc.amount_field)
		if not df or df.fieldtype not in NUMERIC_FIELDTYPES:
			frappe.throw(_("Amount field {0} must be a numeric field of {1}.").format(doc.amount_field, doc.document_type))

	for row in doc.conditions or []:
		row_label = _("Condition {0}").format(row.idx)
		df = _field_meta(doc.document_type, row.fieldname)
		if not df or df.fieldtype not in CONDITION_FIELDTYPES:
			frappe.throw(_("{0}: field {1} cannot be used on {2}.").format(row_label, row.fieldname, doc.document_type))
		if row.operator not in OPERATORS:
			frappe.throw(_("{0}: unknown operator {1}.").format(row_label, row.operator))
		if row.operator in NUMERIC_OPERATORS:
			try:
				float(cstr(row.value).strip())
			except ValueError:
				frappe.throw(_("{0}: a number is required for operator {1}.").format(row_label, row.operator))
		elif row.operator not in ("is set", "is not set") and cstr(row.value).strip() == "":
			frappe.throw(_("{0}: a value is required.").format(row_label))

	for fieldname in ("sla_hours", "reminder_interval_hours"):
		if cint(doc.get(fieldname)) < 0:
			frappe.throw(_("{0} cannot be negative.").format(doc.meta.get_label(fieldname)))
	_validate_role(doc.escalation_role, _("Escalation"))
	_validate_user(doc.escalation_user, _("Escalation"))

	if doc.stage_source == "Approval Matrix":
		validate_stage_rows(doc.stages or [], _("Workflow"), required=False)
		if for_activation and not frappe.db.exists(
			MATRIX_DOCTYPE, {"document_type": doc.document_type, "enabled": 1}
		):
			frappe.throw(_("Add at least one enabled approval matrix rule for {0} first.").format(doc.document_type))
	else:
		validate_stage_rows(doc.stages or [], _("Workflow"), required=for_activation)

	if for_activation:
		previous = doc.get_doc_before_save()
		if not previous or previous.status != "Active" or not doc.activated_on:
			doc.activated_on = now_datetime()
			doc.activated_by = frappe.session.user


def validate_matrix_rule(doc) -> None:
	doc.rule_name = cstr(doc.rule_name).strip()
	if not doc.rule_name:
		frappe.throw(_("Rule name is required."))
	if doc.document_type not in allowed_workflow_doctypes():
		frappe.throw(_("Document type {0} is not available for tenant workflows.").format(doc.document_type), frappe.PermissionError)
	df = _field_meta(doc.document_type, doc.basis_field)
	if not df or df.fieldtype not in NUMERIC_FIELDTYPES:
		frappe.throw(_("{0}: threshold field {1} must be a numeric field of {2}.").format(doc.rule_name, doc.basis_field, doc.document_type))
	if flt(doc.min_value) < 0 or flt(doc.max_value) < 0:
		frappe.throw(_("{0}: thresholds cannot be negative.").format(doc.rule_name))
	if flt(doc.max_value) and flt(doc.max_value) < flt(doc.min_value):
		frappe.throw(_("{0}: 'To Value' must be greater than 'From Value'.").format(doc.rule_name))
	validate_stage_rows(doc.stages or [], doc.rule_name, required=True)

	if not doc.enabled:
		return
	others = frappe.get_all(
		MATRIX_DOCTYPE,
		filters={
			"document_type": doc.document_type,
			"basis_field": doc.basis_field,
			"enabled": 1,
			"name": ["!=", doc.name or ""],
		},
		fields=["rule_name", "min_value", "max_value"],
	)
	lo, hi = flt(doc.min_value), flt(doc.max_value) or float("inf")
	for other in others:
		o_lo, o_hi = flt(other.min_value), flt(other.max_value) or float("inf")
		if lo <= o_hi and o_lo <= hi:
			frappe.throw(_("{0} overlaps the threshold range of {1}.").format(doc.rule_name, other.rule_name))


# ---------------------------------------------------------------------------
# Matching documents to definitions
# ---------------------------------------------------------------------------


def _as_number(value):
	try:
		return float(value)
	except (TypeError, ValueError):
		return None


def evaluate_condition(doc, row) -> bool:
	actual = doc.get(row.fieldname)
	op = row.operator
	expected = cstr(row.value).strip()
	if op == "is set":
		return actual not in (None, "", 0)
	if op == "is not set":
		return actual in (None, "", 0)
	if op in NUMERIC_OPERATORS:
		a, b = flt(actual), flt(expected)
		return {">": a > b, ">=": a >= b, "<": a < b, "<=": a <= b}[op]
	if op in ("in", "not in"):
		options = {v.strip().lower() for v in expected.split(",") if v.strip()}
		found = cstr(actual).strip().lower() in options
		return found if op == "in" else not found
	a_num, b_num = _as_number(actual), _as_number(expected)
	if a_num is not None and b_num is not None:
		equal = a_num == b_num
	else:
		equal = cstr(actual).strip().lower() == expected.lower()
	return equal if op == "=" else not equal


def conditions_match(definition, doc) -> bool:
	rows = definition.conditions or []
	if not rows:
		return True
	results = (evaluate_condition(doc, row) for row in rows)
	return any(results) if definition.condition_logic == "Any" else all(results)


def find_definition(doc, triggers: tuple[str, ...]):
	"""Most specific Active definition for this document and trigger family, or None."""
	names = frappe.get_all(
		DEFINITION_DOCTYPE,
		filters={"status": "Active", "document_type": doc.doctype, "trigger_event": ["in", list(triggers)]},
		pluck="name",
		order_by="activated_on desc",
	)
	candidates = []
	for name in names:
		definition = frappe.get_doc(DEFINITION_DOCTYPE, name)
		if definition.trigger_event == VALUE_CHANGE_TRIGGER and not doc.has_value_changed(definition.watch_field):
			continue
		if conditions_match(definition, doc):
			candidates.append(definition)
	if not candidates:
		return None
	return max(candidates, key=lambda d: len(d.conditions or []))


def _stage_snapshot(row, definition) -> dict:
	return {
		"sequence": cint(row.sequence),
		"stage_name": row.stage_name,
		"approver_role": row.approver_role or "",
		"approver_user": row.approver_user or "",
		"min_approvals": max(1, cint(row.min_approvals)),
		"allowed_actions": _parse_actions(row.allowed_actions) or list(DECISION_ACTIONS),
		"sla_hours": cint(row.sla_hours) or cint(definition.sla_hours),
		"escalation_role": row.escalation_role or definition.escalation_role or "",
		"escalation_user": row.escalation_user or definition.escalation_user or "",
	}


def matching_matrix_rule(doctype: str, doc):
	rules = frappe.get_all(
		MATRIX_DOCTYPE,
		filters={"document_type": doctype, "enabled": 1},
		fields=["name", "basis_field", "min_value", "max_value"],
		order_by="rule_order asc, min_value asc",
	)
	for rule in rules:
		value = flt(doc.get(rule.basis_field))
		if value >= flt(rule.min_value) and (not flt(rule.max_value) or value <= flt(rule.max_value)):
			return frappe.get_doc(MATRIX_DOCTYPE, rule.name)
	return None


def resolve_stages(definition, doc) -> tuple[list[dict], str | None]:
	"""Stage snapshot for a new request, and the matrix rule used (if any)."""
	if definition.stage_source == "Approval Matrix":
		rule = matching_matrix_rule(definition.document_type, doc)
		if not rule:
			return [], None
		return [_stage_snapshot(r, definition) for r in sorted(rule.stages, key=lambda r: cint(r.sequence))], rule.name
	return [_stage_snapshot(r, definition) for r in sorted(definition.stages, key=lambda r: cint(r.sequence))], None


# ---------------------------------------------------------------------------
# Logging and notifications
# ---------------------------------------------------------------------------


def log_event(action: str, request=None, task=None, definition=None, **kw) -> None:
	entry = {
		"doctype": LOG_DOCTYPE,
		"action": action,
		"actor": kw.pop("actor", None) or frappe.session.user,
	}
	if request is not None:
		entry.update(
			approval_request=request.name,
			workflow_definition=request.workflow_definition,
			workflow_name=request.workflow_name,
			reference_doctype=request.reference_doctype,
			reference_name=request.reference_name,
			stage_name=request.current_stage_name,
		)
	if task is not None:
		entry.update(approval_task=task.name, stage_name=task.stage_name)
	if definition is not None:
		entry.update(
			workflow_definition=definition.name,
			workflow_name=definition.workflow_name,
			reference_doctype=definition.document_type,
		)
	entry.update({k: v for k, v in kw.items() if v is not None})
	frappe.get_doc(entry).insert(ignore_permissions=True)


def notify(users, subject: str, request) -> None:
	"""In-app notification (Notification Log) for each user; never blocks the workflow."""
	if not frappe.db.table_exists("Notification Log"):
		return
	for user in {u for u in users if u}:
		try:
			frappe.get_doc(
				{
					"doctype": "Notification Log",
					"for_user": user,
					"from_user": frappe.session.user,
					"type": "Alert",
					"subject": subject,
					"document_type": request.reference_doctype,
					"document_name": request.reference_name,
				}
			).insert(ignore_permissions=True)
		except Exception:
			frappe.log_error("Netryx workflow notification failed")


def _describe(request) -> str:
	return f"{request.reference_doctype} {request.reference_name}"


# ---------------------------------------------------------------------------
# Request lifecycle
# ---------------------------------------------------------------------------


def _stages(request) -> list[dict]:
	return json.loads(request.stages_json or "[]")


def _lock(doctype: str, name: str) -> None:
	if doctype not in ENGINE_DOCTYPES:
		frappe.throw(_("Invalid workflow engine DocType lock target."), frappe.PermissionError)
	frappe.db.sql(f"select name from `tab{doctype}` where name=%s for update", name)


def _eligible_users(stage: dict, request, exclude: set[str]) -> list[str]:
	if stage.get("approver_user"):
		users = [stage["approver_user"]] if is_enabled_tenant_user(stage["approver_user"]) else []
	else:
		users = tenant_users_with_role(stage.get("approver_role"))
	if not cint(request.allow_self_approval):
		exclude = exclude | {request.requested_by}
	return [u for u in users if u not in exclude]


def _escalation_targets(stage: dict, request, exclude: set[str]) -> list[str]:
	users = []
	if stage.get("escalation_user") and is_enabled_tenant_user(stage["escalation_user"]):
		users.append(stage["escalation_user"])
	users += tenant_users_with_role(stage.get("escalation_role"))
	if not cint(request.allow_self_approval):
		exclude = exclude | {request.requested_by}
	return [u for u in dict.fromkeys(users) if u not in exclude]


def _new_task(request, stage: dict, user: str, **extra):
	due_on = add_to_date(now_datetime(), hours=stage["sla_hours"]) if stage.get("sla_hours") else None
	task = frappe.get_doc(
		{
			"doctype": TASK_DOCTYPE,
			"approval_request": request.name,
			"reference_doctype": request.reference_doctype,
			"reference_name": request.reference_name,
			"workflow_name": request.workflow_name,
			"stage_number": request.current_stage,
			"stage_name": stage["stage_name"],
			"assigned_to": user,
			"assigned_role": stage.get("approver_role") or None,
			"status": TASK_OPEN,
			"allowed_actions": "\n".join(stage["allowed_actions"]),
			"due_on": due_on,
			**extra,
		}
	)
	task.insert(ignore_permissions=True)
	return task


def _start_stage(request, stage_number: int) -> None:
	stage = _stages(request)[stage_number - 1]
	request.current_stage = stage_number
	request.current_stage_name = stage["stage_name"]
	request.due_on = add_to_date(now_datetime(), hours=stage["sla_hours"]) if stage.get("sla_hours") else None

	users = _eligible_users(stage, request, exclude=set())
	escalated = False
	if not users:
		users = _escalation_targets(stage, request, exclude=set())
		escalated = bool(users)
	request.stage_required_approvals = min(stage["min_approvals"], len(users)) if users else stage["min_approvals"]
	request.save(ignore_permissions=True)

	if not users:
		log_event(
			"No Approver",
			request=request,
			new_status=REQUEST_PENDING,
			comments=_("No active approver for stage {0}; a Tenant Admin must reassign it.").format(stage["stage_name"]),
		)
		return

	for user in users:
		_new_task(request, stage, user, is_escalation=1 if escalated else 0)
	if escalated:
		log_event("Escalated", request=request, comments=_("No regular approver available; routed to escalation contacts."))
	notify(users, _("Approval needed: {0} ({1})").format(_describe(request), stage["stage_name"]), request)


def start_request(doc, definition, stages: list[dict], extra: dict | None = None):
	"""Create a Pending approval request for doc and open its first stage."""
	amount = flt(doc.get(definition.amount_field)) if definition.amount_field else 0
	request = frappe.get_doc(
		{
			"doctype": REQUEST_DOCTYPE,
			"workflow_definition": definition.name,
			"workflow_name": definition.workflow_name,
			"trigger_event": definition.trigger_event,
			"reference_doctype": doc.doctype,
			"reference_name": doc.name,
			"document_title": cstr(doc.get_title() if hasattr(doc, "get_title") else doc.name)[:140],
			"status": REQUEST_PENDING,
			"requested_by": frappe.session.user,
			"requested_on": now_datetime(),
			"amount": amount,
			"priority": definition.priority or "Normal",
			"total_stages": len(stages),
			"current_stage": 0,
			"allow_self_approval": cint(definition.allow_self_approval),
			"auto_proceed": cint(definition.auto_proceed),
			"reminder_interval_hours": cint(definition.reminder_interval_hours),
			"stages_json": json.dumps(stages),
			**(extra or {}),
		}
	)
	request.insert(ignore_permissions=True)
	log_event("Submitted", request=request, previous_status="Draft", new_status=REQUEST_PENDING)
	_start_stage(request, 1)
	return request


def _close_open_tasks(request, status: str, except_task: str | None = None) -> None:
	for name in frappe.get_all(
		TASK_DOCTYPE,
		filters={"approval_request": request.name, "status": TASK_OPEN, "name": ["!=", except_task or ""]},
		pluck="name",
	):
		frappe.db.set_value(TASK_DOCTYPE, name, "status", status, update_modified=True)


def _apply_final_approval(request) -> None:
	"""Let the business document proceed now that every stage approved it."""
	if not cint(request.auto_proceed):
		return
	if not frappe.db.exists(request.reference_doctype, request.reference_name):
		return
	frappe.db.savepoint("netryx_wf_apply")
	try:
		doc = frappe.get_doc(request.reference_doctype, request.reference_name)
		doc.flags.netryx_approval_applied = True
		doc.flags.ignore_permissions = True
		if request.reference_doctype == "ToDo":
			doc.status = "Open"
			doc.save(ignore_permissions=True)
			log_event("Change Applied", request=request, comments="ToDo activated after approval")
		elif request.trigger_event == VALUE_CHANGE_TRIGGER and request.watch_field:
			doc.set(request.watch_field, request.proposed_value)
			doc.save()
			log_event("Change Applied", request=request, comments=f"{request.watch_field} = {request.proposed_value}")
		elif request.trigger_event in SUBMIT_TRIGGERS and doc.docstatus == 0:
			doc.submit()
			log_event("Document Submitted", request=request)
	except Exception as exc:
		frappe.db.rollback(save_point="netryx_wf_apply")
		frappe.clear_last_message()
		frappe.message_log = []
		log_event(
			"Proceed Failed",
			request=request,
			comments=_("Approved, but the document could not proceed automatically: {0}").format(cstr(exc)[:300]),
		)


def _finish(request, status: str, comment: str | None = None) -> None:
	previous = request.status
	request.status = status
	request.completed_on = now_datetime()
	request.due_on = None
	if comment:
		request.final_comment = comment
	request.save(ignore_permissions=True)
	_close_open_tasks(request, "Skipped" if status == REQUEST_APPROVED else "Cancelled")
	log_event(status, request=request, previous_status=previous, new_status=status, comments=comment)
	reason_note = f" — Reason: {comment[:140]}" if (status == REQUEST_REJECTED and comment) else ""
	notify([request.requested_by], _("{0}: {1}{2}").format(_describe(request), status, reason_note), request)
	if status == REQUEST_APPROVED:
		_apply_final_approval(request)


def _load_task_for_action(task_name: str, actor: str):
	if not task_name or not frappe.db.exists(TASK_DOCTYPE, task_name):
		frappe.throw(_("Approval task not found."), frappe.DoesNotExistError)
	request_name = frappe.db.get_value(TASK_DOCTYPE, task_name, "approval_request")
	# Lock request then task: concurrent actions on the same request serialise here.
	_lock(REQUEST_DOCTYPE, request_name)
	_lock(TASK_DOCTYPE, task_name)
	task = frappe.get_doc(TASK_DOCTYPE, task_name)
	request = frappe.get_doc(REQUEST_DOCTYPE, request_name)

	if task.assigned_to != actor:
		frappe.throw(_("This approval task is not assigned to you."), frappe.PermissionError)
	if task.status != TASK_OPEN:
		frappe.throw(_("This task was already actioned ({0}).").format(task.status))
	if request.status != REQUEST_PENDING:
		frappe.throw(_("This approval request is already {0}.").format(request.status))
	if cint(task.stage_number) != cint(request.current_stage):
		frappe.throw(_("This task belongs to a stage that is no longer active."))
	if not is_enabled_tenant_user(actor):
		frappe.throw(_("Only active tenant users can act on approvals."), frappe.PermissionError)
	if actor == request.requested_by and not cint(request.allow_self_approval):
		frappe.throw(_("You cannot approve a transaction you requested."), frappe.PermissionError)
	return task, request


def act_on_task(task_name: str, action: str, comment: str | None = None, delegate_to: str | None = None) -> dict:
	"""Apply one approver decision. Raises on any invalid transition; caller's transaction rolls back."""
	actor = frappe.session.user
	comment = cstr(comment).strip()
	if action not in DECISION_ACTIONS:
		frappe.throw(_("Unknown approval action {0}.").format(action))
	if action in COMMENT_REQUIRED_ACTIONS and not comment:
		frappe.throw(_("A comment is required to {0}.").format(action.lower()))

	task, request = _load_task_for_action(task_name, actor)
	if action not in _parse_actions(task.allowed_actions):
		frappe.throw(_("{0} is not allowed at stage {1}.").format(action, task.stage_name))

	previous_status = request.status
	task.acted_by = actor
	task.acted_on = now_datetime()
	task.comments = comment or None

	if action == ACTION_DELEGATE:
		delegate_to = cstr(delegate_to).strip()
		stage = _stages(request)[cint(request.current_stage) - 1]
		if not delegate_to or delegate_to == actor:
			frappe.throw(_("Choose another user to delegate to."))
		if not is_enabled_tenant_user(delegate_to):
			frappe.throw(_("{0} is not an active user of this tenant.").format(delegate_to))
		if delegate_to == request.requested_by and not cint(request.allow_self_approval):
			frappe.throw(_("A request cannot be delegated to the person who raised it."))
		if frappe.db.exists(TASK_DOCTYPE, {"approval_request": request.name, "status": TASK_OPEN, "assigned_to": delegate_to}):
			frappe.throw(_("{0} already has an open task for this request.").format(delegate_to))
		task.status = "Delegated"
		task.save(ignore_permissions=True)
		new_task = _new_task(request, stage, delegate_to, delegated_from=actor, due_on=task.due_on)
		log_event("Delegated", request=request, task=task, target_user=delegate_to, comments=comment,
			previous_status=previous_status, new_status=previous_status)
		notify([delegate_to], _("Approval delegated to you: {0}").format(_describe(request)), request)
		return {"request": request.name, "status": request.status, "task": new_task.name}

	if action == ACTION_APPROVE:
		task.status = "Approved"
		task.save(ignore_permissions=True)
		approvals = frappe.db.count(
			TASK_DOCTYPE,
			{"approval_request": request.name, "stage_number": request.current_stage, "status": "Approved"},
		)
		log_event("Approved", request=request, task=task, comments=comment or None,
			previous_status=previous_status, new_status=previous_status)
		if approvals >= cint(request.stage_required_approvals or 1):
			_close_open_tasks(request, "Skipped")
			if cint(request.current_stage) >= cint(request.total_stages):
				_finish(request, REQUEST_APPROVED, comment or None)
			else:
				log_event("Stage Completed", request=request, comments=request.current_stage_name)
				_start_stage(request, cint(request.current_stage) + 1)
		return {"request": request.name, "status": request.status, "stage": request.current_stage_name}

	if action == ACTION_REJECT:
		task.status = "Rejected"
		task.save(ignore_permissions=True)
		_finish(request, REQUEST_REJECTED, comment)
	else:  # Request Changes
		task.status = "Changes Requested"
		task.save(ignore_permissions=True)
		_finish(request, REQUEST_CHANGES, comment)
	return {"request": request.name, "status": request.status}


def reassign(task_name: str | None, request_name: str | None, to_user: str, comment: str) -> dict:
	"""Tenant Admin reassignment of an open task, or assignment of an unstaffed stage."""
	comment = cstr(comment).strip()
	if not comment:
		frappe.throw(_("A reason is required to reassign an approval."))
	if not is_enabled_tenant_user(to_user):
		frappe.throw(_("{0} is not an active user of this tenant.").format(to_user))

	if task_name:
		if not frappe.db.exists(TASK_DOCTYPE, task_name):
			frappe.throw(_("Approval task not found."), frappe.DoesNotExistError)
		request_name = frappe.db.get_value(TASK_DOCTYPE, task_name, "approval_request")
	if not request_name or not frappe.db.exists(REQUEST_DOCTYPE, request_name):
		frappe.throw(_("Approval request not found."), frappe.DoesNotExistError)

	_lock(REQUEST_DOCTYPE, request_name)
	request = frappe.get_doc(REQUEST_DOCTYPE, request_name)
	if request.status != REQUEST_PENDING:
		frappe.throw(_("Only pending approvals can be reassigned."))
	if to_user == request.requested_by and not cint(request.allow_self_approval):
		frappe.throw(_("An approval cannot be assigned to the person who requested it."))
	if frappe.db.exists(TASK_DOCTYPE, {"approval_request": request.name, "status": TASK_OPEN, "assigned_to": to_user}):
		frappe.throw(_("{0} already has an open task for this request.").format(to_user))

	stage = _stages(request)[cint(request.current_stage) - 1]
	extra = {}
	if task_name:
		_lock(TASK_DOCTYPE, task_name)
		task = frappe.get_doc(TASK_DOCTYPE, task_name)
		if task.status != TASK_OPEN or cint(task.stage_number) != cint(request.current_stage):
			frappe.throw(_("Only open tasks of the current stage can be reassigned."))
		task.status = "Reassigned"
		task.acted_by = frappe.session.user
		task.acted_on = now_datetime()
		task.comments = comment
		task.save(ignore_permissions=True)
		extra = {"delegated_from": task.assigned_to, "due_on": task.due_on}
	else:
		if frappe.db.exists(TASK_DOCTYPE, {"approval_request": request.name, "status": TASK_OPEN}):
			frappe.throw(_("Choose the open task to reassign."))
		request.stage_required_approvals = 1
		request.save(ignore_permissions=True)
		task = None
	new_task = _new_task(request, stage, to_user, **extra)
	log_event("Reassigned", request=request, task=task, target_user=to_user, comments=comment)
	notify([to_user], _("Approval assigned to you: {0}").format(_describe(request)), request)
	return {"request": request.name, "task": new_task.name}


def cancel_requests_for(doctype: str, name: str, reason: str) -> None:
	for request_name in frappe.get_all(
		REQUEST_DOCTYPE,
		filters={"reference_doctype": doctype, "reference_name": name, "status": REQUEST_PENDING},
		pluck="name",
	):
		request = frappe.get_doc(REQUEST_DOCTYPE, request_name)
		request.status = REQUEST_CANCELLED
		request.completed_on = now_datetime()
		request.save(ignore_permissions=True)
		_close_open_tasks(request, "Cancelled")
		log_event("Cancelled", request=request, previous_status=REQUEST_PENDING, new_status=REQUEST_CANCELLED, comments=reason)


# ---------------------------------------------------------------------------
# Escalations (scheduler) - reminders and escalation only, never approval
# ---------------------------------------------------------------------------


def run_escalations() -> dict:
	now = now_datetime()
	summary = {"reminders": 0, "escalated": 0, "overdue_without_target": 0}
	open_tasks = frappe.get_all(
		TASK_DOCTYPE,
		filters={"status": TASK_OPEN},
		fields=["name", "approval_request", "due_on", "escalation_raised", "last_reminder_on", "creation"],
	)
	for row in open_tasks:
		request = frappe.get_doc(REQUEST_DOCTYPE, row.approval_request)
		if request.status != REQUEST_PENDING:
			continue
		task = frappe.get_doc(TASK_DOCTYPE, row.name)

		interval = cint(request.reminder_interval_hours)
		last = task.last_reminder_on or task.creation
		if interval and time_diff_in_hours(now, last) >= interval:
			task.last_reminder_on = now
			task.save(ignore_permissions=True)
			notify([task.assigned_to], _("Reminder: approval pending for {0}").format(_describe(request)), request)
			log_event("Reminder", request=request, task=task, target_user=task.assigned_to, actor="Administrator")
			summary["reminders"] += 1

		if not task.due_on or get_datetime(task.due_on) > now or cint(task.escalation_raised):
			continue
		task.escalation_raised = 1
		task.save(ignore_permissions=True)
		stage = _stages(request)[cint(request.current_stage) - 1]
		busy = set(
			frappe.get_all(TASK_DOCTYPE, filters={"approval_request": request.name, "status": TASK_OPEN}, pluck="assigned_to")
		)
		targets = _escalation_targets(stage, request, exclude=busy)
		overdue_hours = round(time_diff_in_hours(now, task.due_on), 1)
		if not targets:
			log_event("Overdue", request=request, task=task, actor="Administrator",
				comments=_("Overdue by {0}h; no escalation contact configured.").format(overdue_hours))
			summary["overdue_without_target"] += 1
			continue
		request.escalation_level = cint(request.escalation_level) + 1
		request.save(ignore_permissions=True)
		for user in targets:
			_new_task(request, stage, user, is_escalation=1, escalated_from_task=task.name)
			log_event("Escalated", request=request, task=task, target_user=user, actor="Administrator",
				comments=_("Overdue by {0}h; escalated from {1}.").format(overdue_hours, task.assigned_to))
		notify(targets, _("Escalated approval: {0}").format(_describe(request)), request)
		summary["escalated"] += 1
	return summary


def scheduled_escalation_check() -> None:
	if not frappe.db.table_exists(TASK_DOCTYPE):
		return
	run_escalations()
	frappe.db.commit()


# ---------------------------------------------------------------------------
# Document event hooks (registered for "*" in hooks.py)
# ---------------------------------------------------------------------------


def _engine_applies(doc) -> bool:
	if doc.doctype in ENGINE_DOCTYPES or doc.flags.get("netryx_approval_applied"):
		return False
	if frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_patch or frappe.flags.in_import:
		return False
	try:
		return doc.doctype in get_active_doctypes()
	except Exception:
		return False


def _latest_request(doc, definition_name: str):
	return frappe.get_all(
		REQUEST_DOCTYPE,
		filters={"reference_doctype": doc.doctype, "reference_name": doc.name, "workflow_definition": definition_name},
		fields=["name", "status", "amount", "trigger_event"],
		order_by="creation desc",
		limit=1,
	)


def _create_and_block(doc, definition, stages, extra: dict, message: str):
	"""Record a new request, then refuse the action.

	The refusal rolls back the surrounding transaction in a web request, so the
	request is re-created after the rollback (and committed) from the same data.
	"""
	request = start_request(doc, definition, stages, extra)
	snapshot = {"doctype": doc.doctype, "name": doc.name, "definition": definition.name, "extra": extra}

	def _recreate():
		if frappe.flags.in_test:
			return
		if not frappe.db.exists(snapshot["doctype"], snapshot["name"]):
			return
		if frappe.db.exists(
			REQUEST_DOCTYPE,
			{"reference_doctype": snapshot["doctype"], "reference_name": snapshot["name"], "status": REQUEST_PENDING},
		):
			return
		saved = frappe.get_doc(snapshot["doctype"], snapshot["name"])
		if snapshot["extra"].get("watch_field"):
			# Evaluate amount/title against the change that was proposed, not the stored value.
			saved.set(snapshot["extra"]["watch_field"], snapshot["extra"]["proposed_value"])
		defn = frappe.get_doc(DEFINITION_DOCTYPE, snapshot["definition"])
		start_request(saved, defn, stages, snapshot["extra"])
		frappe.db.commit()

	frappe.db.after_rollback.add(_recreate)
	frappe.throw(message.format(request.name), ApprovalRequiredError, title=_("Approval Required"))


def on_document_validate(doc, method=None) -> None:
	"""Gate On Value Change workflows: the watched field may change only after approval."""
	if doc.is_new() or not _engine_applies(doc):
		return
	definition = find_definition(doc, (VALUE_CHANGE_TRIGGER,))
	if not definition:
		return
	field = definition.watch_field
	pending = frappe.db.get_value(
		REQUEST_DOCTYPE,
		{"reference_doctype": doc.doctype, "reference_name": doc.name, "status": REQUEST_PENDING, "watch_field": field},
		"name",
	)
	if pending:
		frappe.throw(
			_("A change to {0} is already awaiting approval ({1}).").format(doc.meta.get_label(field), pending),
			ApprovalRequiredError,
			title=_("Approval Pending"),
		)
	stages, rule = resolve_stages(definition, doc)
	if not stages:
		return
	before = doc.get_doc_before_save()
	extra = {
		"watch_field": field,
		"previous_value": cstr(before.get(field)) if before else "",
		"proposed_value": cstr(doc.get(field)),
	}
	_create_and_block(
		doc,
		definition,
		stages,
		extra,
		_("Changing {0} requires approval. Approval request {{0}} has been raised; the change is applied once it is approved.").format(
			doc.meta.get_label(field)
		),
	)


def on_document_before_submit(doc, method=None) -> None:
	"""Gate submit-style workflows: a document is submitted only once its request is approved."""
	if not _engine_applies(doc):
		return
	definition = find_definition(doc, SUBMIT_TRIGGERS)
	if not definition:
		return
	latest = _latest_request(doc, definition.name)
	if latest:
		row = latest[0]
		if row.status == REQUEST_APPROVED:
			current = flt(doc.get(definition.amount_field)) if definition.amount_field else 0
			if not definition.amount_field or current <= flt(row.amount):
				return
		elif row.status == REQUEST_PENDING:
			frappe.throw(
				_("{0} is awaiting approval ({1}) and cannot be submitted yet.").format(doc.name, row.name),
				ApprovalRequiredError,
				title=_("Approval Pending"),
			)
		elif row.status == REQUEST_REJECTED:
			frappe.throw(
				_("{0} was rejected in approval {1} and cannot proceed.").format(doc.name, row.name),
				ApprovalRequiredError,
				title=_("Approval Rejected"),
			)
	stages, rule = resolve_stages(definition, doc)
	if not stages:
		return
	_create_and_block(
		doc,
		definition,
		stages,
		{},
		_("{0} needs approval before it can be submitted. Approval request {{0}} has been raised.").format(doc.name),
	)


def _may_have_requests(doctype: str) -> bool:
	if doctype in ENGINE_DOCTYPES:
		return False
	registry = set(WORKFLOW_DOCTYPE_MODULES) | set(frappe.flags.get("netryx_extra_workflow_doctypes") or {})
	return doctype in registry and frappe.db.table_exists(REQUEST_DOCTYPE)


def on_document_trash(doc, method=None) -> None:
	if _may_have_requests(doc.doctype):
		cancel_requests_for(doc.doctype, doc.name, _("Document deleted."))


def on_document_cancel(doc, method=None) -> None:
	if _may_have_requests(doc.doctype):
		cancel_requests_for(doc.doctype, doc.name, _("Document cancelled."))
