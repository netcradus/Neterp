"""Reusable, international, configurable custom-field validation engine (M2.2.6).

Design principles:
- Explicitly international: NO India (IN) / GSTIN rule exists in this registry.
  Validation never infers a country from a field label such as "GST Number".
- Strictly format/syntax (and officially published deterministic checksum) checks only.
  Never claims official government registration verification.
- Single authoritative source of truth for backend enforcement and UI metadata.
- Unsupported countries/ID types apply only the configured safe fallback rule, never
  another country's rule.
- Reuses Netryx's existing safe-regex engine for all Tenant Admin custom regexes.
"""

from __future__ import annotations

import datetime as dt
import math
import re
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Callable, Mapping

import frappe
from frappe import _

VERIFICATION_NOTICE = "Format/syntax validation only — does not verify official government registration."
VERIFICATION_SCOPE = "format_only"

MAX_VALIDATION_INPUT_LENGTH = 200
MAX_COUNTRY_CODE_LENGTH = 2

GENERIC_VALIDATION_TYPES: tuple[dict[str, str], ...] = (
	{"value": "none", "label": "None", "hint": "No extra format rule"},
	{"value": "email", "label": "Email", "hint": "Standard email address (e.g. name@company.com)"},
	{"value": "phone", "label": "Phone", "hint": "International phone number (7–15 digits, optional +)"},
	{"value": "url", "label": "URL", "hint": "Web URL starting with http:// or https://"},
	{"value": "numeric", "label": "Numeric", "hint": "Integer or decimal number"},
	{"value": "integer", "label": "Integer", "hint": "Whole number (no decimals)"},
	{"value": "decimal", "label": "Decimal", "hint": "Finite decimal number"},
	{"value": "date", "label": "Date", "hint": "ISO calendar date (YYYY-MM-DD)"},
	{"value": "alphanumeric", "label": "Alphanumeric", "hint": "Letters and digits only (A–Z, a–z, 0–9)"},
	{"value": "tax_id", "label": "Tax / Business ID", "hint": "Country-specific syntax/format validation"},
	{"value": "custom_regex", "label": "Custom Regex", "hint": "Tenant Admin safe regular expression"},
)

ALLOWED_VALIDATION_TYPES: frozenset[str] = frozenset(item["value"] for item in GENERIC_VALIDATION_TYPES)

FALLBACK_POLICIES: tuple[dict[str, str], ...] = (
	{"value": "allow_any", "label": "Allow any plain text", "hint": "Safe fallback for unsupported countries or ID types"},
	{"value": "alphanumeric", "label": "Alphanumeric only", "hint": "Require ASCII letters and digits only"},
	{"value": "custom_regex", "label": "Custom regex", "hint": "Apply the configured safe custom regular expression"},
)
ALLOWED_FALLBACK_POLICIES: frozenset[str] = frozenset(item["value"] for item in FALLBACK_POLICIES)

# Fieldtype compatibility allowlists.
TEXT_CAPABLE_FIELDTYPES: frozenset[str] = frozenset({"Data", "Small Text", "Long Text"})
NUMERIC_FIELDTYPES: frozenset[str] = frozenset({"Int", "Float", "Currency"})
VALIDATION_TYPE_FIELDTYPES: Mapping[str, frozenset[str]] = MappingProxyType(
	{
		"none": TEXT_CAPABLE_FIELDTYPES | NUMERIC_FIELDTYPES | frozenset({"Date", "Datetime", "Check", "Select", "Link"}),
		"email": TEXT_CAPABLE_FIELDTYPES,
		"phone": TEXT_CAPABLE_FIELDTYPES,
		"url": TEXT_CAPABLE_FIELDTYPES,
		"numeric": TEXT_CAPABLE_FIELDTYPES | NUMERIC_FIELDTYPES,
		"integer": TEXT_CAPABLE_FIELDTYPES | frozenset({"Int"}),
		"decimal": TEXT_CAPABLE_FIELDTYPES | frozenset({"Float", "Currency"}),
		"date": TEXT_CAPABLE_FIELDTYPES | frozenset({"Date"}),
		"alphanumeric": TEXT_CAPABLE_FIELDTYPES,
		"tax_id": TEXT_CAPABLE_FIELDTYPES,
		"custom_regex": TEXT_CAPABLE_FIELDTYPES,
	}
)

# --- Generic Regexes ---------------------------------------------------------

_EMAIL_RE = re.compile(r"\A[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+\Z")
_PHONE_CHARS_RE = re.compile(r"\A\+?[0-9()\-\s]{7,25}\Z")
_URL_RE = re.compile(r"\Ahttps?://[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*(?::\d{1,5})?(?:/[^\s<>\"']*)?\Z", re.I)
_INTEGER_RE = re.compile(r"\A[+-]?\d+\Z")
_DECIMAL_RE = re.compile(r"\A[+-]?(?:\d+\.\d+|\d+|\.\d+)\Z")
_DATE_ISO_RE = re.compile(r"\A\d{4}-\d{2}-\d{2}\Z")
_ALNUM_RE = re.compile(r"\A[A-Za-z0-9]+\Z")
_COUNTRY_CODE_RE = re.compile(r"\A[A-Z]{2}\Z")
_ID_TYPE_RE = re.compile(r"\A[a-z][a-z0-9_]{1,30}\Z")

# --- Authoritative International Country Tax/Business ID Validators ----------

# IRS unassigned/invalid 2-digit EIN prefixes (verified against irs.gov EIN prefix list).
_US_INVALID_EIN_PREFIXES: frozenset[str] = frozenset(
	{"00", "07", "08", "09", "17", "18", "19", "28", "29", "49", "69", "70", "78", "79", "89", "96", "97"}
)
_US_EIN_RE = re.compile(r"\A(\d{2})-(\d{7})\Z")

# UK HMRC VAT formats: standard 9-digit / branch 12-digit (optional GB or NI XI prefix), GD000-499, HA500-999.
_GB_VAT_STD_RE = re.compile(r"\A(?:GB|XI)?(?:\d{9}|\d{12})\Z")
_GB_VAT_GOV_RE = re.compile(r"\A(?:GB)?(?:GD(?:[0-4]\d{2})|HA(?:[5-9]\d{2}))\Z")

# Germany BZSt USt-IdNr.: DE + 9 digits with ISO/IEC 7064 Mod 11, 10 check digit.
_DE_VAT_RE = re.compile(r"\ADE(\d{9})\Z")

# France TVA intracommunautaire: FR + 2-char key (excluding O/I) + 9-digit SIREN.
_FR_VAT_RE = re.compile(r"\AFR([0-9A-HJ-NP-Z]{2})(\d{9})\Z")

# Australia ABR/ATO ABN: 11 digits with Modulus 89 checksum.
_AU_ABN_RE = re.compile(r"\A\d{11}\Z")
_AU_ABN_WEIGHTS: tuple[int, ...] = (10, 1, 3, 5, 7, 9, 11, 13, 15, 17, 19)

# Canada CRA GST/HST account number: 9-digit BN + RT + 4-digit reference (0001-9999).
_CA_GST_HST_RE = re.compile(r"\A\d{9}RT(?!0000)\d{4}\Z")

# UAE FTA TRN: 15 numeric digits.
_AE_TRN_RE = re.compile(r"\A\d{15}\Z")

# Saudi Arabia ZATCA VAT: 15 numeric digits starting and ending with 3.
_SA_VAT_RE = re.compile(r"\A3\d{13}3\Z")

# Singapore ACRA UEN: ROB (9 chars), ROC (10 chars), Other entities S/T (10 chars).
_SG_UEN_ROB_RE = re.compile(r"\A\d{8}[A-Z]\Z")
_SG_UEN_ROC_RE = re.compile(r"\A(?:19|20)\d{7}[A-Z]\Z")
_SG_UEN_OTHER_RE = re.compile(r"\A[TS]\d{2}[A-Z]{2}\d{4}[A-Z]\Z")


def _normalize_us_ein(value: str) -> str:
	trimmed = value.strip()
	if re.fullmatch(r"\d{9}", trimmed):
		return f"{trimmed[:2]}-{trimmed[2:]}"
	return trimmed


def _check_us_ein(value: str) -> bool:
	match = _US_EIN_RE.fullmatch(value)
	if not match:
		return False
	return match.group(1) not in _US_INVALID_EIN_PREFIXES


def _normalize_upper_compact(value: str) -> str:
	return value.strip().upper().replace(" ", "")


def _normalize_digits_compact(value: str) -> str:
	return value.strip().replace(" ", "")


def _normalize_ae_trn(value: str) -> str:
	return value.strip().replace(" ", "").replace("-", "")


def _check_gb_vat(value: str) -> bool:
	return bool(_GB_VAT_STD_RE.fullmatch(value) or _GB_VAT_GOV_RE.fullmatch(value))


def _check_de_vat(value: str) -> bool:
	match = _DE_VAT_RE.fullmatch(value)
	if not match:
		return False
	digits = [int(ch) for ch in match.group(1)]
	product = 10
	for d in digits[:8]:
		total = (d + product) % 10
		if total == 0:
			total = 10
		product = (2 * total) % 11
	check = 11 - product
	if check == 10:
		check = 0
	return check == digits[8]


def _check_fr_vat(value: str) -> bool:
	match = _FR_VAT_RE.fullmatch(value)
	if not match:
		return False
	key, siren = match.group(1), match.group(2)
	if key.isdigit():
		expected = (12 + 3 * (int(siren) % 97)) % 97
		return int(key) == expected
	# Alphanumeric French TVA keys are accepted on verified syntax; active status requires VIES/INSEE.
	return True


def _check_au_abn(value: str) -> bool:
	if not _AU_ABN_RE.fullmatch(value):
		return False
	digits = [int(ch) for ch in value]
	digits[0] -= 1
	total = sum(d * w for d, w in zip(digits, _AU_ABN_WEIGHTS))
	return total % 89 == 0


def _check_ca_gst_hst(value: str) -> bool:
	return bool(_CA_GST_HST_RE.fullmatch(value))


def _check_ae_trn(value: str) -> bool:
	return bool(_AE_TRN_RE.fullmatch(value))


def _check_sa_vat(value: str) -> bool:
	return bool(_SA_VAT_RE.fullmatch(value))


def _check_sg_uen(value: str) -> bool:
	return bool(
		_SG_UEN_ROB_RE.fullmatch(value)
		or _SG_UEN_ROC_RE.fullmatch(value)
		or _SG_UEN_OTHER_RE.fullmatch(value)
	)


@dataclass(frozen=True)
class TaxIdRule:
	country_code: str
	country_name: str
	id_type: str
	label: str
	example: str
	hint: str
	has_checksum: bool
	normalizer: Callable[[str], str]
	checker: Callable[[str], bool]
	source_note: str
	verification_scope: str = VERIFICATION_SCOPE


# Immutable authoritative international registry (9 countries; India/GSTIN intentionally excluded).
_RAW_TAX_ID_RULES: tuple[TaxIdRule, ...] = (
	TaxIdRule(
		country_code="US",
		country_name="United States",
		id_type="ein",
		label="EIN (Employer Identification Number)",
		example="12-3456789",
		hint="9 digits formatted as XX-XXXXXXX using an assigned IRS prefix",
		has_checksum=False,
		normalizer=_normalize_us_ein,
		checker=_check_us_ein,
		source_note="IRS EIN prefix list (irs.gov)",
	),
	TaxIdRule(
		country_code="GB",
		country_name="United Kingdom",
		id_type="vat",
		label="VAT Registration Number",
		example="GB123456789",
		hint="9 or 12 digits (optional GB/XI prefix), or GD000–499 / HA500–999",
		has_checksum=False,
		normalizer=_normalize_upper_compact,
		checker=_check_gb_vat,
		source_note="HMRC UK VAT format guidance (gov.uk)",
	),
	TaxIdRule(
		country_code="DE",
		country_name="Germany",
		id_type="vat_id",
		label="VAT ID (USt-IdNr.)",
		example="DE111111125",
		hint="DE followed by 9 digits (ISO/IEC 7064 Mod 11,10 check digit)",
		has_checksum=True,
		normalizer=_normalize_upper_compact,
		checker=_check_de_vat,
		source_note="BZSt USt-IdNr. format & ISO 7064 Mod 11,10",
	),
	TaxIdRule(
		country_code="FR",
		country_name="France",
		id_type="vat",
		label="VAT Number (TVA intracommunautaire)",
		example="FR64443061841",
		hint="FR + 2-character key + 9-digit SIREN (Mod-97 verified when key is numeric)",
		has_checksum=True,
		normalizer=_normalize_upper_compact,
		checker=_check_fr_vat,
		source_note="French TVA Mod-97 key / SIREN format",
	),
	TaxIdRule(
		country_code="AU",
		country_name="Australia",
		id_type="abn",
		label="ABN (Australian Business Number)",
		example="51824753556",
		hint="11 digits passing official ATO Modulus 89 checksum",
		has_checksum=True,
		normalizer=_normalize_digits_compact,
		checker=_check_au_abn,
		source_note="ABR / ATO ABN Modulus 89 algorithm",
	),
	TaxIdRule(
		country_code="CA",
		country_name="Canada",
		id_type="gst_hst",
		label="GST/HST Account Number",
		example="123456789RT0001",
		hint="9-digit Business Number + RT + 4-digit reference (0001–9999)",
		has_checksum=False,
		normalizer=_normalize_upper_compact,
		checker=_check_ca_gst_hst,
		source_note="CRA Business Number / GST-HST RT format",
	),
	TaxIdRule(
		country_code="AE",
		country_name="United Arab Emirates",
		id_type="trn",
		label="TRN (Tax Registration Number)",
		example="100123456789003",
		hint="15 numeric digits (FTA TRN format)",
		has_checksum=False,
		normalizer=_normalize_ae_trn,
		checker=_check_ae_trn,
		source_note="UAE FTA 15-digit TRN format",
	),
	TaxIdRule(
		country_code="SA",
		country_name="Saudi Arabia",
		id_type="vat",
		label="VAT Number",
		example="300000000000003",
		hint="15 numeric digits starting and ending with 3 (ZATCA format)",
		has_checksum=False,
		normalizer=_normalize_digits_compact,
		checker=_check_sa_vat,
		source_note="ZATCA 15-digit VAT format",
	),
	TaxIdRule(
		country_code="SG",
		country_name="Singapore",
		id_type="uen",
		label="UEN (Unique Entity Number)",
		example="202312345A",
		hint="ROB (8 digits + letter), ROC (YYYY + 5 digits + letter), or S/T + 2 digits + 2 letters + 4 digits + letter",
		has_checksum=False,
		normalizer=_normalize_upper_compact,
		checker=_check_sg_uen,
		source_note="ACRA Singapore UEN formats",
	),
)

COUNTRY_TAX_ID_REGISTRY: Mapping[str, Mapping[str, TaxIdRule]] = MappingProxyType(
	{
		rule.country_code: MappingProxyType({rule.id_type: rule})
		for rule in _RAW_TAX_ID_RULES
	}
)


def get_country_tax_id_rule(country_code: str | None, id_type: str | None = None) -> TaxIdRule | None:
	"""Look up a verified international Tax/Business ID rule, or return None if unsupported."""
	if not country_code or not isinstance(country_code, str):
		return None
	cc = country_code.strip().upper()
	country_rules = COUNTRY_TAX_ID_REGISTRY.get(cc)
	if not country_rules:
		return None
	if id_type and isinstance(id_type, str):
		return country_rules.get(id_type.strip().lower())
	# When a country has a single primary rule and id_type is omitted, select it unambiguously.
	if len(country_rules) == 1:
		return next(iter(country_rules.values()))
	return None


def get_validation_registry_metadata() -> dict[str, Any]:
	"""Return JSON-safe registry metadata for Tenant Admin UI dropdowns and hints."""
	countries = []
	for cc, rules in COUNTRY_TAX_ID_REGISTRY.items():
		first = next(iter(rules.values()))
		countries.append(
			{
				"code": cc,
				"name": first.country_name,
				"id_types": [
					{
						"id_type": r.id_type,
						"label": r.label,
						"example": r.example,
						"hint": r.hint,
						"has_checksum": r.has_checksum,
						"verification_scope": r.verification_scope,
						"source_note": r.source_note,
					}
					for r in rules.values()
				],
			}
		)
	return {
		"verification_notice": VERIFICATION_NOTICE,
		"verification_scope": VERIFICATION_SCOPE,
		"validation_types": [dict(item) for item in GENERIC_VALIDATION_TYPES],
		"fallback_policies": [dict(item) for item in FALLBACK_POLICIES],
		"countries": countries,
		"max_input_length": MAX_VALIDATION_INPUT_LENGTH,
	}


def build_validation_descriptor(field_def: Mapping[str, Any] | None) -> dict[str, Any]:
	"""Build a safe, UI-ready validation descriptor from a normalized custom field definition."""
	src = field_def or {}
	vtype = str(src.get("validation_type") or "").strip().lower()
	regex = src.get("validation_regex") or None
	if not vtype:
		vtype = "custom_regex" if regex else "none"
	country = str(src.get("validation_country") or "").strip().upper()
	id_type = str(src.get("validation_id_type") or "").strip().lower()
	fallback = str(src.get("validation_fallback") or "allow_any").strip().lower()
	if fallback not in ALLOWED_FALLBACK_POLICIES:
		fallback = "allow_any"
	normalize = bool(src.get("validation_normalize", True))

	descriptor: dict[str, Any] = {
		"validation_type": vtype,
		"validation_country": country,
		"validation_id_type": id_type,
		"validation_fallback": fallback,
		"validation_regex": regex if (vtype == "custom_regex" or (vtype == "tax_id" and fallback == "custom_regex")) else None,
		"validation_normalize": normalize,
		"verification_scope": VERIFICATION_SCOPE,
		"verification_notice": VERIFICATION_NOTICE,
		"supported": True,
		"label": next((item["label"] for item in GENERIC_VALIDATION_TYPES if item["value"] == vtype), vtype),
		"hint": next((item["hint"] for item in GENERIC_VALIDATION_TYPES if item["value"] == vtype), ""),
		"example": "",
		"has_checksum": False,
	}
	if vtype == "tax_id":
		rule = get_country_tax_id_rule(country, id_type or None)
		if rule:
			descriptor.update(
				{
					"validation_country": rule.country_code,
					"validation_id_type": rule.id_type,
					"supported": True,
					"label": f"{rule.country_name} — {rule.label}",
					"hint": rule.hint,
					"example": rule.example,
					"has_checksum": rule.has_checksum,
				}
			)
		else:
			fb_label = next((item["label"] for item in FALLBACK_POLICIES if item["value"] == fallback), fallback)
			descriptor.update(
				{
					"supported": False,
					"label": f"Unsupported Tax ID ({country or 'Unspecified'}) — Fallback: {fb_label}",
					"hint": f"Fallback rule applied: {fb_label}.",
					"example": "",
					"has_checksum": False,
				}
			)
	return descriptor


def validate_field_validation_config(
	field_def: Mapping[str, Any],
	fieldtype: str,
	*,
	field_key: str,
	validate_regex_fn: Callable[[Any], str],
) -> dict[str, Any]:
	"""Validate custom field validation configuration at customization-save time."""
	raw_type = field_def.get("validation_type")
	raw_regex = field_def.get("validation_regex")
	raw_country = field_def.get("validation_country")
	raw_id_type = field_def.get("validation_id_type")
	raw_fallback = field_def.get("validation_fallback")
	raw_normalize = field_def.get("validation_normalize")

	if raw_type is None or raw_type == "":
		vtype = "custom_regex" if raw_regex is not None else "none"
	elif not isinstance(raw_type, str):
		frappe.throw(_("validation_type for '{0}' must be a string.").format(field_key), frappe.ValidationError)
	else:
		vtype = raw_type.strip().lower()

	if vtype not in ALLOWED_VALIDATION_TYPES:
		frappe.throw(
			_("Unsupported validation_type '{0}' for '{1}'.").format(vtype, field_key),
			frappe.ValidationError,
		)

	allowed_ftypes = VALIDATION_TYPE_FIELDTYPES.get(vtype, frozenset())
	if fieldtype not in allowed_ftypes:
		frappe.throw(
			_("Validation type '{0}' is not supported for field type '{1}' ('{2}').").format(
				vtype, fieldtype, field_key
			),
			frappe.ValidationError,
		)

	normalize = True
	if raw_normalize is not None:
		if isinstance(raw_normalize, bool):
			normalize = raw_normalize
		elif isinstance(raw_normalize, int) and raw_normalize in (0, 1):
			normalize = bool(raw_normalize)
		else:
			frappe.throw(_("validation_normalize for '{0}' must be a boolean.").format(field_key), frappe.ValidationError)

	result: dict[str, Any] = {}
	if vtype != "none" or raw_type is not None:
		result["validation_type"] = vtype
	if raw_normalize is not None or vtype != "none":
		result["validation_normalize"] = normalize

	fallback = "allow_any"
	if raw_fallback is not None and raw_fallback != "":
		if not isinstance(raw_fallback, str) or raw_fallback.strip().lower() not in ALLOWED_FALLBACK_POLICIES:
			frappe.throw(
				_("Unsupported validation_fallback '{0}' for '{1}'.").format(raw_fallback, field_key),
				frappe.ValidationError,
			)
		fallback = raw_fallback.strip().lower()

	if vtype == "tax_id":
		country = ""
		if raw_country is not None and raw_country != "":
			if not isinstance(raw_country, str):
				frappe.throw(_("validation_country for '{0}' must be a string.").format(field_key), frappe.ValidationError)
			country = raw_country.strip().upper()
			if not _COUNTRY_CODE_RE.fullmatch(country):
				frappe.throw(
					_("validation_country for '{0}' must be a 2-letter ISO country code.").format(field_key),
					frappe.ValidationError,
				)
		id_type = ""
		if raw_id_type is not None and raw_id_type != "":
			if not isinstance(raw_id_type, str):
				frappe.throw(_("validation_id_type for '{0}' must be a string.").format(field_key), frappe.ValidationError)
			id_type = raw_id_type.strip().lower()
			if not _ID_TYPE_RE.fullmatch(id_type):
				frappe.throw(
					_("Invalid validation_id_type '{0}' for '{1}'.").format(id_type, field_key),
					frappe.ValidationError,
				)
		result["validation_country"] = country
		result["validation_id_type"] = id_type
		result["validation_fallback"] = fallback

		rule = get_country_tax_id_rule(country, id_type or None)
		if rule and not id_type:
			result["validation_id_type"] = rule.id_type
		if not rule and fallback == "custom_regex":
			if raw_regex is None or not str(raw_regex).strip():
				frappe.throw(
					_("validation_regex is required when validation_fallback is 'custom_regex' ('{0}').").format(field_key),
					frappe.ValidationError,
				)
			result["validation_regex"] = validate_regex_fn(raw_regex)
		elif raw_regex is not None and str(raw_regex).strip():
			result["validation_regex"] = validate_regex_fn(raw_regex)
	elif vtype == "custom_regex":
		if raw_regex is None or not str(raw_regex).strip():
			frappe.throw(
				_("validation_regex is required when validation_type is 'custom_regex' ('{0}').").format(field_key),
				frappe.ValidationError,
			)
		result["validation_regex"] = validate_regex_fn(raw_regex)
	elif raw_regex is not None:
		result["validation_regex"] = validate_regex_fn(raw_regex)

	return result


def _is_valid_iso_date(text: str) -> bool:
	if not _DATE_ISO_RE.fullmatch(text):
		return False
	try:
		dt.date.fromisoformat(text)
		return True
	except ValueError:
		return False


def _is_valid_phone(text: str) -> bool:
	if not _PHONE_CHARS_RE.fullmatch(text):
		return False
	digits = sum(1 for ch in text if ch.isdigit())
	return 7 <= digits <= 15


def validate_and_normalize_value(
	value: Any,
	rule_spec: Mapping[str, Any] | None,
	*,
	field_label: str,
	required: bool = False,
	regex_match_fn: Callable[[str, str], bool] | None = None,
) -> Any:
	"""Validate (and safely normalize where allowed) a custom field value before DB writes.

	- Empty optional values always pass untouched.
	- Required fields reject empty values before format checks.
	- Format/checksum errors explicitly state syntax validation only.
	"""
	if value is None or (isinstance(value, str) and value.strip() == ""):
		if required:
			frappe.throw(_("{0} is required.").format(field_label), frappe.ValidationError)
		return "" if value is None else value.strip()

	spec = rule_spec or {}
	vtype = str(spec.get("validation_type") or "none").strip().lower()
	if vtype == "none":
		return value

	text = str(value).strip()
	if len(text) > MAX_VALIDATION_INPUT_LENGTH:
		frappe.throw(
			_("{0} exceeds maximum validated length of {1} characters.").format(
				field_label, MAX_VALIDATION_INPUT_LENGTH
			),
			frappe.ValidationError,
		)

	normalize = bool(spec.get("validation_normalize", True))

	def _match_regex(pattern: str, candidate: str) -> bool:
		if regex_match_fn is not None:
			return regex_match_fn(pattern, candidate)
		from netryx.customization.validator import safe_regex_fullmatch

		return safe_regex_fullmatch(pattern, candidate)

	if vtype == "email":
		candidate = text.lower() if normalize else text
		if not _EMAIL_RE.fullmatch(candidate):
			frappe.throw(_("{0} must be a valid email address.").format(field_label), frappe.ValidationError)
		return candidate

	if vtype == "phone":
		if not _is_valid_phone(text):
			frappe.throw(
				_("{0} must be a valid international phone number (7–15 digits, optional leading +).").format(
					field_label
				),
				frappe.ValidationError,
			)
		return text

	if vtype == "url":
		if not _URL_RE.fullmatch(text):
			frappe.throw(
				_("{0} must be a valid http:// or https:// URL.").format(field_label),
				frappe.ValidationError,
			)
		return text

	if vtype == "integer":
		if not _INTEGER_RE.fullmatch(text):
			frappe.throw(_("{0} must be a whole number (integer).").format(field_label), frappe.ValidationError)
		return text

	if vtype in ("decimal", "numeric"):
		if not _DECIMAL_RE.fullmatch(text):
			frappe.throw(_("{0} must be a valid numeric value.").format(field_label), frappe.ValidationError)
		try:
			num = float(text)
		except ValueError:
			frappe.throw(_("{0} must be a valid numeric value.").format(field_label), frappe.ValidationError)
		if not math.isfinite(num):
			frappe.throw(_("{0} must be a finite numeric value.").format(field_label), frappe.ValidationError)
		return text

	if vtype == "date":
		if not _is_valid_iso_date(text):
			frappe.throw(
				_("{0} must be a valid calendar date in YYYY-MM-DD format.").format(field_label),
				frappe.ValidationError,
			)
		return text

	if vtype == "alphanumeric":
		if not _ALNUM_RE.fullmatch(text):
			frappe.throw(
				_("{0} must contain letters and digits only.").format(field_label),
				frappe.ValidationError,
			)
		return text

	if vtype == "custom_regex":
		pattern = spec.get("validation_regex") or ""
		if not pattern:
			frappe.throw(
				_("{0} has an incomplete custom regex validation rule.").format(field_label),
				frappe.ValidationError,
			)
		if not _match_regex(pattern, text):
			frappe.throw(
				_("{0} does not match the required format.").format(field_label),
				frappe.ValidationError,
			)
		return text

	if vtype == "tax_id":
		country = str(spec.get("validation_country") or "").strip().upper()
		id_type = str(spec.get("validation_id_type") or "").strip().lower() or None
		rule = get_country_tax_id_rule(country, id_type)
		if rule is not None:
			candidate = rule.normalizer(text) if normalize else text
			if not rule.checker(candidate):
				frappe.throw(
					_(
						"{0} does not match the {1} {2} format (expected e.g. {3}). {4}"
					).format(field_label, rule.country_name, rule.label, rule.example, VERIFICATION_NOTICE),
					frappe.ValidationError,
				)
			return candidate

		# Unsupported country or ID type: apply ONLY the configured safe fallback.
		fallback = str(spec.get("validation_fallback") or "allow_any").strip().lower()
		if fallback == "alphanumeric":
			if not _ALNUM_RE.fullmatch(text):
				frappe.throw(
					_("{0} must contain letters and digits only (fallback rule for unsupported country '{1}').").format(
						field_label, country or "unspecified"
					),
					frappe.ValidationError,
				)
			return text
		if fallback == "custom_regex":
			pattern = spec.get("validation_regex") or ""
			if not pattern:
				frappe.throw(
					_("{0} has an incomplete fallback regex validation rule.").format(field_label),
					frappe.ValidationError,
				)
			if not _match_regex(pattern, text):
				frappe.throw(
					_("{0} does not match the configured fallback format for '{1}'.").format(
						field_label, country or "unspecified"
					),
					frappe.ValidationError,
				)
			return text
		return text

	frappe.throw(_("Unsupported validation rule '{0}' on {1}.").format(vtype, field_label), frappe.ValidationError)
