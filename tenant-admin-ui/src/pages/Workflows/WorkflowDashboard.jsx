import { EmptyState } from '../../components/EmptyState'
import { StatCard } from '../../components/StatCard'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { formatAmount, formatDateTime, formatHours, workflowApi } from './workflowApi'

export function WorkflowDashboard({ onOpenRequest, onGoTo, refreshKey }) {
  const { data, loading, error, reload } = useAsyncData(() => workflowApi.dashboard(), [refreshKey])

  if (loading && !data) return <div className="nx-loading-box">Loading workflow dashboard…</div>
  if (error)
    return (
      <div className="nx-error-banner">
        <span>{error}</span>
        <button type="button" className="nx-btn" onClick={reload}>
          Retry
        </button>
      </div>
    )

  const k = data.kpis
  const totalRequests = data.status_summary.reduce((sum, s) => sum + s.count, 0)

  return (
    <div className="nx-stack">
      <div className="nx-kpi-grid">
        <StatCard
          label="Total Workflows"
          value={k.total_workflows}
          subtext={`${k.active_workflows} active · ${k.draft_workflows} draft · ${k.inactive_workflows} inactive`}
        />
        <StatCard label="Pending Approvals" value={k.pending_approvals} accent subtext="Awaiting a decision" />
        <StatCard
          label="Overdue Approvals"
          value={k.overdue_approvals}
          subtext={k.overdue_approvals ? 'Past their SLA' : 'All within SLA'}
        />
        <StatCard
          label="Average Approval Time"
          value={k.avg_approval_hours === null ? '—' : formatHours(k.avg_approval_hours)}
          subtext={`${k.completed_approvals} completed approvals`}
        />
      </div>

      <div className="nx-two-col">
        <section className="nx-card">
          <div className="nx-card-head">
            <div>
              <h2>Pending Approval Queue</h2>
              <p className="nx-muted">Oldest requests first</p>
            </div>
            <button type="button" className="nx-btn nx-btn-sm" onClick={() => onGoTo('pending')}>
              View all
            </button>
          </div>
          {data.pending_queue.length === 0 ? (
            <EmptyState title="Nothing waiting" description="Pending approval requests appear here." />
          ) : (
            <ul className="nx-list">
              {data.pending_queue.map((r) => (
                <li key={r.name} className="nx-list-item nx-clickable" onClick={() => onOpenRequest(r.name)}>
                  <div>
                    <div className="nx-list-title">
                      {r.reference_doctype} {r.reference_name}
                    </div>
                    <small className="nx-muted">
                      {r.current_stage_name} ({r.current_stage}/{r.total_stages}) · {r.requested_by_name} ·{' '}
                      {formatHours(r.pending_hours)} ago
                    </small>
                  </div>
                  <div className="nx-wf-right">
                    <strong>{formatAmount(r.amount)}</strong>
                    <StatusBadge status={r.is_overdue ? 'Overdue' : r.priority} />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="nx-card">
          <div className="nx-card-head">
            <div>
              <h2>Workflow Status Summary</h2>
              <p className="nx-muted">{totalRequests} approval requests in total</p>
            </div>
          </div>
          <div className="nx-wf-bars">
            {data.status_summary.map((s) => {
              const pct = totalRequests ? Math.round((s.count / totalRequests) * 100) : 0
              return (
                <div key={s.status} className="nx-wf-bar-row">
                  <span>{s.status}</span>
                  <div className="nx-progress-track">
                    <div
                      className={`nx-progress-fill nx-wf-fill-${s.status.toLowerCase().replace(/\s+/g, '-')}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                  <strong>{s.count}</strong>
                </div>
              )
            })}
          </div>
        </section>
      </div>

      <div className="nx-two-col">
        <section className="nx-card">
          <div className="nx-card-head">
            <div>
              <h2>Overdue Tasks</h2>
              <p className="nx-muted">Approvals past their SLA</p>
            </div>
            <button type="button" className="nx-btn nx-btn-sm" onClick={() => onGoTo('escalations')}>
              Escalations
            </button>
          </div>
          {data.overdue_tasks.length === 0 ? (
            <EmptyState title="No overdue tasks" description="Every open approval is within its SLA." />
          ) : (
            <ul className="nx-list">
              {data.overdue_tasks.map((t) => (
                <li key={t.task} className="nx-list-item nx-clickable" onClick={() => onOpenRequest(t.approval_request)}>
                  <div>
                    <div className="nx-list-title">
                      {t.reference_doctype} {t.reference_name}
                    </div>
                    <small className="nx-muted">
                      {t.stage_name} · {t.assigned_to_name}
                    </small>
                  </div>
                  <StatusBadge status={`${formatHours(t.overdue_hours)} overdue`} />
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="nx-card">
          <div className="nx-card-head">
            <div>
              <h2>Recent Workflow Activity</h2>
              <p className="nx-muted">Latest decisions and configuration changes</p>
            </div>
            <button type="button" className="nx-btn nx-btn-sm" onClick={() => onGoTo('history')}>
              Full history
            </button>
          </div>
          {data.recent_activity.length === 0 ? (
            <EmptyState title="No activity yet" description="Approval decisions will be logged here." />
          ) : (
            <ul className="nx-list">
              {data.recent_activity.map((a) => (
                <li key={a.name} className="nx-list-item">
                  <div>
                    <div className="nx-list-title">
                      {a.action}
                      {a.reference_name ? ` · ${a.reference_doctype} ${a.reference_name}` : a.workflow_name ? ` · ${a.workflow_name}` : ''}
                    </div>
                    <small className="nx-muted">
                      {a.actor_name} · {formatDateTime(a.creation)}
                    </small>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  )
}
