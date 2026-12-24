import { useEffect, useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { Pagination } from '../../components/Pagination'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { formatDateTime, workflowApi } from './workflowApi'

const PAGE_LENGTH = 25

export function WorkflowHistory({ onOpenRequest, refreshKey }) {
  const [search, setSearch] = useState('')
  const [debounced, setDebounced] = useState('')
  const [action, setAction] = useState('')
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [page, setPage] = useState(1)

  useEffect(() => {
    const t = setTimeout(() => {
      setDebounced(search)
      setPage(1)
    }, 300)
    return () => clearTimeout(t)
  }, [search])

  const { data, loading, error, reload } = useAsyncData(
    () =>
      workflowApi.history({
        search: debounced,
        action,
        from_date: fromDate,
        to_date: toDate,
        page,
        page_length: PAGE_LENGTH,
      }),
    [debounced, action, fromDate, toDate, page, refreshKey],
  )
  const rows = data?.rows || []

  return (
    <section className="nx-card">
      <div className="nx-card-head">
        <div>
          <h2>Workflow History</h2>
          <p className="nx-muted">Append-only audit trail of every approval decision and configuration change</p>
        </div>
      </div>

      <div className="nx-toolbar">
        <div className="nx-search-box nx-flex-1">
          <Icon name="search" size={16} />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search document, workflow, approver, comment…"
          />
        </div>
        <select className="nx-select" value={action} onChange={(e) => { setAction(e.target.value); setPage(1) }} aria-label="Action">
          <option value="">All actions</option>
          {(data?.actions || []).map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </select>
        <input
          type="date"
          className="nx-select"
          value={fromDate}
          onChange={(e) => { setFromDate(e.target.value); setPage(1) }}
          aria-label="From date"
        />
        <input
          type="date"
          className="nx-select"
          value={toDate}
          onChange={(e) => { setToDate(e.target.value); setPage(1) }}
          aria-label="To date"
        />
      </div>

      {loading && !data ? (
        <div className="nx-loading-box">Loading history…</div>
      ) : error ? (
        <div className="nx-error-banner">
          <span>{error}</span>
          <button type="button" className="nx-btn" onClick={reload}>
            Retry
          </button>
        </div>
      ) : rows.length === 0 ? (
        <EmptyState title="No history entries" description="Approval decisions are recorded here as they happen." />
      ) : (
        <>
          <div className="nx-table-wrap">
            <table className="nx-table nx-wf-table">
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>Document Reference</th>
                  <th>Workflow</th>
                  <th>Approver</th>
                  <th>Action</th>
                  <th>Previous → New Status</th>
                  <th>Comments</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.name}>
                    <td className="nx-nowrap">{formatDateTime(r.creation)}</td>
                    <td>
                      {r.approval_request ? (
                        <button type="button" className="nx-link-btn" onClick={() => onOpenRequest(r.approval_request)}>
                          {r.reference_name}
                        </button>
                      ) : (
                        r.reference_name || '—'
                      )}
                      <div className="nx-cell-sub">{r.reference_doctype}</div>
                    </td>
                    <td>
                      {r.workflow_name || '—'}
                      {r.stage_name ? <div className="nx-cell-sub">{r.stage_name}</div> : null}
                    </td>
                    <td>
                      {r.actor_name}
                      {r.target_user ? <div className="nx-cell-sub">→ {r.target_user_name}</div> : null}
                    </td>
                    <td>
                      <StatusBadge status={r.action} />
                    </td>
                    <td className="nx-nowrap">
                      {r.previous_status || r.new_status ? `${r.previous_status || '—'} → ${r.new_status || '—'}` : '—'}
                    </td>
                    <td className="nx-wf-comment-cell">{r.comments || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={page} pageLength={PAGE_LENGTH} total={data.total} onChange={setPage} />
        </>
      )}
    </section>
  )
}
