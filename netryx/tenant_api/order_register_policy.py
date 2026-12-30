"""Input validation for the read-only Tenant Admin sales/purchase register."""

from collections.abc import Mapping

ORDER_CONFIGS: Mapping[str, tuple[str, str, str]] = {
	"purchase": ("Purchase Order", "supplier", "supplier_name"),
	"sales": ("Sales Order", "customer", "customer_name"),
}
DEFAULT_PAGE_LENGTH = 25
MAX_PAGE_LENGTH = 100
MAX_SEARCH_LENGTH = 120
MAX_OFFSET = 1_000_000


def normalize_order_query(
	order_type: object,
	search: object,
	limit: object,
	offset: object,
) -> tuple[str, str, int, int]:
	"""Validate and normalize fixed order type, search, and pagination inputs."""
	if not isinstance(order_type, str) or order_type not in ORDER_CONFIGS:
		raise ValueError("Choose either the purchase or sales order register.")

	if search is None:
		clean_search = ""
	elif isinstance(search, str):
		clean_search = search.strip()
	else:
		raise ValueError("Search text must be plain text.")
	if len(clean_search) > MAX_SEARCH_LENGTH:
		raise ValueError(f"Search text must be {MAX_SEARCH_LENGTH} characters or fewer.")

	def parse_integer(value: object, default: int, label: str) -> int:
		if value in (None, ""):
			return default
		if isinstance(value, (bool, float)):
			raise ValueError(f"{label} must be a whole number.")
		try:
			return int(value)
		except (TypeError, ValueError):
			raise ValueError(f"{label} must be a whole number.") from None

	page_length = parse_integer(limit, DEFAULT_PAGE_LENGTH, "Page length")
	start = parse_integer(offset, 0, "Page offset")
	if not 1 <= page_length <= MAX_PAGE_LENGTH:
		raise ValueError(f"Page length must be between 1 and {MAX_PAGE_LENGTH}.")
	if start < 0:
		raise ValueError("Page offset cannot be negative.")
	if start > MAX_OFFSET:
		raise ValueError(f"Page offset cannot exceed {MAX_OFFSET}.")

	return order_type, clean_search, page_length, start
