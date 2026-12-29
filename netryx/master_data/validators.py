"""Shared strict validation helpers for Phase 4B Tenant Admin Master Data.

Centralizes numeric, currency, ISO date-range, and overlap checks so DocType
controllers and ``netryx/tenant_api/pricing.py`` enforce identical rules.
"""

from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal, InvalidOperation

import frappe
from frappe import _

ISO_DATE_RE = re.compile(r"\A\d{4}-\d{2}-\d{2}\Z")
CURRENCY_CODE_RE = re.compile(r"\A[A-Z]{3}\Z")
MAX_TAX_RATE = Decimal("100")
MAX_PRICE_DECIMALS = 4

SUPPORTED_CURRENCIES: tuple[str, ...] = (
	"USD",
	"EUR",
	"GBP",
	"INR",
	"AUD",
	"CAD",
	"SGD",
	"AED",
	"SAR",
	"JPY",
	"CHF",
	"NZD",
	"CNY",
	"HKD",
	"MYR",
	"ZAR",
)

SUPPORTED_CURRENCY_SET: frozenset[str] = frozenset(SUPPORTED_CURRENCIES)

CURRENCY_DECIMALS: dict[str, int] = {
	"JPY": 0,
}

TAX_TYPES: tuple[str, ...] = (
	"VAT",
	"GST",
	"Sales Tax",
	"Excise",
	"Withholding",
	"Service Tax",
	"Other",
)
TAX_TYPE_SET: frozenset[str] = frozenset(TAX_TYPES)

PRICE_LIST_CLASSIFICATIONS: tuple[str, ...] = ("Selling", "Buying")
PRICE_LIST_CLASSIFICATION_SET: frozenset[str] = frozenset(PRICE_LIST_CLASSIFICATIONS)


def normalize_text(value: object) -> str:
	if value is None:
		return ""
	return re.sub(r"\s+", " ", str(value).strip())


def normalize_code(value: object) -> str:
	return normalize_text(value).upper()


def parse_finite_non_negative_decimal(
	value: object,
	*,
	label: str,
	max_value: Decimal | None = None,
	max_decimals: int | None = None,
) -> Decimal:
	"""Strictly parse a finite non-negative Decimal; rejects bool, NaN, Infinity, and negatives."""
	if isinstance(value, bool) or value is None or value == "":
		raise ValueError(f"{label} must be a valid number.")
	text = str(value).strip()
	if not text:
		raise ValueError(f"{label} must be a valid number.")
	try:
		dec = value if isinstance(value, Decimal) else Decimal(text)
	except (InvalidOperation, ValueError, TypeError):
		raise ValueError(f"{label} must be a valid number.") from None
	if not dec.is_finite():
		raise ValueError(f"{label} must be a finite number.")
	if dec < 0:
		raise ValueError(f"{label} cannot be negative.")
	if max_value is not None and dec > max_value:
		raise ValueError(f"{label} cannot exceed {max_value}.")
	if max_decimals is not None:
		norm = dec.normalize()
		if norm != 0:
			exp = norm.as_tuple().exponent
			places = max(0, -exp) if isinstance(exp, int) else 0
			if places > max_decimals:
				raise ValueError(f"{label} allows at most {max_decimals} decimal place(s).")
	return dec


def parse_iso_date(value: object, *, label: str) -> str | None:
	"""Parse an optional ISO calendar date (YYYY-MM-DD)."""
	if value is None or value == "":
		return None
	if isinstance(value, dt.datetime):
		return value.date().isoformat()
	if isinstance(value, dt.date):
		return value.isoformat()
	if not isinstance(value, str):
		raise ValueError(f"{label} must be in YYYY-MM-DD format.")
	clean = value.strip()
	if not clean:
		return None
	if not ISO_DATE_RE.fullmatch(clean):
		raise ValueError(f"{label} must be in YYYY-MM-DD format.")
	try:
		dt.date.fromisoformat(clean)
	except ValueError:
		raise ValueError(f"{label} is not a valid calendar date.") from None
	return clean


def validate_date_range(
	start_value: object,
	end_value: object,
	*,
	start_label: str = "Effective From",
	end_label: str = "Effective To",
) -> tuple[str | None, str | None]:
	start_date = parse_iso_date(start_value, label=start_label)
	end_date = parse_iso_date(end_value, label=end_label)
	if start_date and end_date and start_date > end_date:
		raise ValueError(f"{start_label} cannot be after {end_label}.")
	return start_date, end_date


def date_ranges_overlap(
	start_a: str | None,
	end_a: str | None,
	start_b: str | None,
	end_b: str | None,
) -> bool:
	"""Return True if two inclusive date ranges overlap (None denotes open bound)."""
	a_lo = dt.date.fromisoformat(start_a) if start_a else dt.date.min
	a_hi = dt.date.fromisoformat(end_a) if end_a else dt.date.max
	b_lo = dt.date.fromisoformat(start_b) if start_b else dt.date.min
	b_hi = dt.date.fromisoformat(end_b) if end_b else dt.date.max
	return a_lo <= b_hi and b_lo <= a_hi


def is_tax_rule_effective(
	is_active: object,
	effective_from: object,
	effective_to: object,
	*,
	on_date: str | None = None,
) -> bool:
	"""Return True only when a Tax Rule is active and within its effective date window."""
	if not int(bool(is_active)):
		return False
	ref_iso = parse_iso_date(on_date, label="Reference date") if on_date else dt.date.today().isoformat()
	start = parse_iso_date(effective_from, label="Effective From")
	end = parse_iso_date(effective_to, label="Effective To")
	if start and ref_iso < start:
		return False
	if end and ref_iso > end:
		return False
	return True


def validate_currency_code(value: object) -> str:
	"""Validate ISO 4217 currency code using Frappe Currency table (when available) or allowlist."""
	code = normalize_code(value)
	if not CURRENCY_CODE_RE.fullmatch(code):
		raise ValueError("Currency must be a valid 3-letter ISO currency code (e.g. USD, EUR, INR).")
	has_currency_table = False
	if getattr(getattr(frappe, "local", None), "db", None):
		has_currency_table = bool(frappe.db.table_exists("Currency"))
	if has_currency_table:
		if not frappe.db.exists("Currency", code):
			if code not in SUPPORTED_CURRENCY_SET:
				raise ValueError(f"Unsupported currency code: '{code}'.")
		else:
			enabled = frappe.db.get_value("Currency", code, "enabled")
			if enabled is not None and not int(enabled):
				raise ValueError(f"Currency '{code}' is disabled on this site.")
	elif code not in SUPPORTED_CURRENCY_SET:
		raise ValueError(f"Unsupported currency code: '{code}'.")
	return code


def get_currency_precision(currency: object) -> int:
	code = normalize_code(currency)
	return CURRENCY_DECIMALS.get(code, 2)


def get_available_currencies() -> list[str]:
	if getattr(getattr(frappe, "local", None), "db", None) and frappe.db.table_exists("Currency"):
		rows = frappe.get_all("Currency", filters={"enabled": 1}, pluck="name", order_by="name asc")
		if rows:
			return sorted({*SUPPORTED_CURRENCIES, *[r for r in rows if CURRENCY_CODE_RE.fullmatch(str(r or ""))]})
	return list(SUPPORTED_CURRENCIES)


def assert_case_insensitive_unique(
	doctype: str,
	field: str,
	value: str,
	*,
	exclude_name: str | None = None,
	label: str | None = None,
) -> None:
	"""Enforce case-insensitive uniqueness on a trimmed field value within the active tenant site."""
	target = normalize_text(value).lower()
	if not target:
		return
	existing = frappe.get_all(doctype, fields=["name", field])
	for row in existing:
		row_name = row.get("name")
		if exclude_name and row_name == exclude_name:
			continue
		if normalize_text(row.get(field)).lower() == target:
			frappe.throw(
				_("{0} '{1}' is already in use ({2}).").format(label or field, value, row_name),
				frappe.DuplicateEntryError,
			)
