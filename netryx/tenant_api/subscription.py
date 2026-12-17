"""Read-only Tenant Subscription & Usage APIs."""

import frappe
from frappe.utils import date_diff, getdate, today

from netryx.tenant_api.guards import (
	get_entitlement_snapshot,
	get_storage_usage_gb,
	list_tenant_user_names,
	require_tenant_admin,
)


@frappe.whitelist(methods=["GET"])
def get_subscription() -> dict:
	"""Return read-only subscription plan, limits, current usage, and renewal details."""
	require_tenant_admin()

	entitlement = get_entitlement_snapshot()
	active_users = len(list_tenant_user_names(enabled_only=True))
	total_users = len(list_tenant_user_names(enabled_only=False))
	storage_used_gb = get_storage_usage_gb()

	user_limit = entitlement["user_limit"]
	storage_limit_gb = entitlement["storage_limit_gb"]

	days_remaining = None
	if entitlement["expiry_date"]:
		days_remaining = date_diff(getdate(entitlement["expiry_date"]), getdate(today()))

	return {
		"tenant_id": entitlement["tenant_id"],
		"plan": entitlement["plan"],
		"status": entitlement["status"],
		"start_date": entitlement["start_date"],
		"expiry_date": entitlement["expiry_date"],
		"days_remaining": days_remaining,
		"last_synced_at": entitlement["last_synced_at"],
		"usage": {
			"active_users": active_users,
			"total_users": total_users,
			"user_limit": user_limit,
			"user_usage_pct": min(100, round((active_users / user_limit) * 100)) if user_limit > 0 else 0,
			"storage_used_gb": storage_used_gb,
			"storage_limit_gb": storage_limit_gb,
			"storage_usage_pct": (
				min(100, round((storage_used_gb / storage_limit_gb) * 100)) if storage_limit_gb > 0 else 0
			),
		},
		"included_modules": entitlement["modules"],
		"upgrade_info": {
			"managed_by": "Netryx Platform Billing (Super Admin)",
			"note": "Plan tiers, pricing, and quota upgrades are managed centrally by your Netryx platform administrator.",
		},
	}
