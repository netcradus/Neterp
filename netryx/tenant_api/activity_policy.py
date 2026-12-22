"""Pure policy helpers for exposing tenant-scoped activity actors."""

from collections.abc import Collection


def tenant_visible_actor(
	actor: object,
	tenant_users: Collection[str],
	*,
	fallback: str | None = None,
) -> str | None:
	"""Return a tenant user actor, a safe fallback for a missing actor, or None.

	Named users outside the tenant directory are intentionally hidden instead of
	being rendered as audit actors in the Tenant Admin workspace.
	"""
	if not isinstance(actor, str) or not actor.strip():
		return fallback

	clean_actor = actor.strip()
	return clean_actor if clean_actor in tenant_users else None
