"""Whitelisted Frappe API boundary for tenant form customization persistence."""

from __future__ import annotations

import json
import re
from typing import Any

import frappe
from frappe import _

from netryx.customization.field_validation import get_validation_registry_metadata
from netryx.customization.persistence import (
	CustomizationPersistenceError,
	get_customization_history as _get_customization_history,
	get_form_customization as _get_form_customization,
	restore_customization_version as _restore_customization_version,
	save_form_customization as _save_form_customization,
)
from netryx.customization.schema import require_customization_reader

_SAFE_FRAPPE_ERRORS = (
	frappe.ValidationError,
	frappe.PermissionError,
	frappe.AuthenticationError,
	frappe.SessionExpired,
	frappe.CSRFTokenError,
	frappe.TooManyRequestsError,
	frappe.ServiceUnavailableError,
)


def _invoke_service(service, *args, **kwargs):
	"""Preserve expected Frappe errors and mask unexpected exception details from RPC clients."""
	try:
		return service(*args, **kwargs)
	except _SAFE_FRAPPE_ERRORS:
		raise
	except Exception:
		frappe.log_error(title="Netryx Customization API internal error")
		frappe.throw(
			_("The customization request could not be completed."),
			CustomizationPersistenceError,
		)


def _object_argument(value: Any, name: str, *, required: bool = True) -> dict[str, Any] | None:
	"""Parse a dict or JSON object passed by the Frappe RPC transport."""
	if value is None and not required:
		return None
	if isinstance(value, str):
		try:
			value = json.loads(value)
		except (TypeError, ValueError):
			frappe.throw(_("{0} must contain valid JSON.").format(name), frappe.ValidationError)
	if not isinstance(value, dict):
		frappe.throw(_("{0} must be an object.").format(name), frappe.ValidationError)
	return value


def _integer_argument(value: Any, name: str, *, minimum: int) -> int:
	"""Accept an integer or a decimal RPC string; reject bools and fractional values."""
	if isinstance(value, bool):
		frappe.throw(_("{0} must be an integer.").format(name), frappe.ValidationError)
	if isinstance(value, int):
		result = value
	elif isinstance(value, str) and re.fullmatch(r"[0-9]+", value.strip()):
		try:
			result = int(value.strip())
		except (ValueError, OverflowError):
			frappe.throw(_("{0} must be an integer.").format(name), frappe.ValidationError)
	else:
		frappe.throw(_("{0} must be an integer.").format(name), frappe.ValidationError)
	if result < minimum:
		frappe.throw(_("{0} must be at least {1}.").format(name, minimum), frappe.ValidationError)
	return result


@frappe.whitelist(methods=["GET"])
def get_validation_registry() -> dict[str, Any]:
	"""Return read-only international validation types, countries, and fallback options."""
	def _read():
		require_customization_reader()
		return get_validation_registry_metadata()

	return _invoke_service(_read)


@frappe.whitelist(methods=["GET"])
def get_form_customization(doctype: str) -> dict[str, Any]:
	"""Read the current customization for a registered DocType."""
	return _invoke_service(_get_form_customization, doctype)


@frappe.whitelist(methods=["GET"])
def get_customization_history(doctype: str, limit: int | str = 50) -> dict[str, Any]:
	"""Read the bounded customization version history for a registered DocType."""
	clean_limit = _integer_argument(limit, "limit", minimum=1)
	if clean_limit > 200:
		frappe.throw(_("limit cannot exceed 200."), frappe.ValidationError)
	return _invoke_service(_get_customization_history, doctype, limit=clean_limit)


@frappe.whitelist(methods=["POST"])
def save_form_customization(
	payload: dict[str, Any] | str,
	expected_version: int | str,
	change_summary: str,
	layout: dict[str, Any] | str | None = None,
) -> dict[str, Any]:
	"""Validate RPC arguments and delegate the atomic metadata update to persistence."""
	clean_payload = _object_argument(payload, "payload")
	clean_layout = _object_argument(layout, "layout", required=False)
	clean_version = _integer_argument(expected_version, "expected_version", minimum=0)
	if not isinstance(change_summary, str):
		frappe.throw(_("change_summary must be text."), frappe.ValidationError)
	return _invoke_service(
		_save_form_customization,
		clean_payload,
		expected_version=clean_version,
		change_summary=change_summary,
		layout=clean_layout,
	)


@frappe.whitelist(methods=["POST"])
def restore_customization_version(
	doctype: str,
	version_number: int | str,
	expected_version: int | str,
	change_summary: str | None = None,
) -> dict[str, Any]:
	"""Restore a prior snapshot through the persistence service's new-version flow."""
	clean_target_version = _integer_argument(version_number, "version_number", minimum=1)
	clean_expected_version = _integer_argument(expected_version, "expected_version", minimum=0)
	if change_summary is not None and not isinstance(change_summary, str):
		frappe.throw(_("change_summary must be text."), frappe.ValidationError)
	return _invoke_service(
		_restore_customization_version,
		doctype,
		clean_target_version,
		expected_version=clean_expected_version,
		change_summary=change_summary,
	)
