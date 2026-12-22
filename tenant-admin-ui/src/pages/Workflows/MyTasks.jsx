import { useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { Pagination } from '../../components/Pagination'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { ApprovalActions } from './ApprovalActions'
import { formatAmount, formatDateTime, workflowApi } from './workflowApi'

const BUCKETS = [
  { id: 'pending', label: 'Pending' },
  { id: 'overdue', label: 'Overdue' },
  { id: 'completed', label: 'Completed' },
  { id: 'rejected', label: 'Rejected' },
  { id: 'delegated', label: 'Delegated' },
]
const PAGE_LENGTH = 15

export function MyTasks({ notify, onOpenRequest, refreshKey, onChanged, currentUser }) {
  const [bucket, setBucket] = useState('pending')
  const [page, setPage] = useState(1)
  const { data, loading, error, reload } = useAsyncData(
    () => workflowApi.myTasks({ bucket, page, page_length: PAGE_LENGTH }),
    [bucket, page, refreshKey],
  )
  const rows = data?.rows || []
  const counts = data?.counts || {}

  const done = () => {
    reload()
    onChanged?.()
  }

  return (
    <section className="nx-card">
      <div className="nx-card-head">
        <div>
          <h2>My Tasks</h2>
          <p className="nx-muted">Approval tasks assigned to you</p>
        </div>
      </div>

      <div className="nx-wf-buckets" role="tablist">
        {BUCKETS.map((b) => (
          <button
            key={b.id}
            type="button"
            role="tab"
            aria-selected={bucket === b.id}
            className={`nx-wf-bucket${bucket === b.id ? ' is-active' : ''}${b.id === 'overdue' && counts.overdue ? ' is-alert' : ''}`}
            onClick={() => {
              setBucket(b.id)
              setPage(1)
            }}
          >
            {b.label}
            <span className="nx-wf-bucket-count">{counts[b.id] ?? 0}</span>
          </button>
        ))}
      </div>

      {loading && !data ? (
        <div className="nx-loading-box">Loading your tasks…</div>
      ) : error ? (
        <div className="nx-error-banner">
          <span>{error}</span>
          <button type="button" className="nx-btn" onClick={reload}>
            Retry
          </button>
        </div>
      ) : rows.length === 0 ? (
        <EmptyState
          title={bucket === 'pending' ? 'You are all caught up' : `No ${bucket} tasks`}
          description={bucket === 'pending' ? 'New approval tasks assigned to you will appear here.' : ''}
        />
      ) : (
        <>
          <ul className="nx-wf-task-list">
            {rows.map((t) => (
              <li key={t.name} className={`nx-wf-task${t.is_overdue ? ' is-overdue' : ''}`}>
                <div className="nx-wf-task-main">
                  <button type="button" className="nx-link-btn" onClick={() => onOpenRequest(t.approval_request)}>
                    {t.reference_doctype} {t.reference_name}
                  </button>
                  <div className="nx-muted">
                    {t.workflow_name} · {t.stage_name} · requested by {t.requested_by_name}
                    {t.amount ? ` · ${formatAmount(t.amount)}` : ''}
                  </div>
                  <div className="nx-wf-task-meta">
                    {t.is_escalation ? <em className="nx-wf-tag">escalated to you</em> : null}
                    {t.delegated_from && t.delegated_from !== currentUser ? (
                      <em className="nx-wf-tag">delegated by {t.delegated_from_name}</em>
                    ) : null}
                    {t.delegated_from === currentUser ? (
                      <em className="nx-wf-tag">you delegated to {t.assigned_to_name}</em>
                    ) : null}
                    <span className="nx-muted">
                      {t.status === 'Open'
                        ? `Due ${t.due_on ? formatDateTime(t.due_on) : '—'}`
                        : `Actioned ${formatDateTime(t.acted_on)}`}
                    </span>
                    {t.comments ? <span className="nx-wf-comment">“{t.comments}”</span> : null}
                  </div>
                </div>
                <div className="nx-wf-task-side">
                  <div className="nx-row-actions">
                    {t.priority ? <StatusBadge status={t.priority} /> : null}
                    <StatusBadge status={t.is_overdue ? 'Overdue' : t.status} />
                  </div>
                  {t.actionable ? (
                    <ApprovalActions task={t} notify={notify} onDone={done} />
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
          <Pagination page={page} pageLength={PAGE_LENGTH} total={data.total} onChange={setPage} />
        </>
      )}
    </section>
  )
}
