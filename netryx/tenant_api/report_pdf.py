"""Pure, testable PDF report builder using the already-installed WeasyPrint engine.

Security properties:
- All dynamic values (titles, filters, headers, cell values, warnings) are HTML-escaped.
- External URL fetching and local file reads are unconditionally blocked via url_fetcher.
- Only explicitly declared column keys are rendered; hidden keys on row dicts are ignored.
- Unbounded reports are capped at MAX_PDF_ROWS with explicit partial/truncation labeling.
"""

from __future__ import annotations

import datetime
import html
import re
from typing import Any

REPORT_TITLES: dict[str, str] = {
	"stock_balances": "Stock Balances",
	"low_stock_items": "Low Stock Items",
	"stock_ledger": "Stock Ledger",
	"workflow_approvals": "Workflow Approvals",
	"user_directory": "User Directory",
	"app_usage": "App Usage",
	"subscription_storage": "Subscription Storage",
}

PARTIAL_CAPABLE_REPORTS = frozenset(
	{"stock_balances", "low_stock_items", "stock_ledger", "workflow_approvals"}
)

PORTRAIT_MAX_COLUMNS = 5
MAX_PDF_ROWS = 1000
_SAFE_SLUG_RE = re.compile(r"[^a-z0-9_-]+")


def _deny_external_fetch(url: str, *_args: Any, **_kwargs: Any):
	raise ValueError(f"External resource fetching is disabled for report PDF export: {url}")


_deny_external_fetch._fail_on_errors = True  # type: ignore[attr-defined]


def pick_orientation(columns: list[dict] | None) -> str:
	"""Use portrait for compact tables (<= 5 columns), landscape for wider tables."""
	count = len(columns) if isinstance(columns, list) else 0
	return "portrait" if count <= PORTRAIT_MAX_COLUMNS else "landscape"


def _safe_nonneg_int(value: object, default: int = 0) -> int:
	if isinstance(value, bool):
		return default
	try:
		parsed = int(value)  # type: ignore[arg-type]
	except (TypeError, ValueError):
		return default
	return parsed if parsed >= 0 else default


def _safe_positive_int(value: object, default: int = 0) -> int:
	parsed = _safe_nonneg_int(value, default)
	return parsed if parsed > 0 else default


def resolve_pdf_completeness(report_type: str, report_data: dict | None) -> dict[str, Any]:
	"""Determine whether PDF output represents a partial/truncated dataset safely."""
	data = report_data if isinstance(report_data, dict) else {}
	raw_rows = data.get("rows")
	rows = raw_rows if isinstance(raw_rows, list) else []
	pagination = data.get("pagination") if isinstance(data.get("pagination"), dict) else {}

	offset = _safe_nonneg_int(pagination.get("offset"), 0)
	limit = _safe_positive_int(pagination.get("limit"), 0)
	page_number = (offset // limit) + 1 if limit > 0 else 1

	is_truncated = bool(data.get("is_truncated")) or bool(pagination.get("truncated"))
	has_more = bool(pagination.get("has_more"))
	explicit_incomplete = (
		data.get("csv_scope") == "page"
		or data.get("csv_is_complete") is False
		or pagination.get("is_complete") is False
	)

	supports_partial = report_type in PARTIAL_CAPABLE_REPORTS
	is_partial = supports_partial and (explicit_incomplete or is_truncated or has_more or offset > 0)

	row_cap_applied = False
	display_rows = rows
	if len(rows) > MAX_PDF_ROWS:
		display_rows = rows[:MAX_PDF_ROWS]
		is_partial = True
		is_truncated = True
		row_cap_applied = True

	warning_text = ""
	if is_partial:
		if row_cap_applied:
			warning_text = (
				f"Partial export — capped at the first {MAX_PDF_ROWS} rows (total available: {len(rows)}). "
				"This PDF does not contain the complete report."
			)
		elif is_truncated:
			warning_text = (
				f"Partial export — showing page {page_number} ({len(display_rows)} rows; results are truncated). "
				"This PDF does not contain the complete report."
			)
		else:
			warning_text = (
				f"Partial export — showing page {page_number} ({len(display_rows)} rows only). "
				"This PDF does not contain the complete report."
			)

	return {
		"is_partial": is_partial,
		"is_truncated": is_truncated,
		"page_number": page_number,
		"offset": offset,
		"limit": limit,
		"row_cap_applied": row_cap_applied,
		"total_rows": len(rows),
		"display_rows": display_rows,
		"warning_text": warning_text,
	}


def build_report_pdf_filename(
	report_type: str,
	*,
	is_partial: bool = False,
	page_number: int = 1,
) -> str:
	"""Build a safe, deterministic PDF download filename."""
	raw = (report_type or "report").strip().lower()
	slug = _SAFE_SLUG_RE.sub("-", raw).strip("-_") or "report"
	if slug not in REPORT_TITLES:
		slug = "report"
	safe_page = _safe_positive_int(page_number, 1)
	if is_partial:
		return f"netryx-{slug}-page-{safe_page}.pdf"
	return f"netryx-{slug}.pdf"


def _format_cell(value: object) -> str:
	if value is None or value == "":
		return "—"
	return html.escape(str(value), quote=True)


def build_report_pdf_html(
	report_type: str,
	report_data: dict | None,
	*,
	filters: dict[str, Any] | None = None,
	generated_at: str | None = None,
) -> tuple[str, dict[str, Any]]:
	"""Build self-contained HTML for a Tenant Admin report PDF and return (html, meta)."""
	data = report_data if isinstance(report_data, dict) else {}
	raw_columns = data.get("columns")
	columns = [
		col
		for col in (raw_columns if isinstance(raw_columns, list) else [])
		if isinstance(col, dict) and isinstance(col.get("key"), str) and col.get("key")
	]
	completeness = resolve_pdf_completeness(report_type, data)
	display_rows = completeness["display_rows"]
	orientation = pick_orientation(columns)
	title = REPORT_TITLES.get(report_type, "Tenant Report")
	timestamp = generated_at or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

	filter_items = []
	for label, val in (filters or {}).items():
		if val is None:
			continue
		clean_val = str(val).strip()
		if not clean_val:
			continue
		filter_items.append(
			f"<span class='meta-chip'><strong>{html.escape(str(label), quote=True)}:</strong> "
			f"{html.escape(clean_val, quote=True)}</span>"
		)
	filters_html = (
		"".join(filter_items)
		if filter_items
		else "<span class='meta-muted'>No filters applied</span>"
	)

	partial_badge = (
		"<span class='partial-badge'>PARTIAL / CURRENT PAGE ONLY</span>"
		if completeness["is_partial"]
		else ""
	)
	warning_html = (
		f"<div class='warning-banner'>{html.escape(completeness['warning_text'], quote=True)}</div>"
		if completeness["warning_text"]
		else ""
	)

	if display_rows and columns:
		header_cells = "".join(
			f"<th>{html.escape(str(col.get('label') or col['key']), quote=True)}</th>"
			for col in columns
		)
		body_rows_parts = []
		for row in display_rows:
			row_dict = row if isinstance(row, dict) else {}
			cells = "".join(f"<td>{_format_cell(row_dict.get(col['key']))}</td>" for col in columns)
			body_rows_parts.append(f"<tr>{cells}</tr>")
		table_html = (
			"<table>"
			f"<thead><tr>{header_cells}</tr></thead>"
			f"<tbody>{''.join(body_rows_parts)}</tbody>"
			"</table>"
		)
	else:
		table_html = "<div class='empty-state'>No records match the selected filters.</div>"

	page_label = (
		f"Page {completeness['page_number']} ({len(display_rows)} rows)"
		if completeness["is_partial"]
		else f"{len(display_rows)} rows (complete)"
	)

	col_count = max(len(columns), 1)
	font_size = "8.5px" if col_count >= 8 else ("9px" if col_count >= 6 else "10px")

	html_doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{html.escape(title, quote=True)}</title>
<style>
  @page {{
    size: A4 {orientation};
    margin: 14mm 10mm 16mm 10mm;
    @bottom-left {{
      content: "Netryx Tenant Admin Report";
      font-family: sans-serif;
      font-size: 8px;
      color: #64748b;
    }}
    @bottom-right {{
      content: "Page " counter(page) " of " counter(pages);
      font-family: sans-serif;
      font-size: 8px;
      color: #475569;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: sans-serif;
    color: #0f172a;
    margin: 0;
    font-size: 10px;
    line-height: 1.35;
  }}
  .report-header {{
    border-bottom: 2px solid #1e293b;
    padding-bottom: 8px;
    margin-bottom: 10px;
  }}
  .title-row {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
  }}
  h1 {{
    margin: 0;
    font-size: 18px;
    color: #0f172a;
  }}
  .partial-badge {{
    display: inline-block;
    padding: 3px 7px;
    border: 1px solid #d97706;
    background: #fef3c7;
    color: #92400e;
    font-size: 8px;
    font-weight: 700;
    letter-spacing: 0.04em;
    border-radius: 3px;
  }}
  .meta-line {{
    margin-top: 5px;
    font-size: 8.5px;
    color: #475569;
  }}
  .filters-row {{
    margin-top: 6px;
    font-size: 8.5px;
  }}
  .meta-chip {{
    display: inline-block;
    margin-right: 8px;
    margin-top: 3px;
    padding: 2px 6px;
    background: #f1f5f9;
    border: 1px solid #cbd5e1;
    border-radius: 3px;
    color: #1e293b;
    overflow-wrap: anywhere;
  }}
  .meta-muted {{ color: #64748b; font-style: italic; }}
  .warning-banner {{
    margin: 8px 0 10px 0;
    padding: 7px 10px;
    background: #fffbeb;
    border: 1px solid #f59e0b;
    border-left: 4px solid #d97706;
    color: #92400e;
    font-size: 9px;
    font-weight: 600;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    table-layout: fixed;
    font-size: {font_size};
  }}
  thead {{
    display: table-header-group;
  }}
  tr {{
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  th {{
    background: #1e293b;
    color: #ffffff;
    text-align: left;
    font-weight: 700;
    padding: 5px 5px;
    border: 1px solid #1e293b;
    overflow-wrap: anywhere;
    word-break: break-word;
  }}
  td {{
    padding: 4px 5px;
    border: 1px solid #cbd5e1;
    vertical-align: top;
    overflow-wrap: anywhere;
    word-break: break-word;
  }}
  tbody tr:nth-child(even) td {{
    background: #f8fafc;
  }}
  .empty-state {{
    margin-top: 16px;
    padding: 20px;
    text-align: center;
    border: 1px dashed #94a3b8;
    color: #475569;
    background: #f8fafc;
  }}
</style>
</head>
<body>
  <div class="report-header">
    <div class="title-row">
      <h1>{html.escape(title, quote=True)}</h1>
      {partial_badge}
    </div>
    <div class="meta-line">
      Generated: {html.escape(timestamp, quote=True)} &nbsp;|&nbsp;
      Orientation: {html.escape(orientation.title(), quote=True)} &nbsp;|&nbsp;
      Scope: {html.escape(page_label, quote=True)}
    </div>
    <div class="filters-row">{filters_html}</div>
  </div>
  {warning_html}
  {table_html}
</body>
</html>"""

	meta = {
		"title": title,
		"orientation": orientation,
		"filename": build_report_pdf_filename(
			report_type,
			is_partial=completeness["is_partial"],
			page_number=completeness["page_number"],
		),
		"row_count": len(display_rows),
		**{k: v for k, v in completeness.items() if k != "display_rows"},
	}
	return html_doc, meta


def render_report_pdf_bytes(html_content: str) -> bytes:
	"""Render self-contained HTML into PDF bytes with WeasyPrint (external fetches blocked)."""
	import weasyprint

	return weasyprint.HTML(
		string=html_content,
		base_url=None,
		url_fetcher=_deny_external_fetch,
	).write_pdf()
