import { useEffect, useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { Pagination } from '../../components/Pagination'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet } from '../../services/api'

const ACTIVITY_PAGE_SIZE = 20

export function ReportsPage() {
  const [tab, setTab] = useState('reports')
  const [reportType, setReportType] = useState('user_directory')
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [reportStatus, setReportStatus] = useState('')

  const [activityCategory, setActivityCategory] = useState('All')
  const [activityUser, setActivityUser] = useState('')
  const [activitySearch, setActivitySearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [activityPage, setActivityPage] = useState(1)

  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedSearch(activitySearch)
      setActivityPage(1)
    }, 300)
    return () => clearTimeout(t)
  }, [activitySearch])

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
        from_date: fromDate,
        to_date: toDate,
        status: reportType === 'workflow_approvals' ? reportStatus : '',
      }),
    [reportType, fromDate, toDate, reportStatus],
  )

  const activityQuery = useAsyncData(
    () =>
      apiGet('netryx.tenant_api.activity.get_activity_logs', {
        category: activityCategory,
        user_filter: activityUser,
        search: debouncedSearch,
        limit: ACTIVITY_PAGE_SIZE,
        offset: (activityPage - 1) * ACTIVITY_PAGE_SIZE,
      }),
    [activityCategory, activityUser, debouncedSearch, activityPage],
  )

  const handleDownloadCsv = () => {
    const csvText = reportQuery.data?.csv
    if (!csvText) return
    const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.setAttribute('download', `netryx-${reportType}.csv`)
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    URL.revokeObjectURL(url)
  }

  const catalog = overviewQuery.data?.catalog || []
  const columns = reportQuery.data?.columns || []
  const rows = reportQuery.data?.rows || []
  const events = activityQuery.data?.events || []
  const categories = activityQuery.data?.categories || ['All']
  const users = activityQuery.data?.users || []

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">Tenant Admin / Reports &amp; Audit</div>
          <h1>Reports &amp; Activity Audit</h1>
          <p className="nx-muted">
            Inspect tenant-scoped operational intelligence, export sanitized CSV datasets, and review
            immutable workspace audit logs.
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
            <button
              type="button"
              className={`nx-tab${tab === 'activity' ? ' is-active' : ''}`}
              onClick={() => setTab('activity')}
            >
              Activity &amp; Audit Log
            </button>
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
                  onClick={() => setReportType(item.id)}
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

          <div className="nx-card">
            <div className="nx-card-head">
              <div className="nx-filter-bar" style={{ marginBottom: 0 }}>
                <label className="nx-field" style={{ flexDirection: 'row', alignItems: 'center' }}>
                  <span>From</span>
                  <input
                    type="date"
                    value={fromDate}
                    onChange={(e) => setFromDate(e.target.value)}
                  />
                </label>
                <label className="nx-field" style={{ flexDirection: 'row', alignItems: 'center' }}>
                  <span>To</span>
                  <input
                    type="date"
                    value={toDate}
                    onChange={(e) => setToDate(e.target.value)}
                  />
                </label>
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
                {(fromDate || toDate || reportStatus) ? (
                  <button
                    type="button"
                    className="nx-btn nx-btn-sm"
                    onClick={() => {
                      setFromDate('')
                      setToDate('')
                      setReportStatus('')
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
                  className="nx-btn nx-btn-sm nx-btn-primary"
                  disabled={!rows.length}
                  onClick={handleDownloadCsv}
                >
                  Export CSV
                </button>
              </div>
            </div>

            {reportQuery.loading ? (
              <div className="nx-loading-box">Generating report...</div>
            ) : reportQuery.error ? (
              <div className="nx-error-banner">
                <span>{reportQuery.error}</span>
                <button type="button" className="nx-btn" onClick={reportQuery.reload}>
                  Retry
                </button>
              </div>
            ) : rows.length === 0 ? (
              <EmptyState
                title="No records match this report filter"
                description="Try clearing the date range or selecting a different operational report."
              />
            ) : (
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
