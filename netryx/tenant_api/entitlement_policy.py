"""Pure fail-closed policy for resolving a tenant's entitled modules."""

from collections.abc import Iterable


VALID_ENTITLEMENT_STATUSES = frozenset({"Not Configured", "Active", "Suspended", "Expired"})
WRITE_ALLOWED_STATUSES = frozenset({"Active", "Not Configured"})


def is_write_allowed(status: object) -> bool:
	"""Return True only when the entitlement status permits tenant write operations."""
	return isinstance(status, str) and status in WRITE_ALLOWED_STATUSES


def resolve_entitled_modules(
	status: object,
	explicit_modules: Iterable[str],
	all_modules: Iterable[str],
	unconfigured_modules: Iterable[str],
) -> tuple[list[str], str]:
	"""Resolve effective modules and policy mode from the entitlement state.

	Unknown statuses fail closed even when stale or unexpected module rows exist.
	"""
	if not isinstance(status, str) or status not in VALID_ENTITLEMENT_STATUSES:
		return [], "invalid_status"

	if status in {"Suspended", "Expired"}:
		return [], "restricted"

	configured = [module for module in explicit_modules if isinstance(module, str) and module]
	if configured:
		return configured, "explicit"

	if status == "Active":
		return list(all_modules), "all_included"

	return list(unconfigured_modules), "default_unconfigured"
