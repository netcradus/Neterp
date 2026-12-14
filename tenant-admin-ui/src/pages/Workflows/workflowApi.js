import { apiGet, apiPost } from '../../services/api'

const M = 'netryx.tenant_api.workflow_center'

export const workflowApi = {
  options: (documentType) => apiGet(`${M}.get_workflow_options`, { document_type: documentType }),
  dashboard: () => apiGet(`${M}.get_workflow_dashboard`),

  definitions: (params) => apiGet(`${M}.get_workflow_definitions`, params),
  definition: (name) => apiGet(`${M}.get_workflow_definition`, { name }),
  create: (data, activate) => apiPost(`${M}.create_workflow`, { data, activate: activate ? 1 : 0 }),
  update: (name, data, activate) =>
    apiPost(`${M}.update_workflow`, { name, data, activate: activate ? 1 : 0 }),
  activate: (name) => apiPost(`${M}.activate_workflow`, { name }),
  deactivate: (name) => apiPost(`${M}.deactivate_workflow`, { name }),
  duplicate: (name) => apiPost(`${M}.duplicate_workflow`, { name }),
  remove: (name) => apiPost(`${M}.delete_workflow`, { name }),

  matrix: (documentType) => apiGet(`${M}.get_approval_matrix`, { document_type: documentType }),
  saveMatrix: (documentType, rules) =>
    apiPost(`${M}.update_approval_matrix`, { document_type: documentType, rules }),

  pending: (params) => apiGet(`${M}.get_pending_approvals`, params),
  myTasks: (params) => apiGet(`${M}.get_my_tasks`, params),
  detail: (name) => apiGet(`${M}.get_approval_detail`, { name }),
  delegateCandidates: (task) => apiGet(`${M}.get_delegate_candidates`, { task }),

  approve: (task, comment) => apiPost(`${M}.approve_workflow`, { task, comment }),
  reject: (task, comment) => apiPost(`${M}.reject_workflow`, { task, comment }),
  requestChanges: (task, comment) => apiPost(`${M}.request_workflow_changes`, { task, comment }),
  delegate: (task, delegateTo, comment) =>
    apiPost(`${M}.delegate_workflow`, { task, delegate_to: delegateTo, comment }),

  history: (params) => apiGet(`${M}.get_workflow_history`, params),
  escalations: () => apiGet(`${M}.get_escalations`),
  reassign: ({ task, request, toUser, comment }) =>
    apiPost(`${M}.reassign_approval`, { task, request, to_user: toUser, comment }),
  runEscalationCheck: () => apiPost(`${M}.run_escalation_check`, {}),
}

export function formatDateTime(value) {
  if (!value) return '—'
  const d = new Date(String(value).replace(' ', 'T'))
  if (Number.isNaN(d.getTime())) return String(value)
  return d.toLocaleString(undefined, {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function formatDate(value) {
  if (!value) return '—'
  const d = new Date(String(value).replace(' ', 'T'))
  if (Number.isNaN(d.getTime())) return String(value)
  return d.toLocaleDateString(undefined, { day: '2-digit', month: 'short', year: 'numeric' })
}

export function formatAmount(value) {
  const n = Number(value) || 0
  if (!n) return '—'
  return n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

export function formatHours(hours) {
  const h = Number(hours) || 0
  if (h < 1) return `${Math.max(1, Math.round(h * 60))}m`
  if (h < 48) return `${Math.round(h)}h`
  return `${Math.round(h / 24)}d`
}
