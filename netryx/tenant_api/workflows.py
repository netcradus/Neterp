"""Tenant Workflow Management APIs backed by Frappe Workflow & Workflow Action."""

import frappe
from frappe import _
from frappe.model.workflow import apply_workflow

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

	workflow_name = (workflow_name or "").strip()
	document_type = (document_type or "").strip()

	if not workflow_name:
		frappe.throw(_("Workflow name is required."))

	allowed_doctypes = _available_workflow_doctypes()
	if document_type not in allowed_doctypes:
		frappe.throw(
			_("Document Type {0} is not allowed for tenant workflows.").format(document_type),
			frappe.PermissionError,
		)

	if not states or not transitions:
		frappe.throw(_("At least one approval stage and one transition rule are required."))

	if existing_name:
		if not frappe.db.exists("Workflow", existing_name):
			frappe.throw(_("Workflow not found."), frappe.DoesNotExistError)
		doc = frappe.get_doc("Workflow", existing_name)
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
	doc.is_active = 1 if int(is_active) else 0
	doc.send_email_alert = 1 if int(send_email_alert) else 0
	doc.workflow_state_field = doc.workflow_state_field or "workflow_state"

	doc.states = []
	for s in states:
		state_name = _ensure_workflow_state(s.get("state"))
		allow_edit = validate_assignable_roles([s.get("allow_edit") or ROLE_TENANT_ADMIN])[0]
		doc.append("states", {
			"state": state_name,
			"doc_status": str(s.get("doc_status") or "0"),
			"allow_edit": allow_edit,
		})

	doc.transitions = []
	for t in transitions:
		from_state = _ensure_workflow_state(t.get("state"))
		action_name = _ensure_workflow_action(t.get("action"))
		next_state = _ensure_workflow_state(t.get("next_state"))
		allowed_role = validate_assignable_roles([t.get("allowed") or ROLE_TENANT_ADMIN])[0]
		doc.append("transitions", {
			"state": from_state,
			"action": action_name,
			"next_state": next_state,
			"allowed": allowed_role,
			"allow_self_approval": 1 if int(t.get("allow_self_approval", 1)) else 0,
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

	if not frappe.db.exists("Workflow", workflow_name):
		frappe.throw(_("Workflow not found."), frappe.DoesNotExistError)

	doc = frappe.get_doc("Workflow", workflow_name)
	if doc.document_type not in _available_workflow_doctypes():
		frappe.throw(_("Platform workflows cannot be modified."), frappe.PermissionError)

	doc.is_active = 1 if int(is_active) else 0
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
	apply_workflow(ref_doc, action)
	frappe.db.commit()

	return {"success": True, "reference_name": wa.reference_name, "action": action}
