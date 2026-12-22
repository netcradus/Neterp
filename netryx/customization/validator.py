"""Strict server-side validator for Netryx ERP customization payloads (M1).

Hardened controls:
- Allowlisted DocTypes and configurable fields only (locked fields cannot be unlocked or modified).
- Allowlisted custom field types and verified operational Link targets only.
- Strict fullmatch keys (no trailing newlines) and strict collection types (no falsy coercion).
- Separate tab vs section schemas; empty/omitted tabs/sections never disable reference validation.
- Plain-text labels/help_text/options preserve legitimate business wording while rejecting HTML/SVG/iframe/script/event handlers.
- Strict recursive-descent safe-regex grammar (no nested quantifiers, no quantified alternations, no backreferences, no inline flags/lookarounds, bounded unbounded wildcards) + bounded input length.
- Default values validated strictly by fieldtype, strict ISO Date/Datetime formats, and full-string regex consistency.
- Hidden + mandatory combinations rejected unless a non-empty valid default is present.
- Type-specific attribute checks (max_length on text only; min/max on numeric only; feasible Int ranges).
- No mass assignment and consistent ValidationError on invalid input.
"""

from __future__ import annotations

import datetime as dt
import math
import re
from typing import Any

import frappe
from frappe import _

from netryx.customization.registry import (
	ALLOWED_CUSTOM_FIELDTYPES,
	ALLOWED_LINK_TARGETS,
	FORBIDDEN_CUSTOM_FIELDTYPES,
	NUMERIC_CUSTOM_FIELDTYPES,
	TEXT_CUSTOM_FIELDTYPES,
)
from netryx.customization.schema import (
	_merge_validated_effective_schema,
	get_base_field_map,
	get_base_field_metadata,
	get_form_entry,
)

# --- Bounds & Strict Patterns ------------------------------------------------

FIELD_KEY_RE = re.compile(r"\Acf_[a-z][a-z0-9_]{1,48}\Z")
SECTION_TAB_KEY_RE = re.compile(r"\A[a-z][a-z0-9_]{1,48}\Z")

DATE_STRICT_RE = re.compile(r"\A\d{4}-\d{2}-\d{2}\Z")
# Supports YYYY-MM-DD[T ]HH:MM[:SS[.ffffff]][Z|+HH:MM|-HH:MM]
DATETIME_STRICT_RE = re.compile(
	r"\A\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})?\Z"
)

MAX_LABEL_LENGTH = 80
MAX_HELP_TEXT_LENGTH = 240
MAX_DEFAULT_STR_LENGTH = 200
MAX_OPTION_LENGTH = 80
MAX_OPTIONS_COUNT = 50
MAX_CUSTOM_FIELDS_PER_FORM = 50
MAX_SECTIONS_PER_FORM = 25
MAX_TABS_PER_FORM = 10
MAX_REGEX_LENGTH = 120
MAX_REGEX_MATCH_INPUT_LENGTH = 200
MAX_QUANTIFIER_BOUND = 50
MAX_UNBOUNDED_WILDCARDS = 2
MAX_SORT_ORDER = 10000
MAX_NUMERIC_ABS = 1_000_000_000_000.0  # 1e12

# Strict per-object allowlists (no mass assignment).
ALLOWED_TOP_LEVEL_KEYS = frozenset({"doctype", "overrides", "custom_fields", "sections", "tabs"})
ALLOWED_OVERRIDE_KEYS = frozenset(
	{
		"fieldname",
		"label",
		"hidden",
		"reqd",
		"read_only",
		"default",
		"extra_options",
		"sort_order",
		"section_key",
		"tab_key",
		"help_text",
	}
)
ALLOWED_CUSTOM_FIELD_KEYS = frozenset(
	{
		"field_key",
		"label",
		"fieldtype",
		"options",
		"reqd",
		"read_only",
		"hidden",
		"default",
		"max_length",
		"min_value",
		"max_value",
		"validation_regex",
		"validation_type",
		"validation_country",
		"validation_id_type",
		"validation_fallback",
		"validation_normalize",
		"sort_order",
		"section_key",
		"tab_key",
		"help_text",
	}
)
ALLOWED_TAB_KEYS = frozenset({"key", "label", "sort_order"})
ALLOWED_SECTION_KEYS = frozenset({"key", "label", "sort_order", "collapsible", "tab_key"})

# Plain-text markup/XSS checks (allows ordinary English like "Select address from list" or "Condition = good").
_MARKUP_TAG_RE = re.compile(r"<(?:/|\s*[!a-zA-Z?])")
_DANGEROUS_URI_RE = re.compile(r"\b(?:javascript|vbscript)\s*:|\bdata\s*:\s*(?:text/html|image/svg\+xml)", re.I)
_DOM_EVENT_HANDLER_RE = re.compile(
	r"\bon(?:abort|animation\w+|auxclick|before\w+|blur|cancel|canplay\w*|change|click|close|"
	r"contextmenu|copy|cuechange|cut|dblclick|drag\w*|durationchange|emptied|ended|error|"
	r"focus\w*|formdata|gotpointercapture|hashchange|input|invalid|key\w+|load\w*|lostpointercapture|"
	r"message\w*|mouse\w+|offline|online|page\w+|paste|pause|play\w*|pointer\w+|popstate|progress|"
	r"ratechange|rejectionhandled|reset|resize|scroll\w*|securitypolicyviolation|seek\w*|select\w*|"
	r"slotchange|stalled|storage|submit|suspend|timeupdate|toggle|touch\w*|transition\w*|unhandledrejection|"
	r"unload|volumechange|waiting|wheel)\s*=",
	re.I,
)

# Extra executable/formula checks applied strictly to default strings (never labels/help_text/options).
_DEFAULT_UNSAFE_EXPR_PATTERNS: tuple[re.Pattern[str], ...] = (
	re.compile(r"\b(eval|exec|compile|__import__|globals|locals|getattr|setattr|delattr)\s*\(", re.I),
	re.compile(r"\bfrappe\.", re.I),
	re.compile(r"^\s*="),
)

_SAFE_REGEX_SHORTHANDS = frozenset({"d", "D", "w", "W", "s", "S", "A", "Z", "b", "B"})
_SAFE_REGEX_ESCAPED_LITERALS = frozenset(r"\.^$*+?{}[]|()-/:#@!%,;:=<>'\"_ ")


# --- Strict Safe-Regex Grammar Parser (Zero Third-Party Deps) ----------------


class _SafeRegexParser:
	"""Recursive-descent validator for a restricted, non-nested-quantifier regex subset.

	Disallows:
	- Backreferences (``\\1``..``\\9``)
	- Lookarounds, inline flags, named/atomic/non-capturing ``(?...)`` extensions
	- Nested quantifiers (e.g. ``(a+)+$``, ``((a)+)+$``)
	- Quantified groups containing alternation (e.g. ``(a|a)+$``, ``(a|aa)+$``)
	- Stacked quantifiers (e.g. ``a++``, ``a*?+``, ``a{2}{3}``)
	- Excessively large bounded quantifiers (``> 50``) or more than 2 unbounded wildcard runs (``.*``/``.+``)
	"""

	def __init__(self, pattern: str) -> None:
		self.pattern = pattern
		self.n = len(pattern)
		self.pos = 0
		self.unbounded_wildcards = 0

	def _peek(self) -> str | None:
		return self.pattern[self.pos] if self.pos < self.n else None

	def _advance(self) -> str:
		ch = self.pattern[self.pos]
		self.pos += 1
		return ch

	def parse(self) -> None:
		self._parse_alternation(inside_group=False)
		if self.pos != self.n:
			raise ValueError(f"Unexpected character '{self.pattern[self.pos]}' at position {self.pos}.")

	def _parse_alternation(self, *, inside_group: bool) -> tuple[bool, bool]:
		"""Return (has_quantifier, has_alternation)."""
		has_quant, has_alt = self._parse_sequence(inside_group=inside_group)
		while self._peek() == "|":
			self._advance()
			has_alt = True
			branch_quant, _ = self._parse_sequence(inside_group=inside_group)
			has_quant = has_quant or branch_quant
		return has_quant, has_alt

	def _parse_sequence(self, *, inside_group: bool) -> tuple[bool, bool]:
		has_quant = False
		while True:
			ch = self._peek()
			if ch is None or ch == "|":
				break
			if ch == ")":
				if inside_group:
					break
				raise ValueError(f"Unmatched ')' at position {self.pos}.")
			atom_is_wildcard, atom_has_quant, atom_has_alt = self._parse_atom()
			has_quant = has_quant or atom_has_quant
			q_unbounded = self._parse_optional_quantifier(
				atom_has_quant=atom_has_quant,
				atom_has_alt=atom_has_alt,
			)
			if q_unbounded is not None:
				has_quant = True
				if atom_is_wildcard and q_unbounded:
					self.unbounded_wildcards += 1
					if self.unbounded_wildcards > MAX_UNBOUNDED_WILDCARDS:
						raise ValueError("Too many unbounded wildcard quantifiers in pattern.")
		return has_quant, False

	def _parse_atom(self) -> tuple[bool, bool, bool]:
		"""Return (is_wildcard_atom, inner_has_quantifier, inner_has_alternation)."""
		ch = self._advance()
		if ch in ("^", "$"):
			return False, False, False
		if ch == ".":
			return True, False, False
		if ch == "\\":
			return self._parse_escape(), False, False
		if ch == "[":
			self._parse_char_class()
			return False, False, False
		if ch == "(":
			if self._peek() == "?":
				raise ValueError("Group extensions '(?...)' (lookarounds, inline flags, named groups) are not allowed.")
			inner_quant, inner_alt = self._parse_alternation(inside_group=True)
			if self._peek() != ")":
				raise ValueError("Unclosed group '('.")
			self._advance()
			return False, inner_quant, inner_alt
		if ch in ("*", "+", "?", "{", "}"):
			raise ValueError(f"Unexpected quantifier '{ch}' at position {self.pos - 1}.")
		return False, False, False

	def _parse_escape(self) -> bool:
		if self.pos >= self.n:
			raise ValueError("Trailing backslash in pattern.")
		esc = self._advance()
		if esc.isdigit():
			raise ValueError("Backreferences are not allowed in validation_regex.")
		if esc in _SAFE_REGEX_SHORTHANDS:
			return esc in ("w", "W", "s", "S", "d", "D")
		if esc in _SAFE_REGEX_ESCAPED_LITERALS:
			return False
		raise ValueError(f"Unsupported escape sequence '\\{esc}'.")

	def _parse_char_class(self) -> None:
		if self._peek() == "^":
			self._advance()
		if self._peek() == "]":
			raise ValueError("Empty character class '[]' is not allowed.")
		closed = False
		while self.pos < self.n:
			ch = self._advance()
			if ch == "\\":
				self._parse_escape()
				continue
			if ch == "[":
				raise ValueError("Nested character classes are not allowed.")
			if ch == "]":
				closed = True
				break
		if not closed:
			raise ValueError("Unclosed character class '['.")

	def _parse_optional_quantifier(self, *, atom_has_quant: bool, atom_has_alt: bool) -> bool | None:
		"""Return None if unquantified, True if unbounded, False if bounded."""
		ch = self._peek()
		if ch not in ("?", "*", "+", "{"):
			return None

		if atom_has_quant:
			raise ValueError("Nested quantifiers are not allowed in validation_regex.")
		if atom_has_alt:
			raise ValueError("Quantified alternation groups are not allowed in validation_regex.")

		unbounded = False
		if ch in ("?", "*", "+"):
			self._advance()
			unbounded = ch in ("*", "+")
		else:
			self._advance()  # '{'
			brace_start = self.pos
			close_idx = self.pattern.find("}", brace_start)
			if close_idx == -1:
				raise ValueError("Unclosed range quantifier '{'.")
			spec = self.pattern[brace_start:close_idx]
			if not re.fullmatch(r"\d+(?:,\d*)?", spec):
				raise ValueError(f"Invalid range quantifier '{{{spec}}}'.")
			parts = spec.split(",")
			low = int(parts[0])
			if low > MAX_QUANTIFIER_BOUND:
				raise ValueError(f"Quantifier bound exceeds maximum of {MAX_QUANTIFIER_BOUND}.")
			if len(parts) == 2:
				if parts[1] == "":
					unbounded = True
				else:
					high = int(parts[1])
					if high < low or high > MAX_QUANTIFIER_BOUND:
						raise ValueError(f"Invalid or oversized range quantifier '{{{spec}}}'.")
			self.pos = close_idx + 1

		# Disallow lazy/possessive modifiers and stacked quantifiers.
		nxt = self._peek()
		if nxt in ("?", "*", "+", "{"):
			raise ValueError("Stacked or modified quantifiers are not allowed in validation_regex.")
		return unbounded


def safe_regex_fullmatch(pattern: str, text: str) -> bool:
	"""Match ``text`` against a pre-validated safe regex with strict input length cap."""
	if len(text) > MAX_REGEX_MATCH_INPUT_LENGTH:
		frappe.throw(
			_("Input exceeds maximum regex matching length of {0} characters.").format(
				MAX_REGEX_MATCH_INPUT_LENGTH
			),
			frappe.ValidationError,
		)
	return bool(re.fullmatch(pattern, text))


# --- Core Helpers ------------------------------------------------------------


def _reject_unknown_keys(obj: dict[str, Any], allowed: frozenset[str], context: str) -> None:
	unknown = set(obj.keys()) - allowed
	if unknown:
		frappe.throw(
			_("Unexpected field(s) in {0}: {1}").format(context, ", ".join(sorted(str(k) for k in unknown))),
			frappe.ValidationError,
		)


def _require_list_or_none(value: Any, field_label: str) -> list[Any]:
	"""Accept only None or an actual list; reject falsy non-list values (e.g. '', 0, False, {})."""
	if value is None:
		return []
	if not isinstance(value, list):
		frappe.throw(_("{0} must be a list.").format(field_label), frappe.ValidationError)
	return value


def _check_plain_text(value: Any, field_label: str, max_len: int) -> str:
	"""Validate ordinary plain text (labels, help text, dropdown options).

	Allows legitimate English business wording while rejecting HTML/SVG/iframe/script
	markup, dangerous URI schemes, and DOM event handler attributes.
	"""
	if not isinstance(value, str):
		frappe.throw(_("{0} must be a string.").format(field_label), frappe.ValidationError)
	cleaned = value.strip()
	if len(cleaned) > max_len:
		frappe.throw(
			_("{0} exceeds maximum length of {1} characters.").format(field_label, max_len),
			frappe.ValidationError,
		)
	if _MARKUP_TAG_RE.search(cleaned):
		frappe.throw(
			_("{0} must be plain text and cannot contain HTML/XML/SVG markup.").format(field_label),
			frappe.ValidationError,
		)
	if _DANGEROUS_URI_RE.search(cleaned):
		frappe.throw(
			_("{0} cannot contain executable URI schemes.").format(field_label),
			frappe.ValidationError,
		)
	if _DOM_EVENT_HANDLER_RE.search(cleaned):
		frappe.throw(
			_("{0} cannot contain inline event handler attributes.").format(field_label),
			frappe.ValidationError,
		)
	return cleaned


def _check_default_text(value: Any, field_label: str, max_len: int) -> str:
	"""Validate string default values (plain text rules plus formula/code checks)."""
	cleaned = _check_plain_text(value, field_label, max_len)
	for pattern in _DEFAULT_UNSAFE_EXPR_PATTERNS:
		if pattern.search(cleaned):
			frappe.throw(
				_("{0} cannot contain executable expressions or leading '=' formulas.").format(field_label),
				frappe.ValidationError,
			)
	return cleaned


def _validate_bool(value: Any, field_label: str) -> bool:
	if isinstance(value, bool):
		return value
	if isinstance(value, int) and value in (0, 1):
		return bool(value)
	frappe.throw(_("{0} must be a boolean (true/false or 0/1).").format(field_label), frappe.ValidationError)


def _validate_sort_order(value: Any, field_label: str = "sort_order") -> int:
	if isinstance(value, bool) or not isinstance(value, int):
		frappe.throw(_("{0} must be an integer.").format(field_label), frappe.ValidationError)
	if value < 0 or value > MAX_SORT_ORDER:
		frappe.throw(
			_("{0} must be between 0 and {1}.").format(field_label, MAX_SORT_ORDER),
			frappe.ValidationError,
		)
	return value


def _validate_key_ref(value: Any, field_label: str, valid_keys: set[str] | frozenset[str]) -> str:
	"""Strictly validate a section_key or tab_key reference (no empty-set bypass)."""
	if not isinstance(value, str):
		frappe.throw(_("{0} must be a string.").format(field_label), frappe.ValidationError)
	if not SECTION_TAB_KEY_RE.fullmatch(value):
		frappe.throw(
			_("Invalid {0} '{1}'. Must match ^[a-z][a-z0-9_]{{1,48}}$.").format(field_label, value),
			frappe.ValidationError,
		)
	if value not in valid_keys:
		frappe.throw(
			_("Unknown {0} reference '{1}'.").format(field_label, value),
			frappe.ValidationError,
		)
	return value


def _validate_regex(pattern: Any) -> str:
	if not isinstance(pattern, str):
		frappe.throw(_("validation_regex must be a string."), frappe.ValidationError)
	if "\n" in pattern or "\r" in pattern:
		frappe.throw(_("validation_regex cannot contain newline characters."), frappe.ValidationError)
	cleaned = pattern.strip()
	if not cleaned:
		frappe.throw(_("validation_regex cannot be empty."), frappe.ValidationError)
	if len(cleaned) > MAX_REGEX_LENGTH:
		frappe.throw(
			_("validation_regex exceeds maximum length of {0} characters.").format(MAX_REGEX_LENGTH),
			frappe.ValidationError,
		)
	try:
		_SafeRegexParser(cleaned).parse()
		re.compile(cleaned)
	except (ValueError, re.error) as exc:
		frappe.throw(_("Unsafe or invalid validation_regex: {0}").format(str(exc)), frappe.ValidationError)
	return cleaned


def _validate_options_list(options: Any, field_label: str = "options") -> list[str]:
	if isinstance(options, str):
		raw_list = [line.strip() for line in options.splitlines() if line.strip()]
	elif isinstance(options, list):
		raw_list = options
	else:
		frappe.throw(_("{0} must be a list of non-empty strings.").format(field_label), frappe.ValidationError)

	if not raw_list:
		frappe.throw(_("{0} must include at least one option.").format(field_label), frappe.ValidationError)
	if len(raw_list) > MAX_OPTIONS_COUNT:
		frappe.throw(
			_("{0} cannot contain more than {1} options.").format(field_label, MAX_OPTIONS_COUNT),
			frappe.ValidationError,
		)

	cleaned: list[str] = []
	seen_lower: set[str] = set()
	for opt in raw_list:
		val = _check_plain_text(opt, field_label, MAX_OPTION_LENGTH)
		if not val:
			frappe.throw(_("Options in {0} cannot be blank.").format(field_label), frappe.ValidationError)
		if "\n" in val or "\r" in val:
			frappe.throw(_("Options in {0} cannot contain newlines.").format(field_label), frappe.ValidationError)
		lowered = val.lower()
		if lowered in seen_lower:
			frappe.throw(
				_("Duplicate option '{0}' in {1}.").format(val, field_label),
				frappe.ValidationError,
			)
		seen_lower.add(lowered)
		cleaned.append(val)
	return cleaned


def _validate_default_value(
	value: Any,
	fieldtype: str,
	*,
	allowed_select_options: list[str] | None = None,
	max_length: int | None = None,
	min_value: float | None = None,
	max_value: float | None = None,
	validation_regex: str | None = None,
) -> Any:
	"""Validate a literal default value strictly against its fieldtype and constraints."""
	if value is None:
		return None

	if fieldtype in TEXT_CUSTOM_FIELDTYPES:
		limit = min(max_length or MAX_DEFAULT_STR_LENGTH, MAX_DEFAULT_STR_LENGTH)
		cleaned = _check_default_text(value, "Default value", limit)
		if fieldtype == "Data" and ("\n" in cleaned or "\r" in cleaned):
			frappe.throw(_("Default value for Data cannot contain newlines."), frappe.ValidationError)
		if validation_regex and cleaned != "" and not safe_regex_fullmatch(validation_regex, cleaned):
			frappe.throw(
				_("Default value '{0}' does not match validation_regex '{1}'.").format(cleaned, validation_regex),
				frappe.ValidationError,
			)
		return cleaned

	if fieldtype == "Int":
		if isinstance(value, bool) or not isinstance(value, int):
			frappe.throw(_("Default value for Int must be an integer."), frappe.ValidationError)
		if abs(value) > MAX_NUMERIC_ABS:
			frappe.throw(_("Default value for Int is out of allowed bounds."), frappe.ValidationError)
		if min_value is not None and value < min_value:
			frappe.throw(_("Default value is below min_value."), frappe.ValidationError)
		if max_value is not None and value > max_value:
			frappe.throw(_("Default value exceeds max_value."), frappe.ValidationError)
		return value

	if fieldtype in ("Float", "Currency"):
		if isinstance(value, bool) or not isinstance(value, (int, float)):
			frappe.throw(_("Default value for {0} must be a number.").format(fieldtype), frappe.ValidationError)
		num = float(value)
		if not math.isfinite(num) or abs(num) > MAX_NUMERIC_ABS:
			frappe.throw(_("Default value for {0} is out of allowed bounds.").format(fieldtype), frappe.ValidationError)
		if min_value is not None and num < min_value:
			frappe.throw(_("Default value is below min_value."), frappe.ValidationError)
		if max_value is not None and num > max_value:
			frappe.throw(_("Default value exceeds max_value."), frappe.ValidationError)
		return num

	if fieldtype == "Check":
		return 1 if _validate_bool(value, "default") else 0

	if fieldtype == "Date":
		if not isinstance(value, str):
			frappe.throw(_("Default value for Date must be YYYY-MM-DD."), frappe.ValidationError)
		if not DATE_STRICT_RE.fullmatch(value):
			frappe.throw(_("Default value for Date must strictly match YYYY-MM-DD."), frappe.ValidationError)
		try:
			dt.date.fromisoformat(value)
		except ValueError:
			frappe.throw(_("Default value for Date is not a valid calendar date."), frappe.ValidationError)
		return value

	if fieldtype == "Datetime":
		if not isinstance(value, str):
			frappe.throw(
				_("Default value for Datetime must be an ISO datetime string (YYYY-MM-DDTHH:MM[:SS][Z|±HH:MM])."),
				frappe.ValidationError,
			)
		if not DATETIME_STRICT_RE.fullmatch(value):
			frappe.throw(
				_("Default value for Datetime must include date and time (YYYY-MM-DDTHH:MM[:SS][Z|±HH:MM])."),
				frappe.ValidationError,
			)
		try:
			dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
		except ValueError:
			frappe.throw(_("Default value for Datetime is not a valid calendar date/time."), frappe.ValidationError)
		return value

	if fieldtype == "Select":
		if not isinstance(value, str):
			frappe.throw(_("Default value for Select must be a string option."), frappe.ValidationError)
		cleaned = _check_default_text(value, "Default value", MAX_OPTION_LENGTH)
		if not allowed_select_options or cleaned not in allowed_select_options:
			frappe.throw(
				_("Default value '{0}' is not in the allowed Select options.").format(cleaned),
				frappe.ValidationError,
			)
		return cleaned

	if fieldtype == "Link":
		if value == "":
			return None
		frappe.throw(
			_("Default values for Link fields must be validated against live master records (disabled in M1)."),
			frappe.ValidationError,
		)

	frappe.throw(_("Unsupported field type for default value: {0}").format(fieldtype), frappe.ValidationError)


def _is_nonempty_default(value: Any, fieldtype: str) -> bool:
	if value is None:
		return False
	if fieldtype in TEXT_CUSTOM_FIELDTYPES or fieldtype == "Select":
		return isinstance(value, str) and value.strip() != ""
	if fieldtype == "Link":
		return isinstance(value, str) and value.strip() != ""
	return True


def _validate_layout_items(
	items: Any,
	kind: str,
	max_items: int,
	*,
	allowed_keys: frozenset[str],
	valid_tab_keys: set[str] | frozenset[str] = frozenset(),
) -> list[dict[str, Any]]:
	raw_items = _require_list_or_none(items, kind)
	if len(raw_items) > max_items:
		frappe.throw(_("Cannot define more than {0} {1}.").format(max_items, kind), frappe.ValidationError)

	seen: set[str] = set()
	cleaned_list: list[dict[str, Any]] = []
	for item in raw_items:
		if not isinstance(item, dict):
			frappe.throw(_("Each entry in {0} must be an object.").format(kind), frappe.ValidationError)
		_reject_unknown_keys(item, allowed_keys, kind)

		key = item.get("key")
		if not isinstance(key, str) or not SECTION_TAB_KEY_RE.fullmatch(key):
			frappe.throw(
				_("Invalid {0} key '{1}'. Must match ^[a-z][a-z0-9_]{{1,48}}$.").format(kind, key),
				frappe.ValidationError,
			)
		if key in seen:
			frappe.throw(_("Duplicate {0} key '{1}'.").format(kind, key), frappe.ValidationError)
		seen.add(key)

		label = _check_plain_text(item.get("label", ""), f"{kind}.label", MAX_LABEL_LENGTH)
		if not label:
			frappe.throw(_("Label is required for {0} '{1}'.").format(kind, key), frappe.ValidationError)

		entry: dict[str, Any] = {
			"key": key,
			"label": label,
			"sort_order": _validate_sort_order(item.get("sort_order", 0), f"{kind}.sort_order"),
		}
		if "collapsible" in item:
			entry["collapsible"] = _validate_bool(item["collapsible"], f"{kind}.collapsible")
		if "tab_key" in item and item["tab_key"] is not None:
			entry["tab_key"] = _validate_key_ref(item["tab_key"], "tab_key", valid_tab_keys)
		cleaned_list.append(entry)

	return cleaned_list


def validate_field_override(
	doctype: str,
	override: dict[str, Any],
	*,
	valid_section_keys: set[str] | frozenset[str] = frozenset(),
	valid_tab_keys: set[str] | frozenset[str] = frozenset(),
) -> dict[str, Any]:
	"""Validate a single base-field override against the registered DocType's locked policy."""
	if not isinstance(override, dict):
		frappe.throw(_("Field override must be an object."), frappe.ValidationError)
	_reject_unknown_keys(override, ALLOWED_OVERRIDE_KEYS, "field override")

	entry = get_form_entry(doctype)
	base_map = get_base_field_map(doctype)

	raw_fieldname = override.get("fieldname")
	if not isinstance(raw_fieldname, str) or not raw_fieldname.strip():
		frappe.throw(_("override.fieldname is required and must be a string."), frappe.ValidationError)
	fieldname = raw_fieldname.strip()

	if fieldname in entry.locked_fields:
		frappe.throw(
			_("Field '{0}' on '{1}' is protected and cannot be unlocked or modified.").format(
				fieldname, doctype
			),
			frappe.PermissionError,
		)

	base_field = base_map.get(fieldname)
	if not base_field or fieldname not in entry.configurable_fields:
		frappe.throw(
			_("Field '{0}' is not a configurable base field on '{1}'.").format(fieldname, doctype),
			frappe.ValidationError,
		)

	normalized: dict[str, Any] = {"fieldname": fieldname}

	if "label" in override and override["label"] is not None:
		label = _check_plain_text(override["label"], f"label({fieldname})", MAX_LABEL_LENGTH)
		if not label:
			frappe.throw(_("Label override for '{0}' cannot be blank.").format(fieldname), frappe.ValidationError)
		normalized["label"] = label

	if "hidden" in override and override["hidden"] is not None:
		hidden = _validate_bool(override["hidden"], f"hidden({fieldname})")
		if hidden and base_field["base_reqd"]:
			frappe.throw(
				_("Base required field '{0}' cannot be hidden.").format(fieldname),
				frappe.PermissionError,
			)
		normalized["hidden"] = hidden

	if "reqd" in override and override["reqd"] is not None:
		reqd = _validate_bool(override["reqd"], f"reqd({fieldname})")
		if base_field["base_reqd"] and not reqd:
			frappe.throw(
				_("Base required field '{0}' cannot be made optional.").format(fieldname),
				frappe.PermissionError,
			)
		normalized["reqd"] = reqd

	if "read_only" in override and override["read_only"] is not None:
		read_only = _validate_bool(override["read_only"], f"read_only({fieldname})")
		if base_field["read_only"] and not read_only:
			frappe.throw(
				_("System read-only field '{0}' cannot be made editable.").format(fieldname),
				frappe.PermissionError,
			)
		normalized["read_only"] = read_only

	effective_select_options = list(base_field.get("select_options") or [])
	if "extra_options" in override and override["extra_options"] is not None:
		if not base_field["is_extensible_select"]:
			frappe.throw(
				_("Dropdown options on field '{0}' cannot be modified.").format(fieldname),
				frappe.PermissionError,
			)
		extra_opts = _validate_options_list(override["extra_options"], f"extra_options({fieldname})")
		base_lower = {o.lower() for o in effective_select_options}
		deduped_extra = []
		for opt in extra_opts:
			if opt.lower() not in base_lower:
				deduped_extra.append(opt)
				effective_select_options.append(opt)
		normalized["extra_options"] = deduped_extra

	if "default" in override and override["default"] is not None:
		normalized["default"] = _validate_default_value(
			override["default"],
			base_field["fieldtype"],
			allowed_select_options=effective_select_options if base_field["fieldtype"] == "Select" else None,
			max_length=base_field.get("length"),
		)

	effective_hidden = normalized.get("hidden", base_field["hidden"])
	effective_reqd = normalized.get("reqd", base_field["reqd"])
	effective_default = normalized.get("default", base_field.get("default"))
	if effective_hidden and effective_reqd and not _is_nonempty_default(effective_default, base_field["fieldtype"]):
		frappe.throw(
			_("Field '{0}' cannot be both hidden and mandatory without a non-empty valid default value.").format(
				fieldname
			),
			frappe.ValidationError,
		)

	if "sort_order" in override and override["sort_order"] is not None:
		normalized["sort_order"] = _validate_sort_order(override["sort_order"], f"sort_order({fieldname})")

	if "section_key" in override and override["section_key"] is not None:
		normalized["section_key"] = _validate_key_ref(override["section_key"], "section_key", valid_section_keys)

	if "tab_key" in override and override["tab_key"] is not None:
		normalized["tab_key"] = _validate_key_ref(override["tab_key"], "tab_key", valid_tab_keys)

	if "help_text" in override and override["help_text"] is not None:
		normalized["help_text"] = _check_plain_text(override["help_text"], f"help_text({fieldname})", MAX_HELP_TEXT_LENGTH)

	return normalized


def validate_custom_field_definition(
	doctype: str,
	field_def: dict[str, Any],
	*,
	existing_base_fields: set[str] | frozenset[str] | None = None,
	seen_custom_keys: set[str] | None = None,
	valid_section_keys: set[str] | frozenset[str] = frozenset(),
	valid_tab_keys: set[str] | frozenset[str] = frozenset(),
) -> dict[str, Any]:
	"""Validate a single future custom field definition without mutating schema or DB."""
	if not isinstance(field_def, dict):
		frappe.throw(_("Custom field definition must be an object."), frappe.ValidationError)
	_reject_unknown_keys(field_def, ALLOWED_CUSTOM_FIELD_KEYS, "custom field")

	entry = get_form_entry(doctype)
	if not entry.allow_custom_fields:
		frappe.throw(
			_("Custom fields are not allowed on '{0}'.").format(doctype),
			frappe.PermissionError,
		)

	field_key = field_def.get("field_key")
	if not isinstance(field_key, str) or not FIELD_KEY_RE.fullmatch(field_key):
		frappe.throw(
			_("Invalid custom field key '{0}'. Must match ^cf_[a-z][a-z0-9_]{{1,48}}$.").format(field_key),
			frappe.ValidationError,
		)
	if existing_base_fields and field_key in existing_base_fields:
		frappe.throw(
			_("Custom field key '{0}' collides with a base field on '{1}'.").format(field_key, doctype),
			frappe.ValidationError,
		)
	if field_key in entry.locked_fields:
		frappe.throw(
			_("Custom field key '{0}' is reserved or protected.").format(field_key),
			frappe.PermissionError,
		)
	if seen_custom_keys is not None and field_key in seen_custom_keys:
		frappe.throw(
			_("Duplicate custom field key '{0}'.").format(field_key),
			frappe.ValidationError,
		)

	label = _check_plain_text(field_def.get("label", ""), f"label({field_key})", MAX_LABEL_LENGTH)
	if not label:
		frappe.throw(_("Label is required for custom field '{0}'.").format(field_key), frappe.ValidationError)

	fieldtype = field_def.get("fieldtype")
	if (
		not isinstance(fieldtype, str)
		or fieldtype in FORBIDDEN_CUSTOM_FIELDTYPES
		or fieldtype not in entry.allowed_custom_fieldtypes
		or fieldtype not in ALLOWED_CUSTOM_FIELDTYPES
	):
		frappe.throw(
			_("Field type '{0}' is not allowed for custom fields on '{1}'.").format(fieldtype, doctype),
			frappe.ValidationError,
		)

	normalized: dict[str, Any] = {
		"field_key": field_key,
		"label": label,
		"fieldtype": fieldtype,
		"reqd": _validate_bool(field_def.get("reqd", False), f"reqd({field_key})"),
		"read_only": _validate_bool(field_def.get("read_only", False), f"read_only({field_key})"),
		"hidden": _validate_bool(field_def.get("hidden", False), f"hidden({field_key})"),
		"sort_order": _validate_sort_order(field_def.get("sort_order", 1000), f"sort_order({field_key})"),
	}

	parsed_options: list[str] | None = None
	if fieldtype == "Select":
		parsed_options = _validate_options_list(field_def.get("options"), f"options({field_key})")
		normalized["options"] = parsed_options
	elif fieldtype == "Link":
		link_target = field_def.get("options")
		if not isinstance(link_target, str):
			frappe.throw(
				_("Link field '{0}' must specify an allowed target DocType string.").format(field_key),
				frappe.ValidationError,
			)
		target = link_target.strip()
		if target not in entry.allowed_link_targets or target not in ALLOWED_LINK_TARGETS:
			frappe.throw(
				_("Link target '{0}' is not allowed for custom field '{1}'.").format(target, field_key),
				frappe.PermissionError,
			)
		normalized["options"] = target
	elif field_def.get("options") is not None:
		frappe.throw(
			_("Field '{0}' of type '{1}' must not define options.").format(field_key, fieldtype),
			frappe.ValidationError,
		)

	max_length: int | None = None
	if field_def.get("max_length") is not None:
		if fieldtype not in TEXT_CUSTOM_FIELDTYPES:
			frappe.throw(
				_("max_length is only supported for text fields ('{0}' is {1}).").format(field_key, fieldtype),
				frappe.ValidationError,
			)
		raw_len = field_def["max_length"]
		if isinstance(raw_len, bool) or not isinstance(raw_len, int) or raw_len < 1 or raw_len > 2000:
			frappe.throw(
				_("max_length for '{0}' must be an integer between 1 and 2000.").format(field_key),
				frappe.ValidationError,
			)
		max_length = raw_len
		normalized["max_length"] = max_length

	min_val: float | None = None
	max_val: float | None = None
	if field_def.get("min_value") is not None or field_def.get("max_value") is not None:
		if fieldtype not in NUMERIC_CUSTOM_FIELDTYPES:
			frappe.throw(
				_("min_value/max_value are only supported for numeric fields ('{0}' is {1}).").format(
					field_key, fieldtype
				),
				frappe.ValidationError,
			)
	if field_def.get("min_value") is not None:
		raw_min = field_def["min_value"]
		if isinstance(raw_min, bool) or not isinstance(raw_min, (int, float)):
			frappe.throw(_("min_value for '{0}' must be numeric.").format(field_key), frappe.ValidationError)
		min_val = float(raw_min)
		if not math.isfinite(min_val) or abs(min_val) > MAX_NUMERIC_ABS:
			frappe.throw(_("min_value for '{0}' is out of allowed bounds.").format(field_key), frappe.ValidationError)
		normalized["min_value"] = min_val
	if field_def.get("max_value") is not None:
		raw_max = field_def["max_value"]
		if isinstance(raw_max, bool) or not isinstance(raw_max, (int, float)):
			frappe.throw(_("max_value for '{0}' must be numeric.").format(field_key), frappe.ValidationError)
		max_val = float(raw_max)
		if not math.isfinite(max_val) or abs(max_val) > MAX_NUMERIC_ABS:
			frappe.throw(_("max_value for '{0}' is out of allowed bounds.").format(field_key), frappe.ValidationError)
		normalized["max_value"] = max_val
	if min_val is not None and max_val is not None:
		if min_val > max_val:
			frappe.throw(_("min_value cannot exceed max_value for '{0}'.").format(field_key), frappe.ValidationError)
		if fieldtype == "Int" and math.ceil(min_val) > math.floor(max_val):
			frappe.throw(
				_("Numeric range [{0}, {1}] for Int field '{2}' contains no integer values.").format(
					min_val, max_val, field_key
				),
				frappe.ValidationError,
			)

	from netryx.customization.field_validation import (
		validate_and_normalize_value,
		validate_field_validation_config,
	)

	validation_cfg = validate_field_validation_config(
		field_def,
		fieldtype,
		field_key=field_key,
		validate_regex_fn=_validate_regex,
	)
	validated_regex: str | None = validation_cfg.get("validation_regex")
	normalized.update(validation_cfg)

	if "default" in field_def and field_def["default"] is not None:
		default_val = _validate_default_value(
			field_def["default"],
			fieldtype,
			allowed_select_options=parsed_options,
			max_length=max_length,
			min_value=min_val,
			max_value=max_val,
			validation_regex=validated_regex,
		)
		if default_val not in (None, "") and validation_cfg.get("validation_type") not in (None, "none"):
			default_val = validate_and_normalize_value(
				default_val,
				validation_cfg,
				field_label=label,
				required=False,
				regex_match_fn=safe_regex_fullmatch,
			)
		normalized["default"] = default_val

	if normalized["hidden"] and normalized["reqd"] and not _is_nonempty_default(normalized.get("default"), fieldtype):
		frappe.throw(
			_("Custom field '{0}' cannot be hidden and mandatory without a non-empty valid default value.").format(
				field_key
			),
			frappe.ValidationError,
		)

	if "section_key" in field_def and field_def["section_key"] is not None:
		normalized["section_key"] = _validate_key_ref(field_def["section_key"], "section_key", valid_section_keys)

	if "tab_key" in field_def and field_def["tab_key"] is not None:
		normalized["tab_key"] = _validate_key_ref(field_def["tab_key"], "tab_key", valid_tab_keys)

	if field_def.get("help_text") is not None:
		normalized["help_text"] = _check_plain_text(field_def["help_text"], f"help_text({field_key})", MAX_HELP_TEXT_LENGTH)

	return normalized


def validate_customization_payload(payload: dict[str, Any]) -> dict[str, Any]:
	"""Validate a complete customization payload and return the normalized effective schema."""
	if not isinstance(payload, dict):
		frappe.throw(_("Customization payload must be an object."), frappe.ValidationError)
	_reject_unknown_keys(payload, ALLOWED_TOP_LEVEL_KEYS, "customization payload")

	doctype = payload.get("doctype")
	if not isinstance(doctype, str) or not doctype.strip():
		frappe.throw(_("Payload 'doctype' must be a non-empty string."), frappe.ValidationError)
	clean_doctype = doctype.strip()
	entry = get_form_entry(clean_doctype)
	base_fields = get_base_field_metadata(clean_doctype)
	base_field_keys = {f["fieldname"] for f in base_fields}

	tabs = _validate_layout_items(
		payload.get("tabs"),
		"tabs",
		MAX_TABS_PER_FORM,
		allowed_keys=ALLOWED_TAB_KEYS,
	)
	valid_tab_keys = {t["key"] for t in tabs}

	sections = _validate_layout_items(
		payload.get("sections"),
		"sections",
		MAX_SECTIONS_PER_FORM,
		allowed_keys=ALLOWED_SECTION_KEYS,
		valid_tab_keys=valid_tab_keys,
	)
	valid_section_keys = {s["key"] for s in sections}

	raw_overrides = _require_list_or_none(payload.get("overrides"), "overrides")
	seen_overrides: set[str] = set()
	clean_overrides: list[dict[str, Any]] = []
	for ov in raw_overrides:
		validated_ov = validate_field_override(
			clean_doctype,
			ov,
			valid_section_keys=valid_section_keys,
			valid_tab_keys=valid_tab_keys,
		)
		if validated_ov["fieldname"] in seen_overrides:
			frappe.throw(
				_("Duplicate override for field '{0}'.").format(validated_ov["fieldname"]),
				frappe.ValidationError,
			)
		seen_overrides.add(validated_ov["fieldname"])
		clean_overrides.append(validated_ov)

	raw_custom = _require_list_or_none(payload.get("custom_fields"), "custom_fields")
	if len(raw_custom) > MAX_CUSTOM_FIELDS_PER_FORM:
		frappe.throw(
			_("Cannot define more than {0} custom fields per form.").format(MAX_CUSTOM_FIELDS_PER_FORM),
			frappe.ValidationError,
		)
	seen_custom_keys: set[str] = set()
	clean_custom: list[dict[str, Any]] = []
	for cf in raw_custom:
		validated_cf = validate_custom_field_definition(
			clean_doctype,
			cf,
			existing_base_fields=base_field_keys,
			seen_custom_keys=seen_custom_keys,
			valid_section_keys=valid_section_keys,
			valid_tab_keys=valid_tab_keys,
		)
		seen_custom_keys.add(validated_cf["field_key"])
		clean_custom.append(validated_cf)

	return {
		"doctype": clean_doctype,
		"overrides": clean_overrides,
		"custom_fields": clean_custom,
		"sections": sections,
		"tabs": tabs,
		"effective_schema": _merge_validated_effective_schema(
			entry,
			base_fields,
			overrides=clean_overrides,
			custom_fields=clean_custom,
			sections=sections,
			tabs=tabs,
		),
	}
