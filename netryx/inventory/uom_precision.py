"""Configurable UOM-based quantity precision policy for Netryx Inventory.

Design guarantees:
- Countable units (Nos, Pcs, Pieces, Box, Set, etc.) default to whole numbers (precision=0).
- Measurable units (KG, Litre, Metre, etc.) default to fractional precision (default 3, configurable 0..6).
- Unknown custom UOMs default to fractional (precision=3) so measurable units are never forced to integers.
- Tenant overrides live in Frappe site default ``netryx_uom_precision_settings`` (zero breaking DDL).
- Existing ledger values are NEVER rounded or modified; formatting only strips redundant trailing zeros.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

UOM_SETTINGS_DEFAULT_KEY = "netryx_uom_precision_settings"
MIN_PRECISION = 0
MAX_PRECISION = 6
DEFAULT_FRACTIONAL_PRECISION = 3
MAX_UOM_NAME_LENGTH = 30
_WHITESPACE_RE = re.compile(r"\s+")

WHOLE_NUMBER_UOMS: frozenset[str] = frozenset(
	{
		"nos", "no", "number", "numbers",
		"pc", "pcs", "piece", "pieces",
		"unit", "units", "ea", "each",
		"box", "boxes",
		"set", "sets",
		"pair", "pairs",
		"pack", "packs", "pkt", "packet", "packets",
		"carton", "cartons", "ctn",
		"bag", "bags",
		"bottle", "bottles",
		"can", "cans",
		"roll", "rolls",
		"sheet", "sheets",
		"bundle", "bundles",
		"dozen", "dz",
		"tray", "trays",
		"crate", "crates",
		"pallet", "pallets",
		"item", "items",
		"kit", "kits",
	}
)

FRACTIONAL_UOMS: frozenset[str] = frozenset(
	{
		"kg", "kgs", "kilogram", "kilograms",
		"g", "gm", "gms", "gram", "grams", "mg", "milligram",
		"ton", "tonne", "tonnes", "mt",
		"lb", "lbs", "oz",
		"l", "lt", "ltr", "litre", "litres", "liter", "liters",
		"ml", "millilitre", "milliliter",
		"m", "mtr", "meter", "meters", "metre", "metres",
		"cm", "mm", "km",
		"ft", "foot", "feet", "in", "inch", "inches", "yd", "yard", "yards",
		"sqm", "sqft", "cbm", "cft",
		"hr", "hrs", "hour", "hours", "min", "minute", "minutes", "sec", "day", "days",
	}
)


def normalize_uom_key(uom: object) -> str:
	if not isinstance(uom, str):
		return "nos"
	cleaned = _WHITESPACE_RE.sub(" ", uom.strip()).lower()
	return cleaned or "nos"


def _default_rule(key: str) -> dict[str, Any]:
	if key in WHOLE_NUMBER_UOMS:
		return {"must_be_whole_number": True, "precision": 0}
	return {"must_be_whole_number": False, "precision": DEFAULT_FRACTIONAL_PRECISION}


def _to_decimal(value: object, *, label: str = "Quantity") -> Decimal:
	if isinstance(value, bool) or value is None or value == "":
		raise ValueError(f"{label} must be a valid number.")
	try:
		dec = value if isinstance(value, Decimal) else Decimal(str(value).strip())
	except (InvalidOperation, ValueError, TypeError):
		raise ValueError(f"{label} must be a valid number.") from None
	if not dec.is_finite():
		raise ValueError(f"{label} must be a finite number.")
	return dec


def _decimal_places(dec: Decimal) -> int:
	normalized = dec.normalize()
	if normalized == 0:
		return 0
	exp = normalized.as_tuple().exponent
	return max(0, -exp) if isinstance(exp, int) else 0


def load_uom_precision_overrides() -> dict[str, dict[str, Any]]:
	"""Read optional tenant-configured UOM precision overrides from Frappe defaults."""
	try:
		from frappe.defaults import get_defaults_for

		raw = get_defaults_for("__default").get(UOM_SETTINGS_DEFAULT_KEY)
	except Exception:
		return {}
	if not raw:
		return {}
	try:
		parsed = json.loads(raw) if isinstance(raw, str) else raw
	except (ValueError, TypeError):
		return {}
	if not isinstance(parsed, Mapping):
		return {}
	return normalize_uom_overrides(parsed, strict=False)


def validate_precision_int(raw_prec: object, *, label: str = "Quantity precision") -> int:
	"""Strictly validate quantity precision as a real integer in [MIN_PRECISION, MAX_PRECISION].

	Rejects booleans, floats (including 1.5, 2.0, NaN, Infinity), None, and strings.
	"""
	if type(raw_prec) is not int:
		raise ValueError(f"{label} must be an integer between {MIN_PRECISION} and {MAX_PRECISION}.")
	if not MIN_PRECISION <= raw_prec <= MAX_PRECISION:
		raise ValueError(f"{label} must be between {MIN_PRECISION} and {MAX_PRECISION}.")
	return raw_prec


def sync_uom_override(
	uom_label: str,
	*,
	must_be_whole_number: bool,
	precision: int,
	remove: bool = False,
	previous_uom_label: str | None = None,
) -> dict[str, dict[str, Any]]:
	"""Safely sync a single UOM Master rule into ``netryx_uom_precision_settings``.

	Preserves unrelated overrides and never modifies historical stock ledger records.
	"""
	from frappe.defaults import set_default

	clean_label = _WHITESPACE_RE.sub(" ", str(uom_label or "").strip())
	if not clean_label:
		raise ValueError("UOM name must be non-empty text.")
	key = normalize_uom_key(clean_label)

	current = load_uom_precision_overrides()
	if previous_uom_label:
		prev_key = normalize_uom_key(previous_uom_label)
		if prev_key != key:
			current.pop(prev_key, None)

	if remove:
		current.pop(key, None)
	else:
		whole = bool(must_be_whole_number)
		prec = 0 if whole else validate_precision_int(precision, label=f"Precision for UOM '{clean_label}'")
		if prec == 0:
			whole = True
		current[key] = {
			"uom": clean_label,
			"must_be_whole_number": whole,
			"precision": prec,
		}

	set_default(UOM_SETTINGS_DEFAULT_KEY, json.dumps(current, sort_keys=True), parent="__default")
	return current


def normalize_uom_overrides(
	raw_settings: Mapping[str, Any],
	*,
	strict: bool = True,
) -> dict[str, dict[str, Any]]:
	"""Validate and normalize a UOM precision override dictionary."""
	if not isinstance(raw_settings, Mapping):
		raise ValueError("UOM precision settings must be an object.")
	out: dict[str, dict[str, Any]] = {}
	for raw_uom, raw_rule in raw_settings.items():
		if not isinstance(raw_uom, str) or not raw_uom.strip():
			if strict:
				raise ValueError("UOM name must be non-empty text.")
			continue
		clean_label = _WHITESPACE_RE.sub(" ", raw_uom.strip())
		if len(clean_label) > MAX_UOM_NAME_LENGTH:
			if strict:
				raise ValueError(f"UOM name '{clean_label}' must be {MAX_UOM_NAME_LENGTH} characters or fewer.")
			continue
		if not isinstance(raw_rule, Mapping):
			if strict:
				raise ValueError(f"Settings for UOM '{clean_label}' must be an object.")
			continue
		raw_whole = raw_rule.get("must_be_whole_number", False)
		if isinstance(raw_whole, bool):
			must_be_whole = raw_whole
		elif isinstance(raw_whole, (int, str)) and str(raw_whole).strip().lower() in ("0", "1", "true", "false"):
			must_be_whole = str(raw_whole).strip().lower() in ("1", "true")
		else:
			if strict:
				raise ValueError(f"Whole-number flag for UOM '{clean_label}' must be true or false.")
			continue

		if must_be_whole:
			precision = 0
		else:
			raw_prec = raw_rule.get("precision", DEFAULT_FRACTIONAL_PRECISION)
			try:
				precision = validate_precision_int(raw_prec, label=f"Precision for UOM '{clean_label}'")
			except ValueError:
				if strict:
					raise
				continue
			if precision == 0:
				must_be_whole = True

		key = normalize_uom_key(clean_label)
		if key in out:
			if strict:
				raise ValueError(f"Duplicate UOM setting after normalization: '{clean_label}'.")
			continue
		out[key] = {
			"uom": clean_label,
			"must_be_whole_number": must_be_whole,
			"precision": precision,
		}
	return out


def get_uom_rule(uom: object, *, settings: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, Any]:
	"""Return effective ``{uom, must_be_whole_number, precision}`` rule for a UOM."""
	display_uom = _WHITESPACE_RE.sub(" ", uom.strip()) if isinstance(uom, str) and uom.strip() else "Nos"
	key = normalize_uom_key(display_uom)
	try:
		overrides = normalize_uom_overrides(
			settings if settings is not None else load_uom_precision_overrides(),
			strict=False,
		)
	except (TypeError, ValueError):
		overrides = {}
	if key in overrides:
		rule = overrides[key]
		return {
			"uom": display_uom,
			"must_be_whole_number": bool(rule.get("must_be_whole_number", False)),
			"precision": 0 if rule.get("must_be_whole_number") else int(rule.get("precision", DEFAULT_FRACTIONAL_PRECISION)),
		}
	base = _default_rule(key)
	return {"uom": display_uom, **base}


def get_effective_uom_settings_payload(overrides: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, Any]:
	"""Return built-in defaults plus active tenant overrides for UI synchronization."""
	active_overrides = dict(overrides) if overrides is not None else load_uom_precision_overrides()
	return {
		"whole_number_uoms": sorted(WHOLE_NUMBER_UOMS),
		"fractional_uoms": sorted(FRACTIONAL_UOMS),
		"default_fractional_precision": DEFAULT_FRACTIONAL_PRECISION,
		"min_precision": MIN_PRECISION,
		"max_precision": MAX_PRECISION,
		"overrides": active_overrides,
	}


def is_whole_number_qty(value: object) -> bool:
	dec = _to_decimal(value)
	return dec == dec.to_integral_value()


def validate_quantity_for_uom(
	qty: object,
	uom: object,
	*,
	settings: Mapping[str, Mapping[str, Any]] | None = None,
	field_label: str = "Quantity",
) -> int | float:
	"""Validate ``qty`` strictly against UOM precision without silently rounding.

	Returns ``int`` when ``qty`` is an exact whole number, otherwise ``float``.
	Raises ``ValueError`` when fractional digits violate the UOM policy.
	"""
	dec = _to_decimal(qty, label=field_label)
	rule = get_uom_rule(uom, settings=settings)
	places = _decimal_places(dec)
	if rule["must_be_whole_number"]:
		if places > 0:
			raise ValueError(
				f"{field_label} for UOM '{rule['uom']}' must be a whole number (received {format_quantity(dec)})."
			)
		return int(dec.to_integral_value())

	max_prec = int(rule["precision"])
	if places > max_prec:
		raise ValueError(
			f"{field_label} for UOM '{rule['uom']}' allows at most {max_prec} decimal place(s) (received {format_quantity(dec)})."
		)
	if places == 0:
		return int(dec.to_integral_value())
	return float(dec)


def coerce_quantity_value(qty: object) -> int | float:
	"""Preserve exact numeric value while returning ``int`` for exact whole numbers."""
	if qty is None or qty == "":
		return 0
	dec = _to_decimal(qty)
	if dec == dec.to_integral_value():
		return int(dec.to_integral_value())
	return float(dec.normalize())


def format_quantity(qty: object) -> str:
	"""Format a quantity cleanly without redundant trailing zeros or silent rounding."""
	if qty is None or qty == "":
		return "0"
	dec = _to_decimal(qty)
	normalized = dec.normalize()
	if normalized == 0:
		return "0"
	if normalized == normalized.to_integral_value():
		return str(int(normalized.to_integral_value()))
	return format(normalized, "f").rstrip("0").rstrip(".")
