const SUCCESS = ['active', 'approved', 'ok', 'enabled', 'completed', 'stage completed', 'change applied', 'document submitted', 'low']
const WARNING = [
  'pending',
  'pending approval',
  'open',
  'not configured',
  'warning',
  'action',
  'in progress',
  'changes requested',
  'request changes',
  'reminder',
  'high',
  'escalated',
  'submitted',
]
const DANGER = [
  'inactive',
  'disabled',
  'suspended',
  'expired',
  'rejected',
  'alert',
  'overdue',
  'urgent',
  'no approver',
  'proceed failed',
]

export function StatusBadge({ status }) {
  const normalized = String(status || '').toLowerCase()
  let variant = 'neutral'
  if (SUCCESS.includes(normalized)) {
    variant = 'success'
  } else if (WARNING.includes(normalized)) {
    variant = 'warning'
  } else if (DANGER.includes(normalized) || normalized.endsWith(' overdue')) {
    variant = 'danger'
  }

  return <span className={`nx-badge nx-badge-${variant}`}>{status}</span>
}
