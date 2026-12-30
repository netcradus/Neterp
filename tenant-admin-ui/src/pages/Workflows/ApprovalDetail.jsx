import { Modal } from '../../components/Modal'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { ApprovalActions } from './ApprovalActions'
import { formatAmount, formatDateTime, formatHours, workflowApi } from './workflowApi'

export function ApprovalDetail({ name, onClose, onChanged, notify }) {
  const { data, loading, error, reload } = useAsyncData(
    () => (name ? workflowApi.detail(name) : Promise.resolve(null)),
    [name],
  )
  const req = data?.request

  const handleDone = () => {
    reload()
    onChanged?.()
  }

  return (
    <Modal
      open={Boolean(name)}
      onClose={onClose}
      title={req ? `${req.reference_doctype} ${req.reference_name}` : 'Approval request'}
      subtitle={req ? `${name} · ${req.workflow_name}` : name}
      wide
    >
      {loading ? (
        <div className="nx-loading-box">Loading approval…</div>
      ) : error ? (
        <div className="nx-error-banner">
          <span>{error}</span>
          <button type="button" className="nx-btn" onClick={reload}>
            Retry
          </button>
        </div>
      ) : req ? (
        <div className="nx-stack">
          <div className="nx-wf-summary">
            <div>
              <small>Status</small>
              <StatusBadge status={req.is_overdue ? 'Overdue' : req.status} />
            </div>
            <div>
              <small>Requested by</small>
              <strong>{req.requested_by_name}</strong>
            </div>
            <div>
              <small>Requested</small>
              <strong>{formatDateTime(req.requested_on)}</strong>
            </div>
            <div>
              <small>Amount</small>
              <strong>{formatAmount(req.amount)}</strong>
            </div>
            <div>
              <small>Priority</small>
              <StatusBadge status={req.priority} />
            </div>
            <div>
              <small>Trigger</small>
              <strong>{req.trigger_event}</strong>
            </div>
          </div>

          {req.watch_field ? (
            <div className="nx-info-box">
              Requested change to <strong>{req.watch_field}</strong>:{' '}
              <code>{req.previous_value || '(empty)'}</code> → <code>{req.proposed_value || '(empty)'}</code>
            </div>
          ) : null}

          {data.todo_detail ? (
            <div className="nx-info-box" style={{ display: 'grid', gap: 6 }}>
              <div><strong>Task Subject:</strong> {data.todo_detail.subject}</div>
              <div><strong>Description:</strong> {data.todo_detail.description || '—'}</div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 16 }}>
                <span><strong>Creator:</strong> {data.todo_detail.owner_name || data.todo_detail.owner}</span>
                <span><strong>Priority:</strong> {data.todo_detail.priority}</span>
                <span><strong>Due Date:</strong> {data.todo_detail.due_date || '—'}</span>
              </div>
            </div>
          ) : null}

          {req.my_task ? (
            <div className="nx-wf-action-bar">
              <div>
                <strong>Your decision is needed</strong>
                <p className="nx-muted">Stage: {req.my_task.stage_name}</p>
              </div>
              <ApprovalActions task={req.my_task} notify={notify} onDone={handleDone} size="md" />
            </div>
          ) : null}

          <section>
            <h3 className="nx-wf-section-title">Approval stages</h3>
            <ol className="nx-wf-stages">
              {data.stages.map((stage) => (
                <li key={stage.number} className={`nx-wf-stage is-${stage.state.toLowerCase().replace(/\s+/g, '-')}`}>
                  <div className="nx-wf-stage-head">
                    <span className="nx-wf-stage-num">{stage.number}</span>
                    <div className="nx-flex-1">
                      <strong>{stage.stage_name}</strong>
                      <small className="nx-muted">
                        {' '}
                        · {stage.approver_user || stage.approver_role} · min {stage.min_approvals}
                        {stage.sla_hours ? ` · SLA ${stage.sla_hours}h` : ''}
                      </small>
                    </div>
                    <StatusBadge status={stage.state} />
                  </div>
                  {stage.tasks.length ? (
                    <ul className="nx-wf-stage-tasks">
                      {stage.tasks.map((t) => (
                        <li key={t.name}>
                          <span>
                            {t.assigned_to_name}
                            {t.is_escalation ? <em className="nx-wf-tag">escalation</em> : null}
                            {t.delegated_from ? <em className="nx-wf-tag">delegated</em> : null}
                          </span>
                          <span className="nx-muted">{t.comments || ''}</span>
                          <StatusBadge status={t.status} />
                        </li>
                      ))}
                    </ul>
                  ) : null}
                </li>
              ))}
            </ol>
          </section>

          <section>
            <h3 className="nx-wf-section-title">History</h3>
            <ul className="nx-wf-timeline">
              {data.history.map((h, idx) => (
                <li key={`${h.creation}-${idx}`}>
                  <div className="nx-wf-timeline-dot" />
                  <div>
                    <strong>{h.action}</strong>
                    {h.stage_name ? <span className="nx-muted"> · {h.stage_name}</span> : null}
                    {h.target_user ? <span className="nx-muted"> → {h.target_user_name}</span> : null}
                    <div className="nx-muted">
                      {h.actor_name} · {formatDateTime(h.creation)}
                      {h.previous_status && h.new_status && h.previous_status !== h.new_status
                        ? ` · ${h.previous_status} → ${h.new_status}`
                        : ''}
                    </div>
                    {h.comments ? <div className="nx-wf-comment">“{h.comments}”</div> : null}
                  </div>
                </li>
              ))}
            </ul>
          </section>

          <div className="nx-modal-foot">
            <span className="nx-muted nx-flex-1">
              Pending {formatHours(req.pending_hours)}
              {req.escalation_level ? ` · escalated ×${req.escalation_level}` : ''}
            </span>
            <a className="nx-btn" href={req.document_route} target="_blank" rel="noreferrer">
              Open document
            </a>
          </div>
        </div>
      ) : null}
    </Modal>
  )
}
