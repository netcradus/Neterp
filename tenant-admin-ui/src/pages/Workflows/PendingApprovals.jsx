import { useEffect, useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { Pagination } from '../../components/Pagination'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { ApprovalActions } from './ApprovalActions'
import { formatAmount, formatDateTime, formatHours, workflowApi } from './workflowApi'

const PAGE_LENGTH = 15

export function PendingApprovals({ notify, onOpenRequest, refreshKey, onChanged }) {
  const [search, setSearch] = useState('')
  const [debounced, setDebounced] = useState('')
  const [priority, setPriority] = useState('')
  const [docType, setDocType] = useState('')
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
      workflowApi.pending({ search: debounced, priority, document_type: docType, page, page_length: PAGE_LENGTH }),
    [debounced, priority, docType, page, refreshKey],
  )
  const rows = data?.rows || []
  const docTypes = [...new Set(rows.map((r) => r.reference_doctype))]

  const done = () => {
    reload()
    onChanged?.()
  }

  return (
    <section className="nx-card">
      <div className="nx-card-head">
        <div>
          <h2>Pending Approvals</h2>
          <p className="nx-muted">
            {data?.can_view_all
              ? 'All approval requests awaiting a decision. You can act on those assigned to you.'
              : 'Approval requests assigned to you.'}
          </p>
        </div>
        <StatusBadge status={`${data?.total ?? 0} Pending`} />
      </div>

      <div className="nx-toolbar">
        <div className="nx-search-box nx-flex-1">
          <Icon name="search" size={16} />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search document number, title or workflow…"
          />
        </div>
        <select className="nx-select" value={docType} onChange={(e) => { setDocType(e.target.value); setPage(1) }} aria-label="Document type">
          <option value="">All document types</option>
          {[...new Set([...docTypes, docType].filter(Boolean))].map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </select>
        <select className="nx-select" value={priority} onChange={(e) => { setPriority(e.target.value); setPage(1) }} aria-label="Priority">
          <option value="">All priorities</option>
          {['Urgent', 'High', 'Normal', 'Low'].map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
      </div>

      {loading && !data ? (
        <div className="nx-loading-box">Loading pending approvals…</div>
      ) : error ? (
        <div className="nx-error-banner">
          <span>{error}</span>
          <button type="button" className="nx-btn" onClick={reload}>
            Retry
          </button>
        </div>
      ) : rows.length === 0 ? (
        <EmptyState title="No pending approvals" description="Requests raised by active workflows appear here." />
      ) : (
        <>
          <div className="nx-table-wrap">
            <table className="nx-table nx-wf-table">
              <thead>
                <tr>
                  <th>Document</th>
                  <th>Requested By</th>
                  <th>Requested</th>
                  <th className="nx-align-right">Amount</th>
                  <th>Current Stage</th>
                  <th>Pending Since</th>
                  <th>Priority</th>
                  <th>Status</th>
                  <th className="nx-align-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.name}>
                    <td>
                      <button type="button" className="nx-link-btn" onClick={() => onOpenRequest(r.name)}>
                        {r.reference_name}
                      </button>
                      <div className="nx-cell-sub">{r.reference_doctype}</div>
                    </td>
                    <td>{r.requested_by_name}</td>
                    <td>{formatDateTime(r.requested_on)}</td>
                    <td className="nx-align-right">{formatAmount(r.amount)}</td>
                    <td>
                      {r.current_stage_name}
                      <div className="nx-cell-sub">
                        Stage {r.current_stage} of {r.total_stages}
                      </div>
                    </td>
                    <td>{formatHours(r.pending_hours)}</td>
                    <td>
                      <StatusBadge status={r.priority} />
                    </td>
                    <td>
                      <StatusBadge status={r.is_overdue ? 'Overdue' : r.status} />
                    </td>
                    <td className="nx-align-right">
                      <div className="nx-row-actions nx-wf-row-actions">
                        <button type="button" className="nx-btn nx-btn-sm" onClick={() => onOpenRequest(r.name)}>
                          View Details
                        </button>
                        {r.my_task ? (
                          <ApprovalActions
                            task={{
                              ...r.my_task,
                              allowed_actions: r.my_task.allowed_actions.filter((a) => a !== 'Delegate'),
                            }}
                            notify={notify}
                            onDone={done}
                          />
                        ) : (
                          <span className="nx-muted nx-wf-not-yours">Not assigned to you</span>
                        )}
                      </div>
                    </td>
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
