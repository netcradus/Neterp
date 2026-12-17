"""Tests for the Netryx workflow engine and the Workflow Management Center APIs.

Covers: configuration rights, multi-stage ordering, approver authorisation,
self-approval, reject / request-changes semantics, delegation, approval matrix
routing, value-change gating, escalation (never auto-approving), duplicate
actions, staff visibility, and that platform DocTypes cannot be put under a
tenant workflow. Tenants are separate sites, so cross-tenant isolation is a
property of the site database rather than of these APIs.
"""

import frappe
from frappe.core.doctype.doctype.test_doctype import new_doctype
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, now_datetime

from netryx.tenant_api import workflow_center as api
from netryx.tenant_api.guards import ROLE_TENANT_ADMIN, ROLE_TENANT_STAFF
from netryx.tests.test_tenant_auth import _create_test_user
from netryx.workflow_engine import engine
from netryx.workflow_engine.constants import REQUEST_DOCTYPE, TASK_DOCTYPE

TEST_DOCTYPE = "Test Netryx WF Order"
ROLE_MANAGER = "WF Test Dept Manager"
ROLE_FINANCE = "WF Test Finance"


def _ensure_test_doctype():
	if frappe.db.exists("DocType", TEST_DOCTYPE):
		return
	new_doctype(
		TEST_DOCTYPE,
		is_submittable=1,
		fields=[
			{"fieldname": "title", "fieldtype": "Data", "label": "Title"},
			{"fieldname": "grand_total", "fieldtype": "Currency", "label": "Grand Total"},
			{"fieldname": "department", "fieldtype": "Data", "label": "Department"},
			{"fieldname": "credit_terms", "fieldtype": "Data", "label": "Credit Terms", "allow_on_submit": 0},
		],
		permissions=[{"role": "System Manager", "read": 1, "write": 1, "create": 1, "submit": 1, "cancel": 1, "delete": 1}],
	).insert(ignore_permissions=True)


def _ensure_tenant_role(role: str):
	if not frappe.db.exists("Role", role):
		frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1, "is_custom": 1, "home_page": "/tenant"}).insert(
			ignore_permissions=True
		)


class TestWorkflowEngine(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		_ensure_test_doctype()  # DDL commits; do it before creating test data
		frappe.flags.netryx_extra_workflow_doctypes = {TEST_DOCTYPE: "Sales"}
		for role in (ROLE_MANAGER, ROLE_FINANCE):
			_ensure_tenant_role(role)
		cls.admin = _create_test_user("wf-admin@netryx.local", [ROLE_TENANT_ADMIN])
		cls.requester = _create_test_user("wf-requester@netryx.local", [ROLE_TENANT_STAFF])
		cls.manager1 = _create_test_user("wf-manager1@netryx.local", [ROLE_TENANT_STAFF, ROLE_MANAGER])
		cls.manager2 = _create_test_user("wf-manager2@netryx.local", [ROLE_TENANT_STAFF, ROLE_MANAGER])
		cls.finance = _create_test_user("wf-finance@netryx.local", [ROLE_TENANT_STAFF, ROLE_FINANCE])
		cls.escalator = _create_test_user("wf-escalator@netryx.local", [ROLE_TENANT_STAFF])
		cls.outsider = _create_test_user("wf-outsider@netryx.local", [ROLE_TENANT_STAFF])

	@classmethod
	def tearDownClass(cls):
		frappe.flags.netryx_extra_workflow_doctypes = None
		engine.clear_definition_cache()
		super().tearDownClass()

	def setUp(self):
		frappe.flags.netryx_extra_workflow_doctypes = {TEST_DOCTYPE: "Sales"}
		# Each test starts with no active workflow or matrix for the test DocType.
		frappe.db.set_value(
			"Netryx Workflow Definition", {"document_type": TEST_DOCTYPE, "status": "Active"}, "status", "Inactive"
		)
		frappe.db.delete("Netryx Approval Matrix Rule", {"document_type": TEST_DOCTYPE})
		engine.clear_definition_cache()

	# ------------------------------------------------------------------ helpers

	def _workflow(self, name, stages=None, activate=True, **overrides):
		data = {
			"workflow_name": name,
			"document_type": TEST_DOCTYPE,
			"module": "Sales",
			"trigger_event": "On Submit",
			"amount_field": "grand_total",
			"conditions": [{"condition_field": "Order Amount", "fieldname": "grand_total", "operator": ">", "value": "1000"}],
			"stages": stages
			if stages is not None
			else [
				{"stage_name": "Manager", "approver_role": ROLE_MANAGER, "min_approvals": 1},
				{"stage_name": "Finance", "approver_user": self.finance, "min_approvals": 1},
			],
		}
		data.update(overrides)
		with self.set_user(self.admin):
			result = api.create_workflow(data=data, activate=1 if activate else 0)
		engine.clear_definition_cache()
		return result

	def _order(self, amount, user=None, **fields):
		with self.set_user(user or self.requester):
			doc = frappe.get_doc({"doctype": TEST_DOCTYPE, "title": "Order", "grand_total": amount, **fields})
			doc.flags.ignore_permissions = True
			doc.insert()
		return doc

	def _submit(self, doc, user=None):
		with self.set_user(user or self.requester):
			doc = frappe.get_doc(TEST_DOCTYPE, doc.name)
			doc.flags.ignore_permissions = True
			doc.submit()
		return doc

	def _request(self, doc):
		name = frappe.db.get_value(
			REQUEST_DOCTYPE, {"reference_doctype": TEST_DOCTYPE, "reference_name": doc.name}, "name", order_by="creation desc"
		)
		return frappe.get_doc(REQUEST_DOCTYPE, name)

	def _open_task(self, request, user):
		return frappe.db.get_value(TASK_DOCTYPE, {"approval_request": request.name, "assigned_to": user, "status": "Open"}, "name")

	def _raise_request(self, amount=5000):
		doc = self._order(amount)
		with self.assertRaises(engine.ApprovalRequiredError):
			self._submit(doc)
		return doc, self._request(doc)

	# ------------------------------------------------------------------ tests

	def test_01_only_tenant_admin_configures(self):
		with self.set_user(self.requester):
			for call in (
				lambda: api.create_workflow(data={"workflow_name": "x", "document_type": TEST_DOCTYPE}),
				lambda: api.get_workflow_definitions(),
				lambda: api.get_workflow_dashboard(),
				lambda: api.update_approval_matrix(document_type=TEST_DOCTYPE, rules=[]),
				lambda: api.get_workflow_history(),
				lambda: api.get_escalations(),
			):
				with self.assertRaises(frappe.PermissionError):
					call()

		draft = self._workflow("WF Test Draft", stages=[], activate=False)
		self.assertEqual(draft["status"], "Draft")
		with self.set_user(self.admin):
			with self.assertRaises(frappe.ValidationError):
				api.activate_workflow(draft["name"])  # no stages yet
			api.update_workflow(draft["name"], data={"stages": [{"stage_name": "Manager", "approver_role": ROLE_MANAGER}]})
			self.assertEqual(api.activate_workflow(draft["name"])["status"], "Active")
			with self.assertRaises(frappe.ValidationError):
				api.delete_workflow(draft["name"])  # active workflows are not deletable
			copy = api.duplicate_workflow(draft["name"])
			self.assertEqual(copy["status"], "Draft")
			api.delete_workflow(copy["name"])
			listing = api.get_workflow_definitions(search="WF Test Draft", status="Active")
			self.assertEqual(listing["total"], 1)

	def test_02_platform_doctypes_and_roles_rejected(self):
		with self.set_user(self.admin):
			with self.assertRaises(frappe.PermissionError):
				api.create_workflow(data={"workflow_name": "Bad", "document_type": "User"})
			with self.assertRaises(frappe.PermissionError):
				api.create_workflow(
					data={
						"workflow_name": "Bad role",
						"document_type": TEST_DOCTYPE,
						"stages": [{"stage_name": "S", "approver_role": "System Manager"}],
					}
				)

	def test_03_multistage_order_and_approver_authorisation(self):
		self._workflow("WF Test Multi")
		doc, request = self._raise_request(5000)
		self.assertEqual(request.status, "Pending")
		self.assertEqual(request.current_stage_name, "Manager")
		self.assertEqual(frappe.get_doc(TEST_DOCTYPE, doc.name).docstatus, 0)

		task_m1 = self._open_task(request, self.manager1)
		self.assertTrue(task_m1)
		self.assertTrue(self._open_task(request, self.manager2))
		self.assertFalse(self._open_task(request, self.finance), "finance must wait for stage 2")

		with self.set_user(self.finance):  # not assigned to stage 1
			with self.assertRaises(frappe.PermissionError):
				api.approve_workflow(task=task_m1)
		with self.set_user(self.outsider):
			with self.assertRaises(frappe.PermissionError):
				api.approve_workflow(task=task_m1)

		with self.set_user(self.manager1):
			api.approve_workflow(task=task_m1, comment="ok")
		request.reload()
		self.assertEqual(request.current_stage_name, "Finance")
		self.assertEqual(
			frappe.db.get_value(TASK_DOCTYPE, {"approval_request": request.name, "assigned_to": self.manager2}, "status"), "Skipped"
		)

		with self.set_user(self.finance):
			api.approve_workflow(task=self._open_task(request, self.finance))
		request.reload()
		self.assertEqual(request.status, "Approved")
		self.assertEqual(frappe.get_doc(TEST_DOCTYPE, doc.name).docstatus, 1, "approved document proceeds")

		with self.set_user(self.admin):
			history = api.get_workflow_history(search=doc.name)
		actions = {r["action"] for r in history["rows"]}
		self.assertTrue({"Submitted", "Approved", "Stage Completed", "Document Submitted"} <= actions)

	def test_04_condition_not_met_needs_no_approval(self):
		self._workflow("WF Test Threshold")
		doc = self._order(500)
		self._submit(doc)
		self.assertEqual(frappe.get_doc(TEST_DOCTYPE, doc.name).docstatus, 1)
		self.assertFalse(frappe.db.exists(REQUEST_DOCTYPE, {"reference_name": doc.name}))

	def test_05_reject_requires_comment_and_blocks_document(self):
		self._workflow("WF Test Reject")
		doc, request = self._raise_request()
		task = self._open_task(request, self.manager1)
		with self.set_user(self.manager1):
			with self.assertRaises(frappe.ValidationError):
				api.reject_workflow(task=task)
			api.reject_workflow(task=task, comment="Budget exceeded")
		request.reload()
		self.assertEqual(request.status, "Rejected")
		self.assertFalse(frappe.db.exists(TASK_DOCTYPE, {"approval_request": request.name, "status": "Open"}))
		with self.assertRaises(engine.ApprovalRequiredError):
			self._submit(doc)
		self.assertEqual(frappe.get_doc(TEST_DOCTYPE, doc.name).docstatus, 0)
		self.assertEqual(frappe.db.count(REQUEST_DOCTYPE, {"reference_name": doc.name}), 1, "rejected docs do not restart")

	def test_06_request_changes_returns_to_requester(self):
		self._workflow("WF Test Changes")
		doc, request = self._raise_request()
		with self.set_user(self.manager1):
			api.request_workflow_changes(task=self._open_task(request, self.manager1), comment="Attach quote")
		request.reload()
		self.assertEqual(request.status, "Changes Requested")
		self.assertTrue(
			frappe.db.exists("Notification Log", {"for_user": self.requester, "document_name": doc.name})
		)
		with self.assertRaises(engine.ApprovalRequiredError):
			self._submit(doc)  # resubmission starts a fresh request
		self.assertEqual(self._request(doc).status, "Pending")
		self.assertEqual(frappe.db.count(REQUEST_DOCTYPE, {"reference_name": doc.name}), 2)

	def test_07_requester_cannot_self_approve(self):
		self._workflow("WF Test Self", stages=[{"stage_name": "Manager", "approver_role": ROLE_MANAGER}])
		doc = self._order(5000, user=self.manager1)
		with self.assertRaises(engine.ApprovalRequiredError):
			self._submit(doc, user=self.manager1)
		request = self._request(doc)
		self.assertFalse(self._open_task(request, self.manager1), "requester gets no task")
		self.assertTrue(self._open_task(request, self.manager2))
		with self.set_user(self.admin):
			with self.assertRaises(frappe.ValidationError):
				api.reassign_approval(to_user=self.manager1, comment="try", task=self._open_task(request, self.manager2))

	def test_08_delegation_and_duplicate_action(self):
		self._workflow("WF Test Delegate", stages=[{"stage_name": "Manager", "approver_user": self.manager1}])
		doc, request = self._raise_request()
		task = self._open_task(request, self.manager1)
		with self.set_user(self.manager1):
			with self.assertRaises(frappe.ValidationError):
				api.delegate_workflow(task=task, delegate_to=self.outsider)  # comment required
			api.delegate_workflow(task=task, delegate_to=self.outsider, comment="On leave")
			with self.assertRaises(frappe.ValidationError):
				api.approve_workflow(task=task)  # already delegated
		new_task = self._open_task(request, self.outsider)
		self.assertTrue(new_task)
		with self.set_user(self.outsider):
			api.approve_workflow(task=new_task)
			with self.assertRaises(frappe.ValidationError):
				api.approve_workflow(task=new_task)  # duplicate action
		request.reload()
		self.assertEqual(request.status, "Approved")

	def test_09_minimum_approvals(self):
		self._workflow("WF Test Quorum", stages=[{"stage_name": "Managers", "approver_role": ROLE_MANAGER, "min_approvals": 2}])
		doc, request = self._raise_request()
		with self.set_user(self.manager1):
			api.approve_workflow(task=self._open_task(request, self.manager1))
		request.reload()
		self.assertEqual(request.status, "Pending")
		with self.set_user(self.manager2):
			api.approve_workflow(task=self._open_task(request, self.manager2))
		request.reload()
		self.assertEqual(request.status, "Approved")

	def test_10_escalation_never_auto_approves(self):
		self._workflow(
			"WF Test Escalate",
			stages=[{"stage_name": "Manager", "approver_user": self.manager1, "sla_hours": 1, "escalation_user": self.escalator}],
			reminder_interval_hours=1,
		)
		doc, request = self._raise_request()
		task = self._open_task(request, self.manager1)
		frappe.db.set_value(TASK_DOCTYPE, task, {"due_on": add_to_date(now_datetime(), hours=-3), "last_reminder_on": add_to_date(now_datetime(), hours=-2)})

		with self.set_user(self.admin):
			summary = api.run_escalation_check()
			self.assertEqual(summary["escalated"], 1)
			self.assertGreaterEqual(summary["reminders"], 1)
			escalations = api.get_escalations()
		self.assertTrue(any(r["name"] == task for r in escalations["overdue"]))
		escalated_task = self._open_task(request, self.escalator)
		self.assertTrue(escalated_task)
		request.reload()
		self.assertEqual(request.status, "Pending", "timeout must never approve")
		self.assertEqual(request.escalation_level, 1)

		with self.set_user(self.admin):
			self.assertEqual(api.run_escalation_check()["escalated"], 0, "escalate once per task")
		with self.set_user(self.escalator):
			api.approve_workflow(task=escalated_task, comment="Approved on escalation")
		request.reload()
		self.assertEqual(request.status, "Approved")

	def test_11_approval_matrix_routing(self):
		stage = lambda name, **kw: {"stage_name": name, **kw}  # noqa: E731
		with self.set_user(self.admin):
			with self.assertRaises(frappe.ValidationError):
				api.update_approval_matrix(
					document_type=TEST_DOCTYPE,
					rules=[
						{"rule_name": "A", "basis_field": "grand_total", "min_value": 0, "max_value": 10000, "stages": [stage("M", approver_role=ROLE_MANAGER)]},
						{"rule_name": "B", "basis_field": "grand_total", "min_value": 5000, "max_value": 0, "stages": [stage("F", approver_user=self.finance)]},
					],
				)
			matrix = api.update_approval_matrix(
				document_type=TEST_DOCTYPE,
				rules=[
					{"rule_name": "Up to 10k", "basis_field": "grand_total", "min_value": 0, "max_value": 10000,
					 "stages": [stage("Manager", approver_role=ROLE_MANAGER)]},
					{"rule_name": "Above 10k", "basis_field": "grand_total", "min_value": 10000.01, "max_value": 0,
					 "stages": [stage("Manager", approver_role=ROLE_MANAGER), stage("Finance", approver_user=self.finance)]},
				],
			)
		self.assertEqual(len(matrix["rules"]), 2)
		self._workflow("WF Test Matrix", stages=[], stage_source="Approval Matrix", conditions=[])

		_, small = self._raise_request(4000)
		_, large = self._raise_request(25000)
		self.assertEqual(small.total_stages, 1)
		self.assertEqual(large.total_stages, 2)

	def test_12_value_change_gate_applies_after_approval(self):
		self._workflow(
			"WF Test Terms",
			trigger_event="On Value Change",
			watch_field="credit_terms",
			conditions=[],
			stages=[{"stage_name": "Finance", "approver_user": self.finance}],
		)
		doc = self._order(100, credit_terms="30 days")
		with self.set_user(self.requester):
			doc = frappe.get_doc(TEST_DOCTYPE, doc.name)
			doc.credit_terms = "90 days"
			doc.flags.ignore_permissions = True
			with self.assertRaises(engine.ApprovalRequiredError):
				doc.save()
		request = self._request(doc)
		self.assertEqual((request.previous_value, request.proposed_value), ("30 days", "90 days"))
		with self.set_user(self.finance):
			api.approve_workflow(task=self._open_task(request, self.finance))
		self.assertEqual(frappe.db.get_value(TEST_DOCTYPE, doc.name, "credit_terms"), "90 days")

	def test_13_staff_visibility(self):
		self._workflow("WF Test Visibility", stages=[{"stage_name": "Manager", "approver_user": self.manager1}])
		_, request = self._raise_request()
		with self.set_user(self.manager1):
			mine = api.get_pending_approvals()
			self.assertIn(request.name, [r["name"] for r in mine["rows"]])
			self.assertTrue(next(r for r in mine["rows"] if r["name"] == request.name)["my_task"])
			tasks = api.get_my_tasks(bucket="pending")
			self.assertIn(request.name, [t["approval_request"] for t in tasks["rows"]])
			self.assertTrue(all(t["assigned_to"] == self.manager1 for t in tasks["rows"]))
			self.assertTrue(api.get_approval_detail(name=request.name)["stages"])
		with self.set_user(self.outsider):
			self.assertNotIn(request.name, [r["name"] for r in api.get_pending_approvals()["rows"]])
			with self.assertRaises(frappe.PermissionError):
				api.get_approval_detail(name=request.name)
		with self.set_user(self.admin):
			dashboard = api.get_workflow_dashboard()
			self.assertGreaterEqual(dashboard["kpis"]["pending_approvals"], 1)
			self.assertGreaterEqual(dashboard["kpis"]["active_workflows"], 1)
