import { useState } from 'react'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { EmptyState } from '../../components/EmptyState'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { formatDateTime, formatHours, workflowApi } from './workflowApi'

export function Escalations({ notify, onOpenRequest, refreshKey, onChanged }) {
  const { data, loading, error, reload } = useAsyncData(() => workflowApi.escalations(), [refreshKey])
  const [reassign, setReassign] = useState(null)
  const [toUser, setToUser] = useState('')
  const [checking, setChecking] = useState(false)

  const runCheck = async () => {
    setChecking(true)
    try {
      const res = await workflowApi.runEscalationCheck()
      notify(
        `Escalation check done: ${res.escalated} escalated, ${res.reminders} reminder(s), ${res.overdue_without_target} without an escalation contact.`,
        'success',
      )
      reload()
      onChanged?.()
    } catch (err) {
      notify(err.message || 'Escalation check failed.', 'error')
    } finally {
      setChecking(false)
    }
  }

  const confirmReassign = async (comment) => {
    if (!toUser) throw new Error('Choose the user to assign.')
    await workflowApi.reassign({ task: reassign.task, request: reassign.request, toUser, comment })
    notify('Approval reassigned.', 'success')
    reload()
    onChanged?.()
  }

  if (loading && !data) return <div className="nx-loading-box">Loading escalations…</div>
  if (error)
    return (
      <div className="nx-error-banner">
        <span>{error}</span>
        <button type="button" className="nx-btn" onClick={reload}>
          Retry
        </button>
      </div>
    )

  return (
    <div className="nx-stack">
      <section className="nx-card">
        <div className="nx-card-head">
          <div>
            <h2>Overdue Approvals</h2>
            <p className="nx-muted">
              Open tasks past their SLA. The hourly check escalates them to the configured contacts; nothing is ever
              approved automatically.
            </p>
          </div>
          <button type="button" className="nx-btn nx-btn-primary" onClick={runCheck} disabled={checking}>
            {checking ? 'Checking…' : 'Run Escalation Check Now'}
          </button>
        </div>
        {data.overdue.length === 0 ? (
          <EmptyState title="No overdue approvals" description="Every open task is within its SLA." />
        ) : (
          <div className="nx-table-wrap">
            <table className="nx-table nx-wf-table">
              <thead>
                <tr>
                  <th>Document</th>
                  <th>Stage</th>
                  <th>Assigned To</th>
                  <th>Due</th>
                  <th>Overdue By</th>
                  <th>Escalation</th>
                  <th className="nx-align-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.overdue.map((t) => (
                  <tr key={t.name}>
                    <td>
                      <button type="button" className="nx-link-btn" onClick={() => onOpenRequest(t.approval_request)}>
                        {t.reference_name}
                      </button>
                      <div className="nx-cell-sub">{t.reference_doctype}</div>
                    </td>
                    <td>{t.stage_name}</td>
                    <td>
                      {t.assigned_to_name}
                      {t.is_escalation ? <div className="nx-cell-sub">escalation contact</div> : null}
                    </td>
                    <td>{formatDateTime(t.due_on)}</td>
                    <td>
                      <StatusBadge status={`${formatHours(t.overdue_hours)} overdue`} />
                    </td>
                    <td>{t.escalation_raised ? 'Escalated' : 'Not yet escalated'}</td>
                    <td className="nx-align-right">
                      <button
                        type="button"
                        className="nx-btn nx-btn-sm"
                        onClick={() => {
                          setToUser('')
                          setReassign({ task: t.name, label: `${t.reference_name} (${t.assigned_to_name})` })
                        }}
                      >
                        Reassign
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {data.unassigned.length ? (
        <section className="nx-card">
          <div className="nx-card-head">
            <div>
              <h2>Approvals Without an Approver</h2>
              <p className="nx-muted">No active user holds the stage role and no escalation contact is set.</p>
            </div>
          </div>
          <ul className="nx-list">
            {data.unassigned.map((r) => (
              <li key={r.name} className="nx-list-item">
                <div>
                  <button type="button" className="nx-link-btn" onClick={() => onOpenRequest(r.name)}>
                    {r.reference_doctype} {r.reference_name}
                  </button>
                  <small className="nx-muted"> · {r.current_stage_name} · pending {formatHours(r.pending_hours)}</small>
                </div>
                <button
                  type="button"
                  className="nx-btn nx-btn-sm nx-btn-primary"
                  onClick={() => {
                    setToUser('')
                    setReassign({ request: r.name, label: `${r.reference_name} (${r.current_stage_name})` })
                  }}
                >
                  Assign Approver
                </button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <div className="nx-two-col">
        <section className="nx-card">
          <div className="nx-card-head">
            <div>
              <h2>Escalation Rules</h2>
              <p className="nx-muted">SLA, reminder and escalation contacts per active workflow</p>
            </div>
          </div>
          {data.rules.length === 0 ? (
            <EmptyState title="No active workflows" />
          ) : (
            <ul className="nx-list">
              {data.rules.map((r) => (
                <li key={r.name} className="nx-list-item">
                  <div>
                    <div className="nx-list-title">{r.workflow_name}</div>
                    <small className="nx-muted">
                      SLA {r.sla_hours || '—'}h · reminders every {r.reminder_interval_hours || '—'}h · escalate to{' '}
                      {r.escalation_user_name || r.escalation_role || 'stage contacts only'}
                    </small>
                  </div>
                  <span className="nx-muted">{r.document_type}</span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="nx-card">
          <div className="nx-card-head">
            <div>
              <h2>Escalation History</h2>
              <p className="nx-muted">Reminders, escalations and reassignments</p>
            </div>
          </div>
          {data.history.length === 0 ? (
            <EmptyState title="No escalations yet" />
          ) : (
            <ul className="nx-list">
              {data.history.map((h) => (
                <li key={h.name} className="nx-list-item">
                  <div>
                    <div className="nx-list-title">
                      {h.action} · {h.reference_doctype} {h.reference_name}
                    </div>
                    <small className="nx-muted">
                      {h.target_user ? `→ ${h.target_user_name} · ` : ''}
                      {formatDateTime(h.creation)}
                      {h.comments ? ` · ${h.comments}` : ''}
                    </small>
                  </div>
                  <StatusBadge status={h.action} />
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <ConfirmDialog
        open={Boolean(reassign)}
        title="Reassign approval"
        message={reassign ? `Assign ${reassign.label} to another approver.` : ''}
        confirmLabel="Reassign"
        commentLabel="Reason"
        commentRequired
        onConfirm={confirmReassign}
        onClose={() => setReassign(null)}
      >
        <label className="nx-field">
          <span>Assign to *</span>
          <select value={toUser} onChange={(e) => setToUser(e.target.value)}>
            <option value="">Select a user…</option>
            {data.users.map((u) => (
              <option key={u.name} value={u.name}>
                {u.full_name}
              </option>
            ))}
          </select>
        </label>
      </ConfirmDialog>
    </div>
  )
}
