"""Legacy Tenant Workflow APIs backed by Frappe Workflow & Workflow Action.

DEPRECATED: New Tenant Admin UI uses ``netryx.tenant_api.workflow_center`` exclusively.
Kept for backwards compatibility with existing callers/tests.
"""

import frappe
from frappe import _
from frappe.model.workflow import apply_workflow, get_transitions

from netryx.tenant_api.guards import (
	ASSIGNABLE_TENANT_ROLES,
	ROLE_TENANT_ADMIN,
	ROLE_TENANT_STAFF,
	require_active_entitlement,
	require_tenant_admin,
	validate_assignable_roles,
)

# Only non-platform, operational DocTypes may be bound to Tenant Workflows.
TENANT_WORKFLOW_DOCTYPES = (
	"ToDo",
	"Event",
	"Note",
	"Communication",
	"Task",
	"Project",
	"Leave Application",
	"Expense Claim",
	"Purchase Order",
	"Sales Order",
	"Quotation",
)


def _available_workflow_doctypes() -> list[str]:
	return [dt for dt in TENANT_WORKFLOW_DOCTYPES if frappe.db.exists("DocType", dt)]


def _ensure_workflow_state_field(document_type: str, fieldname: str = "workflow_state") -> None:
	"""Create the workflow_state Custom Field before any DML writes to avoid MariaDB ImplicitCommitError."""
	if frappe.flags.in_test:
		return
	frappe.clear_cache(doctype=document_type)
	meta = frappe.get_meta(document_type)
	if not meta.get_field(fieldname):
		frappe.get_doc({
			"doctype": "Custom Field",
			"dt": document_type,
			"__islocal": 1,
			"fieldname": fieldname,
			"label": fieldname.replace("_", " ").title(),
			"hidden": 1,
			"allow_on_submit": 1,
			"no_copy": 1,
			"fieldtype": "Link",
			"options": "Workflow State",
			"owner": "Administrator",
		}).save(ignore_permissions=True)
		frappe.db.commit()


def _ensure_workflow_state(state_name: str) -> str:
	clean = (state_name or "").strip()
	if not clean:
		frappe.throw(_("Workflow state name is required."))
	if not frappe.db.exists("Workflow State", clean):
		frappe.get_doc({
			"doctype": "Workflow State",
			"workflow_state_name": clean,
		}).insert(ignore_permissions=True)
	return clean


def _ensure_workflow_action(action_name: str) -> str:
	clean = (action_name or "").strip()
	if not clean:
		frappe.throw(_("Workflow action name is required."))
	if not frappe.db.exists("Workflow Action Master", clean):
		frappe.get_doc({
			"doctype": "Workflow Action Master",
			"workflow_action_name": clean,
		}).insert(ignore_permissions=True)
	return clean


@frappe.whitelist(methods=["GET"])
def get_workflows() -> dict:
	"""List tenant workflows, stages, transition rules, pending approvals, and history."""
	require_tenant_admin()

	allowed_doctypes = _available_workflow_doctypes()
	workflows_raw = frappe.get_all(
		"Workflow",
		fields=["name", "workflow_name", "document_type", "is_active", "send_email_alert", "modified"],
		order_by="modified desc",
		limit_page_length=50,
	)

	workflows = []
	for row in workflows_raw:
		if row.document_type not in allowed_doctypes:
			continue
		doc = frappe.get_doc("Workflow", row.name)
		workflows.append({
			"name": doc.name,
			"workflow_name": doc.workflow_name,
			"document_type": doc.document_type,
			"is_active": int(doc.is_active or 0),
			"send_email_alert": int(doc.send_email_alert or 0),
			"modified": str(doc.modified),
			"states": [
				{
					"state": s.state,
					"doc_status": str(s.doc_status or "0"),
					"allow_edit": s.allow_edit,
				}
				for s in (doc.states or [])
			],
			"transitions": [
				{
					"state": t.state,
					"action": t.action,
					"next_state": t.next_state,
					"allowed": t.allowed,
					"allow_self_approval": int(t.allow_self_approval or 0),
				}
				for t in (doc.transitions or [])
			],
		})

	pending_actions = []
	recent_activity = []
	if frappe.db.table_exists("Workflow Action"):
		open_rows = frappe.get_all(
			"Workflow Action",
			filters={"status": "Open", "reference_doctype": ["in", allowed_doctypes or ["_none_"]]},
			fields=[
				"name",
				"reference_doctype",
				"reference_name",
				"workflow_state",
				"status",
				"user",
				"creation",
			],
			order_by="creation desc",
			limit_page_length=25,
		)
		for row in open_rows:
			pending_actions.append({
				"name": row.name,
				"reference_doctype": row.reference_doctype,
				"reference_name": row.reference_name,
				"workflow_state": row.workflow_state,
				"status": row.status,
				"user": row.user,
				"creation": str(row.creation),
			})

		completed_rows = frappe.get_all(
			"Workflow Action",
			filters={"status": "Completed", "reference_doctype": ["in", allowed_doctypes or ["_none_"]]},
			fields=[
				"name",
				"reference_doctype",
				"reference_name",
				"workflow_state",
				"completed_by",
				"completed_by_role",
				"modified",
			],
			order_by="modified desc",
			limit_page_length=25,
		)
		for row in completed_rows:
			recent_activity.append({
				"name": row.name,
				"reference_doctype": row.reference_doctype,
				"reference_name": row.reference_name,
				"workflow_state": row.workflow_state,
				"completed_by": row.completed_by,
				"completed_by_role": row.completed_by_role,
				"modified": str(row.modified),
			})

	existing_states = frappe.get_all("Workflow State", pluck="name", order_by="name asc")
	existing_actions = frappe.get_all("Workflow Action Master", pluck="name", order_by="name asc")
	existing_roles = frappe.get_all(
		"Role",
		filters={"name": ["in", list(ASSIGNABLE_TENANT_ROLES)]},
		pluck="name",
	)

	return {
		"workflows": workflows,
		"pending_actions": pending_actions,
		"recent_activity": recent_activity,
		"options": {
			"document_types": allowed_doctypes,
			"states": existing_states,
			"actions": existing_actions,
			"roles": existing_roles or [ROLE_TENANT_ADMIN, ROLE_TENANT_STAFF],
		},
	}


def _validate_name(value: object, label: str, max_len: int = 140) -> str:
	if not isinstance(value, str):
		frappe.throw(_("{0} must be plain text.").format(label), frappe.ValidationError)
	clean = value.strip()
	if not clean:
		frappe.throw(_("{0} is required.").format(label), frappe.ValidationError)
	if len(clean) > max_len:
		frappe.throw(_("{0} must be {1} characters or fewer.").format(label, max_len), frappe.ValidationError)
	return clean


def _parse_binary_flag(value: object, label: str, *, allow_bool: bool = True) -> int:
	if isinstance(value, bool):
		if allow_bool:
			return 1 if value else 0
		frappe.throw(_("Invalid {0} value.").format(label), frappe.ValidationError)
	if isinstance(value, int) and value in (0, 1):
		return value
	if isinstance(value, str) and value.strip() in ("0", "1"):
		return int(value.strip())
	frappe.throw(_("Invalid {0} value.").format(label), frappe.ValidationError)


def _validate_role_field(value: object, label: str, default: str = ROLE_TENANT_ADMIN) -> str:
	if value is None:
		return validate_assignable_roles([default])[0]
	if not isinstance(value, str):
		frappe.throw(_("{0} must be plain text.").format(label), frappe.ValidationError)
	role_name = value.strip() or default
	return validate_assignable_roles([role_name])[0]


@frappe.whitelist(methods=["POST"])
def save_workflow(
	workflow_name: str,
	document_type: str,
	is_active: int = 1,
	send_email_alert: int = 0,
	states: list[dict] | None = None,
	transitions: list[dict] | None = None,
	existing_name: str | None = None,
) -> dict:
	"""Create or update a tenant-scoped Frappe Workflow."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="save workflows")

	workflow_name = _validate_name(workflow_name, "Workflow name")
	document_type = _validate_name(document_type, "Document type")
	active_flag = _parse_binary_flag(is_active, "is_active")
	email_alert_flag = _parse_binary_flag(send_email_alert, "send_email_alert")
	clean_existing_name = (
		_validate_name(existing_name, "Existing workflow name")
		if existing_name is not None
		else None
	)

	allowed_doctypes = _available_workflow_doctypes()
	if document_type not in allowed_doctypes:
		frappe.throw(
			_("Document Type {0} is not allowed for tenant workflows.").format(document_type),
			frappe.PermissionError,
		)

	if not isinstance(states, list) or not isinstance(transitions, list) or not states or not transitions:
		frappe.throw(_("At least one approval stage and one transition rule are required."), frappe.ValidationError)

	# Pre-validate ALL states and transitions BEFORE any DDL (_ensure_workflow_state_field)
	# or master inserts (_ensure_workflow_state / _ensure_workflow_action) so invalid
	# payloads can never commit partial schema or master changes.
	validated_states: list[dict] = []
	seen_states: dict[str, str] = {}
	for s in states:
		if not isinstance(s, dict):
			frappe.throw(_("Each workflow stage must be an object."), frappe.ValidationError)
		state_name = _validate_name(s.get("state"), "Workflow state name")
		state_key = state_name.casefold()
		if state_key in seen_states:
			frappe.throw(
				_("Duplicate workflow state: {0}.").format(state_name),
				frappe.ValidationError,
			)
		doc_status = str(s.get("doc_status") if s.get("doc_status") is not None else "0").strip()
		if doc_status not in ("0", "1", "2"):
			frappe.throw(_("Invalid doc_status for workflow stage."), frappe.ValidationError)
		allow_edit = _validate_role_field(s.get("allow_edit"), "Workflow state allow_edit role")
		seen_states[state_key] = state_name
		validated_states.append({
			"state": state_name,
			"doc_status": doc_status,
			"allow_edit": allow_edit,
		})

	validated_transitions: list[dict] = []
	seen_transitions: set[tuple[str, str]] = set()
	for t in transitions:
		if not isinstance(t, dict):
			frappe.throw(_("Each workflow transition must be an object."), frappe.ValidationError)
		from_state = _validate_name(t.get("state"), "Transition source state")
		action_name = _validate_name(t.get("action"), "Workflow action name")
		next_state = _validate_name(t.get("next_state"), "Transition next state")
		if from_state.casefold() not in seen_states:
			frappe.throw(
				_("Transition source state {0} is not defined in workflow states.").format(from_state),
				frappe.ValidationError,
			)
		if next_state.casefold() not in seen_states:
			frappe.throw(
				_("Transition next state {0} is not defined in workflow states.").format(next_state),
				frappe.ValidationError,
			)
		transition_key = (from_state.casefold(), action_name.casefold())
		if transition_key in seen_transitions:
			frappe.throw(
				_("Duplicate workflow transition for state {0} and action {1}.").format(from_state, action_name),
				frappe.ValidationError,
			)
		allowed_role = _validate_role_field(t.get("allowed"), "Transition allowed role")
		allow_self = _parse_binary_flag(t.get("allow_self_approval", 0), "allow_self_approval")
		seen_transitions.add(transition_key)
		validated_transitions.append({
			"state": seen_states[from_state.casefold()],
			"action": action_name,
			"next_state": seen_states[next_state.casefold()],
			"allowed": allowed_role,
			"allow_self_approval": allow_self,
		})

	if clean_existing_name is not None:
		if not frappe.db.exists("Workflow", clean_existing_name):
			frappe.throw(_("Workflow not found."), frappe.DoesNotExistError)
		doc = frappe.get_doc("Workflow", clean_existing_name)
		if doc.document_type not in allowed_doctypes:
			frappe.throw(_("Platform workflows cannot be modified."), frappe.PermissionError)
	else:
		if frappe.db.exists("Workflow", workflow_name):
			frappe.throw(_("A workflow named {0} already exists.").format(workflow_name))
		doc = frappe.new_doc("Workflow")
		doc.workflow_name = workflow_name

	state_field = doc.workflow_state_field or "workflow_state"
	_ensure_workflow_state_field(document_type, state_field)

	doc.document_type = document_type
	doc.is_active = active_flag
	doc.send_email_alert = email_alert_flag
	doc.workflow_state_field = doc.workflow_state_field or "workflow_state"

	doc.states = []
	for s in validated_states:
		state_name = _ensure_workflow_state(s["state"])
		doc.append("states", {
			"state": state_name,
			"doc_status": s["doc_status"],
			"allow_edit": s["allow_edit"],
		})

	doc.transitions = []
	for t in validated_transitions:
		from_state = _ensure_workflow_state(t["state"])
		action_name = _ensure_workflow_action(t["action"])
		next_state = _ensure_workflow_state(t["next_state"])
		doc.append("transitions", {
			"state": from_state,
			"action": action_name,
			"next_state": next_state,
			"allowed": t["allowed"],
			"allow_self_approval": t["allow_self_approval"],
		})

	doc.save(ignore_permissions=True)
	frappe.db.commit()

	return {
		"name": doc.name,
		"workflow_name": doc.workflow_name,
		"document_type": doc.document_type,
		"is_active": int(doc.is_active),
	}


@frappe.whitelist(methods=["POST"])
def toggle_workflow(workflow_name: str, is_active: int) -> dict:
	"""Activate or deactivate a tenant workflow."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="toggle workflows")

	workflow_name = _validate_name(workflow_name, "Workflow name")
	active_flag = _parse_binary_flag(is_active, "is_active", allow_bool=False)

	if not frappe.db.exists("Workflow", workflow_name):
		frappe.throw(_("Workflow not found."), frappe.DoesNotExistError)

	doc = frappe.get_doc("Workflow", workflow_name)
	if doc.document_type not in _available_workflow_doctypes():
		frappe.throw(_("Platform workflows cannot be modified."), frappe.PermissionError)

	doc.is_active = active_flag
	doc.save(ignore_permissions=True)
	frappe.db.commit()

	return {"name": doc.name, "is_active": int(doc.is_active)}


@frappe.whitelist(methods=["POST"])
def perform_workflow_action(action_name: str, action: str) -> dict:
	"""Apply an approval/rejection action on an open Workflow Action using Frappe's workflow engine."""
	ctx = require_tenant_admin()
	require_active_entitlement(ctx, action="perform workflow actions")

	if not frappe.db.exists("Workflow Action", action_name):
		frappe.throw(_("Workflow action not found."), frappe.DoesNotExistError)

	wa = frappe.get_doc("Workflow Action", action_name)
	if wa.status != "Open":
		frappe.throw(_("This approval has already been completed."))

	if wa.reference_doctype not in _available_workflow_doctypes():
		frappe.throw(_("Action not permitted on platform records."), frappe.PermissionError)

	ref_doc = frappe.get_doc(wa.reference_doctype, wa.reference_name)
	clean_action = (action or "").strip()
	allowed_actions = {t.get("action") for t in (get_transitions(ref_doc) or []) if t.get("action")}
	if not clean_action or clean_action not in allowed_actions:
		frappe.throw(
			_("Action '{0}' is not allowed for {1} {2}.").format(
				clean_action or "empty", wa.reference_doctype, wa.reference_name
			),
			frappe.PermissionError,
		)
	apply_workflow(ref_doc, clean_action)
	frappe.db.commit()

	return {"success": True, "reference_name": wa.reference_name, "action": clean_action}
