"""Central schema registry and locked-field policy for Netryx ERP customization (M1).

This module defines the authoritative, runtime-immutable allowlist of customizable
ERP forms, the locked-field policy, module-to-form mappings, and explicitly
excluded DocTypes. No database tables, DocTypes, Custom Fields, or Property
Setters are created or mutated here.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

_APP_ROOT = Path(__file__).resolve().parents[1]

# --- Field & Operation Protection Policies -----------------------------------

SYSTEM_LOCKED_FIELDS: frozenset[str] = frozenset(
	{
		# Document identity & naming
		"name",
		"naming_series",
		"naming_rule",
		# Document lifecycle
		"docstatus",
		"status",
		"amended_from",
		# Ownership & audit timestamps
		"owner",
		"creation",
		"modified",
		"modified_by",
		# Frappe structural/child metadata
		"idx",
		"parent",
		"parenttype",
		"parentfield",
		"doctype",
		# Workflow & approval enforcement
		"workflow_state",
		"approval_status",
		"approval_request",
		# Internal tenant, invoice, payment & customization keys
		"tenant_id",
		"active_invoice_key",
		"payment_status",
		"custom_fields",
		"form_version_no",
	}
)

# Exact data fields of Netryx Stock Ledger Entry (netryx_stock_ledger_entry.json).
STOCK_LEDGER_PROTECTED_FIELDS: frozenset[str] = frozenset(
	{
		"posting_datetime",
		"item",
		"warehouse",
		"uom",
		"voucher_doctype",
		"voucher_name",
		"voucher_detail_no",
		"qty_delta",
		"balance_qty_after",
		"valuation_rate",
		"stock_value_delta",
		"is_reversal",
		"reversal_of",
		"posted_by",
		"remarks",
	}
)

# Centralized stock ledger operations that must never be exposed via customization.
PROTECTED_STOCK_OPERATIONS: frozenset[str] = frozenset(
	{
		"netryx.inventory.stock_ledger.post_stock_entries",
		"netryx.inventory.stock_ledger.reverse_stock_entries",
		"netryx.inventory.stock_ledger.get_stock_balance",
		"netryx.inventory.stock_ledger._lock_masters",
	}
)

# Security, platform, workflow, and Super Admin DocTypes excluded permanently.
PROTECTED_SECURITY_DOCTYPES: frozenset[str] = frozenset(
	{
		"User",
		"Role",
		"Has Role",
		"Custom DocPerm",
		"DocPerm",
		"DocType",
		"Custom Field",
		"Property Setter",
		"System Settings",
		"Comment",
		"File",
		"Notification Log",
		"Workflow",
		"Workflow State",
		"Workflow Action",
		"Workflow Action Master",
		"Netryx Tenant Profile",
		"Netryx Tenant Entitlement",
		"Netryx Entitled Module",
		"Netryx User Module Access",
		"Netryx Workflow Definition",
		"Netryx Approval Matrix Rule",
		"Netryx Approval Request",
		"Netryx Approval Task",
		"Netryx Approval Log",
		# Super Admin DocTypes (never touch or expose to Tenant Admin customization)
		"Netryx Plan",
		"Netryx Platform Settings",
		"Netryx Support Request",
		"Netryx Tenant",
		"Netryx Tenant Sector",
	}
)

# Explicitly excluded operational/child DocTypes with reasons (read-only mapping).
EXCLUDED_DOCTYPES: Mapping[str, str] = MappingProxyType(
	{
		"Netryx Stock Ledger Entry": (
			"Immutable append-only stock movement ledger; single source of truth for stock balances."
		),
		"Netryx Stock Line": (
			"Internal child line table managed via parent inventory vouchers; direct customization disabled in M1."
		),
	}
)

# Strict allowlist of field types permitted for future Tenant Admin custom fields.
ALLOWED_CUSTOM_FIELDTYPES: tuple[str, ...] = (
	"Data",
	"Small Text",
	"Long Text",
	"Int",
	"Float",
	"Currency",
	"Date",
	"Datetime",
	"Check",
	"Select",
	"Link",
)

TEXT_CUSTOM_FIELDTYPES: frozenset[str] = frozenset({"Data", "Small Text", "Long Text"})
NUMERIC_CUSTOM_FIELDTYPES: frozenset[str] = frozenset({"Int", "Float", "Currency"})

# Explicitly forbidden field types (code execution, raw HTML, schema mutation, file uploads, etc.).
FORBIDDEN_CUSTOM_FIELDTYPES: frozenset[str] = frozenset(
	{
		"Code",
		"HTML",
		"HTML Editor",
		"Markdown Editor",
		"Text Editor",
		"Password",
		"Dynamic Link",
		"Table",
		"Table MultiSelect",
		"Attach",
		"Attach Image",
		"Button",
		"Signature",
		"JSON",
		"Geolocation",
		"Icon",
		"Color",
		"Rating",
		"Barcode",
		"Read Only",
	}
)

# Verified operational masters permitted as Link targets for future custom Link fields.
ALLOWED_LINK_TARGETS: frozenset[str] = frozenset(
	{
		"Netryx Customer",
		"Netryx Supplier",
		"Netryx Item",
		"Netryx Warehouse",
	}
)

# --- Module Mappings ---------------------------------------------------------

IMPLEMENTED_MODULE_IDS: tuple[str, ...] = ("Masters", "Inventory")

# Future module identifiers only — no hypothetical DocTypes are registered in M1,
# and existing guards.py entitlement behavior is NOT modified.
FUTURE_MODULE_IDS: tuple[str, ...] = ("Purchasing", "Sales", "Finance", "Form Builder")


@dataclass(frozen=True)
class FormRegistryEntry:
	"""Immutable metadata & field-locking specification for one customizable Netryx form."""

	doctype: str
	module: str
	json_relpath: str
	label: str
	is_submittable: bool
	supported_base_fields: tuple[str, ...]
	base_required_fields: tuple[str, ...]
	form_locked_fields: tuple[str, ...]
	configurable_fields: tuple[str, ...]
	extensible_select_fields: tuple[str, ...] = ()
	allowed_custom_fieldtypes: tuple[str, ...] = ALLOWED_CUSTOM_FIELDTYPES
	allowed_link_targets: tuple[str, ...] = tuple(sorted(ALLOWED_LINK_TARGETS))
	allow_custom_fields: bool = True

	@property
	def locked_fields(self) -> frozenset[str]:
		"""Union of global system locks and form-specific protected fields."""
		return SYSTEM_LOCKED_FIELDS | frozenset(self.form_locked_fields)


# Only verified existing Phase 3 Masters & Inventory DocTypes are registered here.
# Note: Netryx Item.reorder_level remains configurable because it drives only the
# low_stock display warning in stock_ledger.py and never affects stock balances.
FORM_REGISTRY: Mapping[str, FormRegistryEntry] = MappingProxyType(
	{
		"Netryx Customer": FormRegistryEntry(
			doctype="Netryx Customer",
			module="Masters",
			json_relpath="netryx/doctype/netryx_customer/netryx_customer.json",
			label="Customer",
			is_submittable=False,
			supported_base_fields=(
				"customer_code",
				"customer_name",
				"status",
				"email",
				"phone",
				"credit_limit",
				"payment_terms_days",
				"tax_id",
				"billing_address",
				"shipping_address",
				"notes",
			),
			base_required_fields=("customer_code", "customer_name", "status"),
			form_locked_fields=("customer_code", "status", "credit_limit", "payment_terms_days"),
			configurable_fields=(
				"customer_name",
				"email",
				"phone",
				"tax_id",
				"billing_address",
				"shipping_address",
				"notes",
			),
			extensible_select_fields=(),
		),
		"Netryx Supplier": FormRegistryEntry(
			doctype="Netryx Supplier",
			module="Masters",
			json_relpath="netryx/doctype/netryx_supplier/netryx_supplier.json",
			label="Supplier",
			is_submittable=False,
			supported_base_fields=(
				"supplier_code",
				"supplier_name",
				"status",
				"email",
				"phone",
				"lead_time_days",
				"payment_terms_days",
				"tax_id",
				"address",
				"notes",
			),
			base_required_fields=("supplier_code", "supplier_name", "status"),
			form_locked_fields=("supplier_code", "status", "payment_terms_days"),
			configurable_fields=(
				"supplier_name",
				"email",
				"phone",
				"lead_time_days",
				"tax_id",
				"address",
				"notes",
			),
			extensible_select_fields=(),
		),
		"Netryx Item": FormRegistryEntry(
			doctype="Netryx Item",
			module="Masters",
			json_relpath="netryx/doctype/netryx_item/netryx_item.json",
			label="Item / SKU",
			is_submittable=False,
			supported_base_fields=(
				"item_code",
				"item_name",
				"item_group",
				"uom",
				"status",
				"is_stock_item",
				"standard_buy_rate",
				"standard_sell_rate",
				"reorder_level",
				"default_warehouse",
				"description",
			),
			base_required_fields=("item_code", "item_name", "uom", "status"),
			form_locked_fields=(
				"item_code",
				"uom",
				"status",
				"is_stock_item",
				"standard_buy_rate",
				"standard_sell_rate",
			),
			configurable_fields=(
				"item_name",
				"item_group",
				"reorder_level",
				"default_warehouse",
				"description",
			),
			extensible_select_fields=(),
		),
		"Netryx Warehouse": FormRegistryEntry(
			doctype="Netryx Warehouse",
			module="Masters",
			json_relpath="netryx/doctype/netryx_warehouse/netryx_warehouse.json",
			label="Warehouse",
			is_submittable=False,
			supported_base_fields=(
				"warehouse_code",
				"warehouse_name",
				"status",
				"is_default",
				"address",
				"notes",
			),
			base_required_fields=("warehouse_code", "warehouse_name", "status"),
			form_locked_fields=("warehouse_code", "status", "is_default"),
			configurable_fields=("warehouse_name", "address", "notes"),
			extensible_select_fields=(),
		),
		"Netryx Stock Transfer": FormRegistryEntry(
			doctype="Netryx Stock Transfer",
			module="Inventory",
			json_relpath="netryx/doctype/netryx_stock_transfer/netryx_stock_transfer.json",
			label="Stock Transfer",
			is_submittable=True,
			supported_base_fields=(
				"posting_date",
				"from_warehouse",
				"to_warehouse",
				"total_qty",
				"status",
				"remarks",
				"items",
				"amended_from",
			),
			base_required_fields=("posting_date", "from_warehouse", "to_warehouse", "items"),
			form_locked_fields=(
				"posting_date",
				"from_warehouse",
				"to_warehouse",
				"total_qty",
				"status",
				"items",
				"amended_from",
			),
			configurable_fields=("remarks",),
			extensible_select_fields=(),
		),
		"Netryx Stock Adjustment": FormRegistryEntry(
			doctype="Netryx Stock Adjustment",
			module="Inventory",
			json_relpath="netryx/doctype/netryx_stock_adjustment/netryx_stock_adjustment.json",
			label="Stock Adjustment",
			is_submittable=True,
			supported_base_fields=(
				"posting_date",
				"warehouse",
				"adjustment_type",
				"direction",
				"total_qty",
				"status",
				"reason",
				"items",
				"amended_from",
			),
			base_required_fields=(
				"posting_date",
				"warehouse",
				"adjustment_type",
				"direction",
				"reason",
				"items",
			),
			form_locked_fields=(
				"posting_date",
				"warehouse",
				"direction",
				"total_qty",
				"status",
				"items",
				"amended_from",
			),
			configurable_fields=("adjustment_type", "reason"),
			# Base options (Opening, Count, Damage, Found) must be preserved; tenants may only append.
			extensible_select_fields=("adjustment_type",),
		),
	}
)

MODULE_FORM_MAP: Mapping[str, tuple[str, ...]] = MappingProxyType(
	{
		"Masters": (
			"Netryx Customer",
			"Netryx Supplier",
			"Netryx Item",
			"Netryx Warehouse",
		),
		"Inventory": (
			"Netryx Stock Transfer",
			"Netryx Stock Adjustment",
		),
	}
)

FUTURE_MODULE_FORM_MAP: Mapping[str, tuple[str, ...]] = MappingProxyType(
	{module_id: () for module_id in FUTURE_MODULE_IDS}
)


def is_excluded_doctype(doctype: object) -> bool:
	"""Return True if a DocType string is explicitly excluded or security-protected."""
	if not isinstance(doctype, str):
		return False
	clean = doctype.strip()
	return clean in EXCLUDED_DOCTYPES or clean in PROTECTED_SECURITY_DOCTYPES


def get_exclusion_reason(doctype: object) -> str | None:
	"""Return the human-readable exclusion reason for a non-customizable DocType."""
	if not isinstance(doctype, str):
		return None
	clean = doctype.strip()
	if clean in EXCLUDED_DOCTYPES:
		return EXCLUDED_DOCTYPES[clean]
	if clean in PROTECTED_SECURITY_DOCTYPES:
		return "Protected security, platform, workflow, or Super Admin DocType."
	return None


def _has_duplicates(values: tuple[str, ...]) -> list[str]:
	seen: set[str] = set()
	dups: list[str] = []
	for v in values:
		if v in seen and v not in dups:
			dups.append(v)
		seen.add(v)
	return dups


def validate_registry_integrity(
	registry: Mapping[str, FormRegistryEntry] | None = None,
	*,
	module_form_map: Mapping[str, tuple[str, ...]] | None = None,
	check_json_files: bool = True,
) -> list[str]:
	"""Validate registry entries for exclusions, duplicates, module drift, and JSON consistency."""
	target = FORM_REGISTRY if registry is None else registry
	target_mod_map = MODULE_FORM_MAP if (module_form_map is None and registry is None) else module_form_map
	errors: list[str] = []

	for key, entry in target.items():
		if key != entry.doctype:
			errors.append(f"Registry key '{key}' does not match entry doctype '{entry.doctype}'.")
		if is_excluded_doctype(entry.doctype):
			errors.append(
				f"Excluded/protected DocType '{entry.doctype}' must never appear in FORM_REGISTRY."
			)
		if entry.module not in IMPLEMENTED_MODULE_IDS:
			errors.append(
				f"Entry '{entry.doctype}' references unimplemented module '{entry.module}'."
			)

		for tuple_name in (
			"supported_base_fields",
			"base_required_fields",
			"form_locked_fields",
			"configurable_fields",
			"extensible_select_fields",
		):
			dups = _has_duplicates(getattr(entry, tuple_name))
			if dups:
				errors.append(f"'{entry.doctype}' has duplicate entries in {tuple_name}: {dups}")

		supported = set(entry.supported_base_fields)
		configurable = set(entry.configurable_fields)
		locked = entry.locked_fields
		required = set(entry.base_required_fields)
		extensible = set(entry.extensible_select_fields)

		if not configurable.issubset(supported):
			errors.append(
				f"'{entry.doctype}' configurable_fields outside supported_base_fields: "
				f"{sorted(configurable - supported)}"
			)
		if configurable & locked:
			errors.append(
				f"'{entry.doctype}' has fields marked both configurable and locked: "
				f"{sorted(configurable & locked)}"
			)
		if not required.issubset(supported):
			errors.append(
				f"'{entry.doctype}' base_required_fields outside supported_base_fields: "
				f"{sorted(required - supported)}"
			)
		if not extensible.issubset(configurable):
			errors.append(
				f"'{entry.doctype}' extensible_select_fields must be configurable: "
				f"{sorted(extensible - configurable)}"
			)
		if not set(entry.allowed_custom_fieldtypes).issubset(ALLOWED_CUSTOM_FIELDTYPES):
			errors.append(f"'{entry.doctype}' allows unauthorized custom field types.")
		if not set(entry.allowed_link_targets).issubset(ALLOWED_LINK_TARGETS):
			errors.append(f"'{entry.doctype}' allows unauthorized Link targets.")
		if set(entry.allowed_link_targets) & PROTECTED_SECURITY_DOCTYPES:
			errors.append(f"'{entry.doctype}' exposes a protected security DocType as Link target.")

		if check_json_files:
			json_path = _APP_ROOT / entry.json_relpath
			if not json_path.is_file():
				errors.append(f"'{entry.doctype}' JSON definition not found at '{entry.json_relpath}'.")
			else:
				with json_path.open("r", encoding="utf-8") as fh:
					raw_doc = json.load(fh)
				if raw_doc.get("name") != entry.doctype:
					errors.append(f"'{entry.doctype}' JSON name mismatch: '{raw_doc.get('name')}'.")
				if bool(int(raw_doc.get("is_submittable") or 0)) != entry.is_submittable:
					errors.append(f"'{entry.doctype}' is_submittable mismatch against JSON.")
				fields_by_name = {
					f.get("fieldname"): f
					for f in (raw_doc.get("fields") or [])
					if f.get("fieldname")
				}
				for ext_field in entry.extensible_select_fields:
					fmeta = fields_by_name.get(ext_field)
					if not fmeta or fmeta.get("fieldtype") != "Select":
						errors.append(
							f"'{entry.doctype}' extensible_select_fields entry '{ext_field}' is not a Select field."
						)

	if target_mod_map is not None:
		mapped_doctypes: set[str] = set()
		for mod_id, doctypes in target_mod_map.items():
			if mod_id not in IMPLEMENTED_MODULE_IDS:
				errors.append(f"MODULE_FORM_MAP references unknown module '{mod_id}'.")
			dups = _has_duplicates(doctypes)
			if dups:
				errors.append(f"MODULE_FORM_MAP['{mod_id}'] contains duplicate DocTypes: {dups}")
			for dt_name in doctypes:
				if dt_name not in target:
					errors.append(
						f"MODULE_FORM_MAP['{mod_id}'] references unregistered DocType '{dt_name}'."
					)
				elif target[dt_name].module != mod_id:
					errors.append(
						f"MODULE_FORM_MAP drift: '{dt_name}' mapped to '{mod_id}' but registered under '{target[dt_name].module}'."
					)
				mapped_doctypes.add(dt_name)
		unmapped = set(target.keys()) - mapped_doctypes
		if unmapped:
			errors.append(f"Registered DocTypes missing from MODULE_FORM_MAP: {sorted(unmapped)}")

	return errors
