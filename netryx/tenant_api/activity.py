"""Tenant Activity & Audit Log APIs (strictly scoped to tenant users and tenant records)."""

import frappe
from frappe import _

from netryx.tenant_api.audit import AUDIT_SUBJECT_PREFIX, parse_audit_comment
from netryx.tenant_api.activity_policy import tenant_visible_actor
from netryx.tenant_api.guards import PROFILE_DOCTYPE, list_tenant_user_names, require_tenant_admin

ACTIVITY_CATEGORIES = (
	"All",
	"Users",
	"Roles",
	"Applications",
	"Workflows",
	"Settings",
	"Branding",
	"Notifications",
	"Authentication",
	"Activity",
)
MAX_ACTIVITY_LIMIT = 100
MAX_ACTIVITY_OFFSET = 1_000_000
MAX_ACTIVITY_SEARCH_LEN = 120


def _parse_bounded_int(value: object, default: int, label: str, minimum: int, maximum: int) -> int:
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


def _parse_optional_text(value: object, default: str, label: str, max_len: int | None = None) -> str:
	if value is None:
		return default
	if not isinstance(value, str):
		frappe.throw(_("{0} must be plain text.").format(label), frappe.ValidationError)
	cleaned = value.strip()
	if max_len is not None and len(cleaned) > max_len:
		frappe.throw(_("{0} must be {1} characters or fewer.").format(label, max_len), frappe.ValidationError)
	return cleaned or default


@frappe.whitelist(methods=["GET"])
def get_activity_logs(
	category: str | None = None,
	user_filter: str | None = None,
	search: str | None = None,
	limit: int = 40,
	offset: int = 0,
) -> dict:
	"""Return aggregated, tenant-scoped audit trail events across admin actions, workflows, auth, and users."""
	require_tenant_admin()

	clean_limit = _parse_bounded_int(limit, 40, "Limit", 1, MAX_ACTIVITY_LIMIT)
	clean_offset = _parse_bounded_int(offset, 0, "Offset", 0, MAX_ACTIVITY_OFFSET)
	clean_category = _parse_optional_text(category, "All", "Category", 60)
	clean_user = _parse_optional_text(user_filter, "", "User filter", 140)
	clean_search = _parse_optional_text(search, "", "Search filter", MAX_ACTIVITY_SEARCH_LEN).lower()

	tenant_users = list_tenant_user_names(enabled_only=False)
	tenant_user_set = set(tenant_users)
	if clean_user and clean_user not in tenant_user_set:
		return {
			"events": [],
			"total": 0,
			"categories": list(ACTIVITY_CATEGORIES),
			"users": sorted(tenant_users),
		}
	events: list[dict] = []

	# 1. Immutable Netryx Admin Audit trail stored in Comment.
	if frappe.db.table_exists("Comment"):
		comments = frappe.get_all(
			"Comment",
			filters={"subject": ["like", f"{AUDIT_SUBJECT_PREFIX}%"]},
			fields=["name", "subject", "content", "comment_email", "owner", "creation"],
			order_by="creation desc",
			limit=100,
		)
		for row in comments:
			ev = parse_audit_comment(row)
			if tenant_visible_actor(ev["actor"], tenant_user_set) is None:
				continue
			if clean_user and ev["actor"] != clean_user:
				continue
			events.append(ev)

	# 2. Netryx Workflow Engine Approval Log.
	if clean_category in ("All", "Workflows") and frappe.db.table_exists("Netryx Approval Log"):
		wf_filters: dict = {}
		if clean_user and clean_user in tenant_user_set:
			wf_filters["actor"] = clean_user
		logs = frappe.get_all(
			"Netryx Approval Log",
			filters=wf_filters,
			fields=[
				"name",
				"action",
				"actor",
				"workflow_name",
				"reference_doctype",
				"reference_name",
				"stage_name",
				"previous_status",
				"new_status",
				"comments",
				"creation",
			],
			order_by="creation desc",
			limit=60,
		)
		for row in logs:
			actor = tenant_visible_actor(row.actor, tenant_user_set, fallback="Workflow Engine")
			if actor is None:
				continue
			ref = f"{row.reference_doctype} {row.reference_name}".strip() if row.reference_name else (row.workflow_name or "Workflow")
			detail_parts = [ref]
			if row.stage_name:
				detail_parts.append(f"Stage: {row.stage_name}")
			if row.comments:
				detail_parts.append(row.comments)
			events.append({
				"id": f"wflog-{row.name}",
				"timestamp": str(row.creation),
				"category": "Workflows",
				"actor": actor,
				"action": row.action or "Workflow Event",
				"details": " · ".join(detail_parts),
				"status": row.new_status or row.action or "Recorded",
			})

	# 3. Frappe Activity Log (guard for virtual/log backends on Frappe 17).
	if tenant_users and clean_category in ("All", "Authentication", "Activity"):
		try:
			if frappe.db.exists("DocType", "Activity Log"):
				act_filters: dict = {"user": ["in", tenant_users]}
				if clean_user and clean_user in tenant_user_set:
					act_filters["user"] = clean_user
				rows = frappe.get_all(
					"Activity Log",
					filters=act_filters,
					fields=["name", "subject", "operation", "user", "status", "creation"],
					order_by="creation desc",
					limit=40,
				)
				for r in rows:
					op = (r.operation or "Activity").strip()
					cat = "Authentication" if op in ("Login", "Logout") else "Activity"
					events.append({
						"id": f"act-{r.name}",
						"timestamp": str(r.creation),
						"category": cat,
						"actor": r.user or "",
						"action": op,
						"details": r.subject or f"{op} ({r.status or 'Success'})",
						"status": r.status or "Success",
					})
		except Exception:
			pass

	# 4. Tenant User Directory snapshot when no explicit audit entry exists.
	if tenant_users and clean_category in ("All", "Users"):
		user_filters: dict = {"name": ["in", tenant_users]}
		if clean_user and clean_user in tenant_user_set:
			user_filters["name"] = clean_user
		users = frappe.get_all(
			"User",
			filters=user_filters,
			fields=["name", "full_name", "email", "enabled", "modified", "modified_by"],
			order_by="modified desc",
			limit=30,
		)
		for u in users:
			actor = u.modified_by if u.modified_by in tenant_user_set else (u.email or u.name)
			events.append({
				"id": f"usr-{u.name}-{u.modified}",
				"timestamp": str(u.modified),
				"category": "Users",
				"actor": actor,
				"action": "User Active" if u.enabled else "User Deactivated",
				"details": f"{u.full_name or u.email} ({u.email or u.name})",
				"status": "Active" if u.enabled else "Inactive",
			})

	# 5. Tenant Profile snapshot fallback.
	if clean_category in ("All", "Settings") and frappe.db.exists("DocType", PROFILE_DOCTYPE):
		profile = frappe.get_single(PROFILE_DOCTYPE)
		actor = profile.modified_by if profile.modified_by in tenant_user_set else "Tenant Admin"
		if not clean_user or actor == clean_user:
			events.append({
				"id": f"profile-{profile.modified}",
				"timestamp": str(profile.modified),
				"category": "Settings",
				"actor": actor,
				"action": "Profile / Branding Saved",
				"details": f"Workspace identity: {profile.get('business_name') or 'Netryx Workspace'}",
				"status": "Saved",
			})

	if clean_category != "All":
		events = [e for e in events if e["category"] == clean_category]
	if clean_search:
		events = [
			e
			for e in events
			if clean_search in (e.get("action") or "").lower()
			or clean_search in (e.get("details") or "").lower()
			or clean_search in (e.get("actor") or "").lower()
			or clean_search in (e.get("category") or "").lower()
		]

	events.sort(key=lambda item: item["timestamp"], reverse=True)
	total = len(events)
	paged = events[clean_offset : clean_offset + clean_limit]

	return {
		"events": paged,
		"total": total,
		"categories": list(ACTIVITY_CATEGORIES),
		"users": sorted(tenant_users),
	}
