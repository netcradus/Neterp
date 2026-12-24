import { useState } from 'react'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { workflowApi } from './workflowApi'

const ACTION_CONFIG = {
  Approve: {
    title: 'Approve request',
    message: 'Approve this stage. If it is the final stage the document proceeds.',
    confirmLabel: 'Approve',
    commentLabel: 'Comment',
    commentRequired: false,
    className: 'nx-btn-primary',
    call: (task, comment) => workflowApi.approve(task, comment),
    toast: 'Approved.',
  },
  Reject: {
    title: 'Reject request',
    message: 'Rejected documents cannot continue through approval.',
    confirmLabel: 'Reject',
    commentLabel: 'Reason for rejection',
    commentRequired: true,
    danger: true,
    className: 'nx-btn-danger',
    call: (task, comment) => workflowApi.reject(task, comment),
    toast: 'Request rejected.',
  },
  'Request Changes': {
    title: 'Request changes',
    message: 'The document is returned to the requester to amend and resubmit.',
    confirmLabel: 'Request Changes',
    commentLabel: 'What needs to change',
    commentRequired: true,
    className: '',
    call: (task, comment) => workflowApi.requestChanges(task, comment),
    toast: 'Changes requested from the requester.',
  },
  Delegate: {
    title: 'Delegate approval',
    message: 'Hand this approval to another user. You stay on record as the delegator.',
    confirmLabel: 'Delegate',
    commentLabel: 'Reason for delegating',
    commentRequired: true,
    className: '',
    toast: 'Approval delegated.',
  },
}

export function ApprovalActions({ task, onDone, notify, size = 'sm' }) {
  const [active, setActive] = useState(null)
  const [candidates, setCandidates] = useState([])
  const [delegateTo, setDelegateTo] = useState('')

  if (!task?.name || !task.allowed_actions?.length) return null

  const open = async (action) => {
    if (action === 'Delegate') {
      setDelegateTo('')
      try {
        const res = await workflowApi.delegateCandidates(task.name)
        setCandidates(res?.users || [])
      } catch (err) {
        notify(err.message || 'Unable to load users.', 'error')
        return
      }
    }
    setActive(action)
  }

  const cfg = active ? ACTION_CONFIG[active] : null

  const confirm = async (comment) => {
    if (active === 'Delegate') {
      if (!delegateTo) throw new Error('Choose a user to delegate to.')
      await workflowApi.delegate(task.name, delegateTo, comment)
    } else {
      await cfg.call(task.name, comment)
    }
    notify(cfg.toast, 'success')
    onDone?.()
  }

  return (
    <>
      <div className="nx-row-actions">
        {task.allowed_actions.map((action) => (
          <button
            key={action}
            type="button"
            className={`nx-btn nx-btn-${size} ${ACTION_CONFIG[action]?.className || ''}`}
            onClick={() => open(action)}
          >
            {action}
          </button>
        ))}
      </div>
      <ConfirmDialog
        open={Boolean(cfg)}
        title={cfg?.title}
        message={cfg?.message}
        confirmLabel={cfg?.confirmLabel}
        danger={cfg?.danger}
        commentLabel={cfg?.commentLabel}
        commentRequired={cfg?.commentRequired}
        onConfirm={confirm}
        onClose={() => setActive(null)}
      >
        {active === 'Delegate' ? (
          <label className="nx-field">
            <span>Delegate to *</span>
            <select value={delegateTo} onChange={(e) => setDelegateTo(e.target.value)}>
              <option value="">Select a user…</option>
              {candidates.map((u) => (
                <option key={u.name} value={u.name}>
                  {u.full_name}
                </option>
              ))}
            </select>
          </label>
        ) : null}
      </ConfirmDialog>
    </>
  )
}
