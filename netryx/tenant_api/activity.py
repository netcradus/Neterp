"""Tenant Activity & Audit Log APIs (strictly scoped to tenant users and tenant records)."""

import frappe

from netryx.tenant_api.guards import PROFILE_DOCTYPE, list_tenant_user_names, require_tenant_admin


@frappe.whitelist(methods=["GET"])
def get_activity_logs(
	category: str | None = None,
	user_filter: str | None = None,
	limit: int = 40,
	offset: int = 0,
) -> dict:
	"""Return aggregated, tenant-scoped audit trail events across auth, users, workflows, and settings."""
	require_tenant_admin()

	clean_limit = max(1, min(int(limit or 40), 100))
	clean_offset = max(0, int(offset or 0))
	clean_category = (category or "All").strip()
	clean_user = (user_filter or "").strip()

	tenant_users = list_tenant_user_names(enabled_only=False)
	tenant_user_set = set(tenant_users)
	events: list[dict] = []

	# 1. Frappe Activity Log (guard for log DB / virtual backends on Frappe 17).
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
					limit_page_length=40,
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

	# 2. Tenant User Directory audit trail.
	if tenant_users and clean_category in ("All", "Users"):
		user_filters: dict = {"name": ["in", tenant_users]}
		if clean_user and clean_user in tenant_user_set:
			user_filters["name"] = clean_user
		users = frappe.get_all(
			"User",
			filters=user_filters,
			fields=["name", "full_name", "email", "enabled", "modified", "modified_by"],
			order_by="modified desc",
			limit_page_length=30,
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

	# 3. Workflow Action audit trail (open/completed/cancelled).
	if clean_category in ("All", "Workflows") and frappe.db.table_exists("Workflow Action"):
		wf_filters: dict = {}
		if clean_user and clean_user in tenant_user_set:
			wf_filters["user"] = clean_user
		actions = frappe.get_all(
			"Workflow Action",
			filters=wf_filters,
			fields=[
				"name",
				"reference_doctype",
				"reference_name",
				"workflow_state",
				"status",
				"user",
				"modified",
			],
			order_by="modified desc",
			limit_page_length=30,
		)
		for a in actions:
			actor = a.user if a.user in tenant_user_set else "Workflow Engine"
			events.append({
				"id": f"wf-{a.name}",
				"timestamp": str(a.modified),
				"category": "Workflows",
				"actor": actor,
				"action": f"Approval {a.status}",
				"details": f"{a.reference_doctype} {a.reference_name} — State: {a.workflow_state}",
				"status": a.status or "Open",
			})

	# 4. Tenant Profile / Settings / Branding updates.
	if clean_category in ("All", "Settings") and frappe.db.exists("DocType", PROFILE_DOCTYPE):
		profile = frappe.get_single(PROFILE_DOCTYPE)
		actor = profile.modified_by if profile.modified_by in tenant_user_set else "Tenant Admin"
		if not clean_user or actor == clean_user:
			events.append({
				"id": f"profile-{profile.modified}",
				"timestamp": str(profile.modified),
				"category": "Settings",
				"actor": actor,
				"action": "Profile / Branding Updated",
				"details": f"Workspace identity: {profile.get('business_name') or 'Netryx Workspace'}",
				"status": "Saved",
			})

	if clean_category != "All":
		events = [e for e in events if e["category"] == clean_category]

	events.sort(key=lambda item: item["timestamp"], reverse=True)
	total = len(events)
	paged = events[clean_offset : clean_offset + clean_limit]

	return {
		"events": paged,
		"total": total,
		"categories": ["All", "Authentication", "Users", "Workflows", "Settings", "Activity"],
		"users": sorted(tenant_users),
	}
