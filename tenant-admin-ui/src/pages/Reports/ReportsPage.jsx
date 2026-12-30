import { useEffect, useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { Pagination } from '../../components/Pagination'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet } from '../../services/api'
import { INVENTORY_REPORTS, resolveReportExportMeta } from './reportCsvMeta'
import {
  buildReportPdfUrl,
  resolveReportPdfMeta,
  scheduleObjectUrlRevoke,
  validatePdfResponse,
} from './reportPdfMeta'

const ACTIVITY_PAGE_SIZE = 20
const INVENTORY_PAGE_SIZE = 50

export function ReportsPage({ staffMode = false } = {}) {
  const [tab, setTab] = useState('reports')
  const [reportType, setReportType] = useState(staffMode ? 'workflow_approvals' : 'user_directory')
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [reportStatus, setReportStatus] = useState('')
  const [invWarehouse, setInvWarehouse] = useState('')
  const [invItem, setInvItem] = useState('')
  const [invSearch, setInvSearch] = useState('')
  const [debouncedInvSearch, setDebouncedInvSearch] = useState('')
  const [invPage, setInvPage] = useState(0)
  const [pdfExporting, setPdfExporting] = useState(false)
  const [pdfError, setPdfError] = useState('')

  const [activityCategory, setActivityCategory] = useState('All')
  const [activityUser, setActivityUser] = useState('')
  const [activitySearch, setActivitySearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [activityPage, setActivityPage] = useState(1)

  const isInventoryReport = INVENTORY_REPORTS.has(reportType)
  const showDateFilters = !isInventoryReport || reportType === 'stock_ledger'

  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedSearch(activitySearch)
      setActivityPage(1)
    }, 300)
    return () => clearTimeout(t)
  }, [activitySearch])

  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedInvSearch(invSearch.trim())
      setInvPage(0)
    }, 250)
    return () => clearTimeout(t)
  }, [invSearch])

  const selectReport = (id) => {
    setReportType(id)
    setInvPage(0)
    setPdfError('')
  }

  const masterOptionsQuery = useAsyncData(
    () =>
      isInventoryReport
        ? apiGet('netryx.tenant_api.masters.get_master_options')
        : Promise.resolve(null),
    [isInventoryReport],
  )

  const overviewQuery = useAsyncData(
    () =>
      apiGet('netryx.tenant_api.reports.get_reports_overview', {
        from_date: fromDate,
        to_date: toDate,
      }),
    [fromDate, toDate],
  )

  const reportQuery = useAsyncData(
    () =>
      apiGet('netryx.tenant_api.reports.run_report', {
        report_type: reportType,
        from_date: showDateFilters ? fromDate : '',
        to_date: showDateFilters ? toDate : '',
        status: reportType === 'workflow_approvals' ? reportStatus : '',
        warehouse: isInventoryReport ? invWarehouse : '',
        item: isInventoryReport ? invItem : '',
        search: isInventoryReport ? debouncedInvSearch : '',
        limit: isInventoryReport ? INVENTORY_PAGE_SIZE : 50,
        offset: isInventoryReport ? invPage * INVENTORY_PAGE_SIZE : 0,
      }),
    [
      reportType,
      showDateFilters,
      fromDate,
      toDate,
      reportStatus,
      isInventoryReport,
      invWarehouse,
      invItem,
      debouncedInvSearch,
      invPage,
    ],
  )

  const activityQuery = useAsyncData(
    () =>
      staffMode
        ? Promise.resolve(null)
        : apiGet('netryx.tenant_api.activity.get_activity_logs', {
            category: activityCategory,
            user_filter: activityUser,
            search: debouncedSearch,
            limit: ACTIVITY_PAGE_SIZE,
            offset: (activityPage - 1) * ACTIVITY_PAGE_SIZE,
          }),
    [staffMode, activityCategory, activityUser, debouncedSearch, activityPage],
  )

  const reportAvailable = reportQuery.data?.available !== false
  const exportMeta = resolveReportExportMeta(
    reportType,
    reportQuery.data,
    isInventoryReport ? invPage : 0,
  )
  const invPagination = exportMeta.pagination
  const csvIsPartial = exportMeta.isPartial
  const exportLabel = exportMeta.exportLabel
  const exportTitle = exportMeta.exportTitle
  const pdfMeta = resolveReportPdfMeta(reportType, exportMeta, isInventoryReport ? invPage : 0)

  const handleDownloadCsv = () => {
    const csvText = reportQuery.data?.csv
    if (!csvText) return
    const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.setAttribute('download', exportMeta.filename)
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    URL.revokeObjectURL(url)
  }

  const handleDownloadPdf = async () => {
    if (!pdfMeta.supported || pdfExporting) return
    setPdfExporting(true)
    setPdfError('')
    try {
      const pdfUrl = buildReportPdfUrl({
        report_type: reportType,
        from_date: showDateFilters ? fromDate : '',
        to_date: showDateFilters ? toDate : '',
        status: reportType === 'workflow_approvals' ? reportStatus : '',
        warehouse: isInventoryReport ? invWarehouse : '',
        item: isInventoryReport ? invItem : '',
        search: isInventoryReport ? debouncedInvSearch : '',
        limit: isInventoryReport ? INVENTORY_PAGE_SIZE : 50,
        offset: isInventoryReport ? invPage * INVENTORY_PAGE_SIZE : 0,
      })
      const response = await fetch(pdfUrl, {
        method: 'GET',
        credentials: 'same-origin',
        cache: 'no-store',
        headers: { Accept: 'application/pdf' },
      })
      const result = await validatePdfResponse(response, {
        url: pdfUrl,
        fallbackFilename: pdfMeta.filename,
      })
      if (result.action === 'redirect_login') {
        if (!window.location.pathname.startsWith('/login')) {
          const redirectTarget = `${window.location.pathname}${window.location.hash || ''}`
          window.location.href = `/login?redirect-to=${encodeURIComponent(redirectTarget)}`
        }
        return
      }
      const url = URL.createObjectURL(result.blob)
      const link = document.createElement('a')
      link.href = url
      link.setAttribute('download', result.filename)
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
      scheduleObjectUrlRevoke(url)
    } catch (err) {
      setPdfError(err?.message || 'Unable to generate PDF export.')
    } finally {
      setPdfExporting(false)
    }
  }

  const catalog = overviewQuery.data?.catalog || []
  const inventoryCatalog = overviewQuery.data?.inventory_catalog || []
  const columns = reportQuery.data?.columns || []
  const rows = reportQuery.data?.rows || []
  const warehouseOptions = masterOptionsQuery.data?.warehouses || []
  const itemOptions = masterOptionsQuery.data?.items || []
  const events = activityQuery.data?.events || []
  const categories = activityQuery.data?.categories || ['All']
  const users = activityQuery.data?.users || []
  const hasActiveFilters = Boolean(
    (showDateFilters && (fromDate || toDate))
      || (reportType === 'workflow_approvals' && reportStatus)
      || (isInventoryReport && (invWarehouse || invItem || invSearch)),
  )

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">Tenant Admin / Reports &amp; Audit</div>
          <h1>Reports &amp; Activity Audit</h1>
          <p className="nx-muted">
            Inspect tenant-scoped operational intelligence, export sanitized CSV and PDF datasets,
            and review immutable workspace audit logs.
          </p>
        </div>
        <div className="nx-head-actions">
          <div className="nx-tabs">
            <button
              type="button"
              className={`nx-tab${tab === 'reports' ? ' is-active' : ''}`}
              onClick={() => setTab('reports')}
            >
              Operational Reports
            </button>
            {!staffMode ? (
              <button
                type="button"
                className={`nx-tab${tab === 'activity' ? ' is-active' : ''}`}
                onClick={() => setTab('activity')}
              >
                Activity &amp; Audit Log
              </button>
            ) : null}
          </div>
        </div>
      </div>

      {tab === 'reports' ? (
        <>
          <div className="nx-kpi-grid">
            {catalog.map((item) => {
              const selected = item.id === reportType
              const summaryText = Object.entries(item.summary || {})
                .slice(0, 2)
                .map(([k, v]) => `${k.replaceAll('_', ' ')}: ${v}`)
                .join(' • ')
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => selectReport(item.id)}
                  className={`nx-card nx-stat-card${selected ? ' is-accent' : ''}`}
                  style={{
                    textAlign: 'left',
                    cursor: 'pointer',
                    borderColor: selected ? 'var(--nx-primary)' : undefined,
                  }}
                >
                  <div className="nx-stat-label">{item.title}</div>
                  <div className="nx-stat-sub" style={{ marginTop: 8 }}>
                    {summaryText || 'Click to inspect report'}
                  </div>
                </button>
              )
            })}
          </div>

          {inventoryCatalog.length > 0 ? (
            <>
              <div className="nx-crumb" style={{ marginTop: 12, marginBottom: 8 }}>
                ERP Inventory Reports (Read-Only)
              </div>
              <div className="nx-kpi-grid">
                {inventoryCatalog.map((item) => {
                  const selected = item.id === reportType
                  const summaryText = Object.entries(item.summary || {})
                    .filter(([k]) => k !== 'has_more')
                    .slice(0, 2)
                    .map(([k, v]) => `${k.replaceAll('_', ' ')}: ${v}`)
                    .join(' • ')
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => selectReport(item.id)}
                      className={`nx-card nx-stat-card${selected ? ' is-accent' : ''}`}
                      style={{
                        textAlign: 'left',
                        cursor: 'pointer',
                        borderColor: selected ? 'var(--nx-primary)' : undefined,
                      }}
                    >
                      <div className="nx-stat-label">{item.title}</div>
                      <div className="nx-stat-sub" style={{ marginTop: 8 }}>
                        {summaryText || 'Click to inspect report'}
                      </div>
                    </button>
                  )
                })}
              </div>
            </>
          ) : null}

          <div className="nx-card">
            <div className="nx-card-head">
              <div className="nx-filter-bar" style={{ marginBottom: 0, flexWrap: 'wrap' }}>
                {showDateFilters ? (
                  <>
                    <label className="nx-field" style={{ flexDirection: 'row', alignItems: 'center' }}>
                      <span>From</span>
                      <input
                        type="date"
                        value={fromDate}
                        onChange={(e) => {
                          setFromDate(e.target.value)
                          setInvPage(0)
                        }}
                      />
                    </label>
                    <label className="nx-field" style={{ flexDirection: 'row', alignItems: 'center' }}>
                      <span>To</span>
                      <input
                        type="date"
                        value={toDate}
                        onChange={(e) => {
                          setToDate(e.target.value)
                          setInvPage(0)
                        }}
                      />
                    </label>
                  </>
                ) : null}
                {isInventoryReport ? (
                  <>
                    <select
                      className="nx-select"
                      value={invWarehouse}
                      onChange={(e) => {
                        setInvWarehouse(e.target.value)
                        setInvPage(0)
                      }}
                      aria-label="Filter warehouse"
                    >
                      <option value="">All warehouses</option>
                      {warehouseOptions.map((w) => (
                        <option key={w.name} value={w.name}>
                          {w.warehouse_code} — {w.warehouse_name}
                        </option>
                      ))}
                    </select>
                    <select
                      className="nx-select"
                      value={invItem}
                      onChange={(e) => {
                        setInvItem(e.target.value)
                        setInvPage(0)
                      }}
                      aria-label="Filter item"
                    >
                      <option value="">All items</option>
                      {itemOptions.map((it) => (
                        <option key={it.name} value={it.name}>
                          {it.item_code} — {it.item_name}
                        </option>
                      ))}
                    </select>
                    <input
                      type="search"
                      className="nx-select"
                      value={invSearch}
                      maxLength={120}
                      onChange={(e) => setInvSearch(e.target.value)}
                      placeholder={
                        reportType === 'stock_ledger'
                          ? 'Search voucher, item, or remarks...'
                          : 'Search item or warehouse...'
                      }
                      aria-label="Search inventory report"
                    />
                  </>
                ) : null}
                {reportType === 'workflow_approvals' ? (
                  <select
                    className="nx-select"
                    value={reportStatus}
                    onChange={(e) => setReportStatus(e.target.value)}
                    aria-label="Filter workflow approval status"
                  >
                    <option value="">All statuses</option>
                    {['Pending', 'Approved', 'Rejected', 'Changes Requested', 'Cancelled'].map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                ) : null}
                {hasActiveFilters ? (
                  <button
                    type="button"
                    className="nx-btn nx-btn-sm"
                    onClick={() => {
                      if (showDateFilters) {
                        setFromDate('')
                        setToDate('')
                      }
                      if (reportType === 'workflow_approvals') {
                        setReportStatus('')
                      }
                      if (isInventoryReport) {
                        setInvWarehouse('')
                        setInvItem('')
                        setInvSearch('')
                        setDebouncedInvSearch('')
                        setInvPage(0)
                      }
                    }}
                  >
                    Clear Filters
                  </button>
                ) : null}
              </div>

              <div className="nx-row-actions">
                <button
                  type="button"
                  className="nx-btn nx-btn-sm"
                  onClick={() => reportQuery.reload()}
                >
                  Refresh
                </button>
                <button
                  type="button"
                  className="nx-btn nx-btn-sm"
                  disabled={!rows.length || !reportAvailable || !pdfMeta.supported || pdfExporting}
                  title={pdfMeta.title}
                  onClick={handleDownloadPdf}
                >
                  {pdfExporting ? 'Generating PDF...' : pdfMeta.label}
                </button>
                <button
                  type="button"
                  className="nx-btn nx-btn-sm nx-btn-primary"
                  disabled={!rows.length || !reportAvailable}
                  title={exportTitle}
                  onClick={handleDownloadCsv}
                >
                  {exportLabel}
                </button>
              </div>
            </div>

            {pdfError ? (
              <div className="nx-error-banner" role="alert" style={{ marginBottom: 12 }}>
                <span>{pdfError}</span>
              </div>
            ) : null}

            {reportQuery.loading ? (
              <div className="nx-loading-box">Generating report...</div>
            ) : reportQuery.error ? (
              <div className="nx-error-banner">
                <span>{reportQuery.error}</span>
                <button type="button" className="nx-btn" onClick={reportQuery.reload}>
                  Retry
                </button>
              </div>
            ) : !reportAvailable ? (
              <EmptyState
                title="Inventory report tables are unavailable"
                description="Stock Balances, Low Stock Items, and Stock Ledger appear once the Netryx Inventory DocTypes are installed on this tenant site."
              />
            ) : rows.length === 0 ? (
              <EmptyState
                title="No records match this report filter"
                description="Try clearing the filters or selecting a different operational report."
              />
            ) : (
              <>
                {exportMeta.warningText ? (
                  <div
                    className="nx-error-banner"
                    role="alert"
                    style={{
                      marginBottom: 12,
                      background: 'rgba(245, 158, 11, 0.12)',
                      borderColor: 'rgba(245, 158, 11, 0.45)',
                      color: 'inherit',
                    }}
                  >
                    <span>{exportMeta.warningText}</span>
                  </div>
                ) : null}
                <div className="nx-table-wrap">
                  <table className="nx-table">
                    <thead>
                      <tr>
                        {columns.map((col) => (
                          <th key={col.key}>{col.label}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((row, idx) => (
                        <tr key={idx}>
                          {columns.map((col) => (
                            <td key={col.key}>{row[col.key] ?? '—'}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {isInventoryReport ? (
                  <div className="nx-pagination">
                    <span className="nx-muted">
                      Showing {invPage * INVENTORY_PAGE_SIZE + 1}–
                      {invPage * INVENTORY_PAGE_SIZE + rows.length}
                      {typeof invPagination.total === 'number' ? ` of ${invPagination.total}` : ''}
                      {csvIsPartial
                        ? ' (partial page — CSV exports this page only)'
                        : ' (complete result)'}
                    </span>
                    <div className="nx-row-actions">
                      <button
                        type="button"
                        className="nx-btn nx-btn-sm"
                        disabled={invPage === 0}
                        onClick={() => setInvPage((p) => Math.max(0, p - 1))}
                      >
                        Previous
                      </button>
                      <span className="nx-pagination-page">Page {invPage + 1}</span>
                      <button
                        type="button"
                        className="nx-btn nx-btn-sm"
                        disabled={!invPagination.has_more}
                        onClick={() => setInvPage((p) => p + 1)}
                      >
                        Next
                      </button>
                    </div>
                  </div>
                ) : null}
              </>
            )}
          </div>
        </>
      ) : (
        <div className="nx-card">
          <div className="nx-toolbar">
            <div className="nx-search-box nx-flex-1">
              <Icon name="search" size={16} />
              <input
                type="search"
                value={activitySearch}
                onChange={(e) => setActivitySearch(e.target.value)}
                placeholder="Search actor, action, or details..."
              />
            </div>
            <select
              className="nx-select"
              value={activityCategory}
              onChange={(e) => {
                setActivityCategory(e.target.value)
                setActivityPage(1)
              }}
              aria-label="Filter activity category"
            >
              {categories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
            <select
              className="nx-select"
              value={activityUser}
              onChange={(e) => {
                setActivityUser(e.target.value)
                setActivityPage(1)
              }}
              aria-label="Filter activity user"
            >
              <option value="">All users</option>
              {users.map((u) => (
                <option key={u} value={u}>
                  {u}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="nx-btn nx-btn-sm"
              onClick={() => activityQuery.reload()}
            >
              Refresh Audit Log
            </button>
          </div>

          {activityQuery.loading ? (
            <div className="nx-loading-box">Loading tenant activity trail...</div>
          ) : activityQuery.error ? (
            <div className="nx-error-banner">
              <span>{activityQuery.error}</span>
              <button type="button" className="nx-btn" onClick={activityQuery.reload}>
                Retry
              </button>
            </div>
          ) : events.length === 0 ? (
            <EmptyState
              title="No activity events found"
              description="User updates, workflow approvals, and workspace changes are logged here."
            />
          ) : (
            <>
              <div className="nx-table-wrap">
                <table className="nx-table">
                  <thead>
                    <tr>
                      <th>Timestamp</th>
                      <th>Category</th>
                      <th>Actor</th>
                      <th>Action</th>
                      <th>Details</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {events.map((ev) => (
                      <tr key={ev.id}>
                        <td>{ev.timestamp.slice(0, 19)}</td>
                        <td>
                          <span className="nx-role-tag">{ev.category}</span>
                        </td>
                        <td>{ev.actor || 'System'}</td>
                        <td>{ev.action}</td>
                        <td>{ev.details}</td>
                        <td>
                          <StatusBadge status={ev.status} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination
                page={activityPage}
                pageLength={ACTIVITY_PAGE_SIZE}
                total={activityQuery.data?.total || events.length}
                onChange={setActivityPage}
              />
            </>
          )}
        </div>
      )}
    </div>
  )
}
