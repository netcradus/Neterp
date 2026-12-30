export const INVENTORY_REPORTS = new Set(['stock_balances', 'low_stock_items', 'stock_ledger'])
export const PARTIAL_EXPORT_REPORTS = new Set([...INVENTORY_REPORTS, 'workflow_approvals'])

/**
 * Derive CSV export metadata, button label, tooltip, warning banner, and filename
 * from backend report response fields without falsely marking complete reports partial.
 */
export function resolveReportExportMeta(reportType, data, page = 0) {
  const isInventoryReport = INVENTORY_REPORTS.has(reportType)
  const supportsPartialExport = PARTIAL_EXPORT_REPORTS.has(reportType)
  const pagination = data?.pagination || {
    has_more: false,
    offset: 0,
    total: null,
    truncated: false,
    is_complete: true,
  }
  const safePage = Number.isInteger(page) && page >= 0 ? page : 0
  const isTruncated = Boolean(data?.is_truncated) || Boolean(pagination.truncated)
  const hasMore = Boolean(pagination.has_more)
  const offset = Number(pagination.offset || 0)

  const isPartial = supportsPartialExport && (
    data?.csv_scope === 'page'
    || data?.csv_is_complete === false
    || isTruncated
    || hasMore
    || offset > 0
  )

  const exportLabel = isPartial ? 'Export Page CSV' : 'Export CSV'
  const exportTitle = supportsPartialExport
    ? isPartial
      ? 'Exports only the currently displayed page'
      : 'Exports the complete filtered result'
    : undefined
  const filename = isPartial
    ? `netryx-${reportType}-page-${safePage + 1}.csv`
    : `netryx-${reportType}.csv`
  const rowCount = pagination.returned ?? data?.rows?.length ?? 0
  const warningText =
    isPartial && !isInventoryReport
      ? `Showing only the current page (${rowCount} rows; results are truncated). "Export Page CSV" exports only the currently displayed page.`
      : null

  return {
    isInventoryReport,
    supportsPartialExport,
    pagination,
    isPartial,
    isTruncated,
    exportLabel,
    exportTitle,
    filename,
    warningText,
  }
}
