import { useEffect, useMemo, useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { Modal } from '../../components/Modal'
import { StatCard } from '../../components/StatCard'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet, apiPost } from '../../services/api'

const MODULE_META = {
  todo: {
    crumb: 'Workspace / To Do',
    title: 'To Do & Task Approvals',
    subtitle: 'Manage Frappe ToDo tasks, submit tasks for Tenant Admin approval, and review pending requests.',
    emptyTitle: 'No To Do tasks found',
    emptyDesc: 'Try adjusting your filters or create a new task.',
  },
  calendar: {
    crumb: 'Workspace / Calendar',
    title: 'Calendar & Events',
    subtitle: 'Your events and public tenant calendar entries loaded directly from the database.',
    emptyTitle: 'No events scheduled',
    emptyDesc: 'Events created for your workspace will appear here.',
  },
  files: {
    crumb: 'Workspace / Files',
    title: 'Files',
    subtitle: 'Shared workspace files and your private uploads loaded directly from the database.',
    emptyTitle: 'No files available',
    emptyDesc: 'Uploaded workspace files will appear here.',
  },
}

const INITIAL_TODO_FORM = {
  subject: '',
  description: '',
  date: '',
  priority: 'Medium',
  status: 'Open',
  allocated_to: '',
  request_approval: false,
}

function formatBytes(bytes) {
  const n = Number(bytes || 0)
  if (!n) return '0 B'
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / (1024 * 1024)).toFixed(2)} MB`
}

function todayIso() {
  return new Date().toISOString().slice(0, 10)
}

export function WorkspaceModulePage({ module, notify, currentUser, initialTaskId = '', onClearRouteParam }) {
  const meta = MODULE_META[module] || MODULE_META.todo
  const isTodo = module === 'todo'

  const [statusFilter, setStatusFilter] = useState('')
  const [priorityFilter, setPriorityFilter] = useState('')
  const [approvalFilter, setApprovalFilter] = useState('')
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [modalOpen, setModalOpen] = useState(false)
  const [editingTodo, setEditingTodo] = useState(null)
  const [detailTodo, setDetailTodo] = useState(null)
  const [form, setForm] = useState(INITIAL_TODO_FORM)
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')
  const [togglingPolicy, setTogglingPolicy] = useState(false)
  const [actingTask, setActingTask] = useState('')
  const [rejectTarget, setRejectTarget] = useState(null)
  const [rejectReason, setRejectReason] = useState('')
  const [rejectError, setRejectError] = useState('')

  useEffect(() => {
    const t = setTimeout(() => setDebouncedSearch(search.trim()), 250)
    return () => clearTimeout(t)
  }, [search])

  const query = useAsyncData(
    () =>
      apiGet('netryx.tenant_api.workspace.get_workspace_items', {
        module,
        status: isTodo ? statusFilter : '',
        priority: isTodo ? priorityFilter : '',
        approval_status: isTodo ? approvalFilter : '',
        search: isTodo ? debouncedSearch : '',
      }),
    [module, isTodo, statusFilter, priorityFilter, approvalFilter, debouncedSearch],
  )

  const rows = useMemo(() => query.data?.rows || [], [query.data])
  const reloadQuery = query.reload

  // Refresh live tasks on tab focus and periodically when no modal is open.
  useEffect(() => {
    if (!isTodo) return undefined
    const refresh = () => {
      if (!modalOpen && !detailTodo && !rejectTarget && document.visibilityState === 'visible') {
        reloadQuery()
      }
    }
    const timer = setInterval(refresh, 30000)
    window.addEventListener('focus', refresh)
    document.addEventListener('visibilitychange', refresh)
    return () => {
      clearInterval(timer)
      window.removeEventListener('focus', refresh)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [isTodo, modalOpen, detailTodo, rejectTarget, reloadQuery])

  // Open deep-linked task (#todo/<name>) automatically.
  useEffect(() => {
    if (!isTodo || !initialTaskId) return undefined
    let active = true
    const existing = rows.find((r) => r.name === initialTaskId)
    if (existing) {
      Promise.resolve().then(() => {
        if (!active) return
        setDetailTodo(existing)
        onClearRouteParam?.()
      })
      return () => { active = false }
    }
    apiGet('netryx.tenant_api.workspace.get_workspace_items', { module: 'todo', limit: 100 })
      .then((res) => {
        if (!active) return
        const found = (res?.rows || []).find((r) => r.name === initialTaskId)
        if (found) setDetailTodo(found)
        else notify?.('That task could not be found or you do not have permission to view it.', 'error')
        onClearRouteParam?.()
      })
      .catch(() => {
        if (active) onClearRouteParam?.()
      })
    return () => { active = false }
  }, [isTodo, initialTaskId, rows, notify, onClearRouteParam])
  const perms = query.data?.permissions || { read: 1, write: 0, create: 0 }
  const isAdmin = Boolean(query.data?.is_admin)
  const canCreate = Boolean(perms.create)
  const canWrite = Boolean(perms.write)
  const assignableUsers = query.data?.assignable_users || []
  const requireApproval = Boolean(query.data?.require_approval)
  const counts = query.data?.counts || {
    all: rows.length,
    open: 0,
    pending_approval: 0,
    approved: 0,
    rejected: 0,
    completed: 0,
  }

  const openCreateTodo = () => {
    setEditingTodo(null)
    setForm({
      ...INITIAL_TODO_FORM,
      allocated_to: currentUser || assignableUsers[0]?.name || '',
      request_approval: !isAdmin && requireApproval,
    })
    setFormError('')
    setModalOpen(true)
  }

  const openEditTodo = (row) => {
    setEditingTodo(row)
    setForm({
      subject: row.subject || '',
      description: row.description || '',
      date: row.date || '',
      priority: row.priority || 'Medium',
      status: row.status || 'Open',
      allocated_to: row.allocated_to || currentUser || '',
      request_approval: row.approval_status === 'Pending Approval',
    })
    setFormError('')
    setModalOpen(true)
  }

  const handleTogglePolicy = async (checked) => {
    setTogglingPolicy(true)
    try {
      await apiPost('netryx.tenant_api.workspace.set_todo_approval_setting', {
        require_approval: checked ? 1 : 0,
      })
      notify?.(
        checked
          ? 'All new team tasks now require Tenant Admin approval.'
          : 'Approval is now optional per task for non-admin roles.',
        'success',
      )
      query.reload()
    } catch (err) {
      notify?.(err?.message || 'Unable to update task approval policy.', 'error')
    } finally {
      setTogglingPolicy(false)
    }
  }

  const handleSaveTodo = async (e) => {
    e.preventDefault()
    setFormError('')
    if (!form.subject.trim()) {
      setFormError('Task subject is required.')
      return
    }
    const willSubmitForApproval =
      !isAdmin &&
      !editBlockedApproval &&
      editingTodo?.approval_status !== 'Approved' &&
      (requireApproval || form.request_approval)
    setSaving(true)
    try {
      await apiPost('netryx.tenant_api.workspace.save_todo', {
        name: editingTodo?.name || null,
        subject: form.subject.trim(),
        description: form.description.trim(),
        date: form.date || null,
        priority: form.priority,
        status: willSubmitForApproval && !editingTodo ? 'Open' : form.status,
        allocated_to: form.allocated_to || currentUser || null,
        request_approval: willSubmitForApproval ? 1 : 0,
      })
      notify?.(
        editingTodo
          ? willSubmitForApproval && editingTodo.approval_status === 'Not Required'
            ? 'Task submitted for Tenant Admin approval.'
            : 'Task updated.'
          : willSubmitForApproval
            ? 'Task submitted for Tenant Admin approval.'
            : 'Task created.',
        'success',
      )
      setModalOpen(false)
      query.reload()
    } catch (err) {
      setFormError(err?.message || 'Unable to save task.')
    } finally {
      setSaving(false)
    }
  }

  const handleSetStatus = async (row, nextStatus) => {
    try {
      await apiPost('netryx.tenant_api.workspace.set_todo_status', {
        name: row.name,
        status: nextStatus,
      })
      notify?.(nextStatus === 'Closed' ? 'Task marked Completed.' : `Task marked ${nextStatus}.`, 'success')
      query.reload()
    } catch (err) {
      notify?.(err?.message || 'Unable to update task status.', 'error')
    }
  }

  const handleApproveTask = async (row) => {
    if (!row.approval_task) return
    setActingTask(row.approval_task)
    try {
      await apiPost('netryx.tenant_api.workflow_center.approve_workflow', {
        task: row.approval_task,
        comment: 'Approved via To Do dashboard',
      })
      notify?.(`Approved task "${row.subject}".`, 'success')
      query.reload()
    } catch (err) {
      notify?.(err?.message || 'Unable to approve task.', 'error')
    } finally {
      setActingTask('')
    }
  }

  const openRejectModal = (row) => {
    setRejectTarget(row)
    setRejectReason('')
    setRejectError('')
  }

  const handleConfirmReject = async (e) => {
    e.preventDefault()
    if (!rejectTarget?.approval_task) return
    const cleanReason = rejectReason.trim()
    if (!cleanReason) {
      setRejectError('A rejection reason is required.')
      return
    }
    setActingTask(rejectTarget.approval_task)
    setRejectError('')
    try {
      await apiPost('netryx.tenant_api.workflow_center.reject_workflow', {
        task: rejectTarget.approval_task,
        comment: cleanReason,
      })
      notify?.(`Rejected task "${rejectTarget.subject}".`, 'success')
      setRejectTarget(null)
      setRejectReason('')
      query.reload()
    } catch (err) {
      setRejectError(err?.message || 'Unable to reject task.')
    } finally {
      setActingTask('')
    }
  }

  const today = todayIso()
  const editBlockedApproval =
    editingTodo &&
    (editingTodo.approval_status === 'Pending Approval' || editingTodo.approval_status === 'Rejected')
  const willRequireApprovalInModal =
    !isAdmin &&
    !editBlockedApproval &&
    editingTodo?.approval_status !== 'Approved' &&
    (requireApproval || form.request_approval)

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">{meta.crumb}</div>
          <h1>{meta.title}</h1>
          <p className="nx-muted">{meta.subtitle}</p>
        </div>
        <div className="nx-row-actions">
          <button type="button" className="nx-btn" onClick={query.reload}>Refresh</button>
          {isTodo && canCreate ? (
            <button type="button" className="nx-btn nx-btn-primary" onClick={openCreateTodo}>
              <Icon name="plus" size={16} />
              New Task
            </button>
          ) : null}
        </div>
      </div>

      {isTodo && isAdmin ? (
        <div
          className="nx-card"
          style={{
            padding: '12px 16px',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: 12,
            flexWrap: 'wrap',
          }}
        >
          <div>
            <strong style={{ fontSize: 13.5 }}>Task Approval Policy</strong>
            <div className="nx-muted" style={{ fontSize: 12.5 }}>
              When enabled, every new task from Sales, Staff, and custom tenant roles automatically enters Pending Approval. Users can also request approval per task.
            </div>
          </div>
          <label className="nx-checkbox" style={{ margin: 0 }}>
            <input
              type="checkbox"
              disabled={togglingPolicy || query.loading}
              checked={requireApproval}
              onChange={(e) => handleTogglePolicy(e.target.checked)}
            />
            <span>Require approval for all non-admin tasks</span>
          </label>
        </div>
      ) : null}

      {isTodo && !query.loading && !query.error ? (
        <div className="nx-kpi-grid">
          <StatCard label="Pending Approval" value={counts.pending_approval} subtext="Awaiting Tenant Admin review" accent={counts.pending_approval > 0} />
          <StatCard label="Open Tasks" value={counts.open} subtext="Approved & active tasks" />
          <StatCard label="Completed" value={counts.completed} subtext="Closed tasks" />
          <StatCard label="Rejected" value={counts.rejected} subtext="Declined with reason" />
        </div>
      ) : null}

      <div className="nx-card">
        {isTodo ? (
          <div className="nx-toolbar" style={{ flexWrap: 'wrap' }}>
            <div className="nx-search-box nx-flex-1">
              <Icon name="search" size={16} />
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search subject, description, or assignee..."
              />
            </div>
            <button
              type="button"
              className={`nx-btn nx-btn-sm${approvalFilter === 'Pending Approval' ? ' nx-btn-primary' : ''}`}
              onClick={() =>
                setApprovalFilter((prev) => (prev === 'Pending Approval' ? '' : 'Pending Approval'))
              }
            >
              Pending Approval ({counts.pending_approval})
            </button>
            <select
              className="nx-select"
              value={approvalFilter}
              onChange={(e) => setApprovalFilter(e.target.value)}
              aria-label="Filter by approval status"
            >
              <option value="">All approvals</option>
              <option value="Pending Approval">Pending Approval</option>
              <option value="Approved">Approved</option>
              <option value="Rejected">Rejected</option>
              <option value="Not Required">Not Required</option>
            </select>
            <select className="nx-select" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label="Filter by status">
              <option value="">All statuses</option>
              <option value="Open">Open</option>
              <option value="Closed">Completed</option>
              <option value="Cancelled">Cancelled</option>
            </select>
            <select className="nx-select" value={priorityFilter} onChange={(e) => setPriorityFilter(e.target.value)} aria-label="Filter by priority">
              <option value="">All priorities</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </select>
          </div>
        ) : null}

        {query.loading ? (
          <div className="nx-loading-box">Loading {meta.title.toLowerCase()}...</div>
        ) : query.error ? (
          <div className="nx-error-banner">
            <span>{query.error}</span>
            <button type="button" className="nx-btn nx-btn-sm" onClick={query.reload}>Retry</button>
          </div>
        ) : query.data?.available === false ? (
          <EmptyState title={`${meta.title} unavailable`} description="The backing DocType is not installed on this site." />
        ) : rows.length === 0 ? (
          <EmptyState
            title={approvalFilter === 'Pending Approval' ? 'No tasks pending approval' : meta.emptyTitle}
            description={
              approvalFilter === 'Pending Approval'
                ? 'Tasks submitted by Staff with approval requested will appear here.'
                : meta.emptyDesc
            }
            action={
              isTodo && canCreate && !approvalFilter ? (
                <button type="button" className="nx-btn nx-btn-primary" onClick={openCreateTodo}>
                  New Task
                </button>
              ) : null
            }
          />
        ) : isTodo ? (
          <div className="nx-table-wrap">
            <table className="nx-table">
              <thead>
                <tr>
                  <th>Task</th>
                  <th>Assigned To</th>
                  <th>Creator</th>
                  <th>Due / Submitted</th>
                  <th>Priority</th>
                  <th>Approval</th>
                  <th>Status</th>
                  {(canWrite || isAdmin) ? <th className="nx-align-right">Actions</th> : null}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const isPendingAp = r.approval_status === 'Pending Approval'
                  const isRejectedAp = r.approval_status === 'Rejected'
                  const isBlockedAp = isPendingAp || isRejectedAp
                  const isOverdue = !isBlockedAp && r.status === 'Open' && r.date && r.date < today
                  const statusLabel = isPendingAp
                    ? 'Pending Approval'
                    : isRejectedAp
                      ? 'Rejected'
                      : r.status === 'Closed'
                        ? 'Completed'
                        : r.status || 'Open'
                  return (
                    <tr key={r.name}>
                      <td>
                        <button
                          type="button"
                          onClick={() => setDetailTodo(r)}
                          style={{ background: 'transparent', border: 0, padding: 0, textAlign: 'left', cursor: 'pointer', color: 'inherit', width: '100%' }}
                        >
                          <div className="nx-cell-main" style={{ color: 'var(--nx-primary, #4f46e5)' }}>
                            {r.subject || r.name}
                          </div>
                          {r.description ? (
                            <div className="nx-cell-sub" style={{ whiteSpace: 'pre-wrap' }}>{r.description}</div>
                          ) : (
                            <div className="nx-cell-sub">{r.name}</div>
                          )}
                        </button>
                        {isRejectedAp && r.rejection_reason ? (
                          <div className="nx-cell-sub" style={{ color: 'var(--nx-danger, #b91c1c)', marginTop: 2 }}>
                            Rejection reason: {r.rejection_reason}
                          </div>
                        ) : null}
                      </td>
                      <td>
                        <div>{r.allocated_to_name || r.allocated_to || 'Unassigned'}</div>
                        {r.allocated_to && r.allocated_to_name !== r.allocated_to ? (
                          <div className="nx-cell-sub">{r.allocated_to}</div>
                        ) : null}
                      </td>
                      <td>{r.owner_name || r.assigned_by_full_name || r.owner || '—'}</td>
                      <td>
                        <div style={{ color: isOverdue ? 'var(--nx-danger, #b91c1c)' : undefined, fontWeight: isOverdue ? 600 : undefined }}>
                          {r.date || '—'}
                          {isOverdue ? ' (Overdue)' : ''}
                        </div>
                        {r.submitted_on ? (
                          <div className="nx-cell-sub">Submitted: {r.submitted_on.slice(0, 16)}</div>
                        ) : null}
                      </td>
                      <td><StatusBadge status={r.priority || 'Medium'} /></td>
                      <td><StatusBadge status={r.approval_status || 'Not Required'} /></td>
                      <td><StatusBadge status={statusLabel} /></td>
                      {(canWrite || isAdmin) ? (
                        <td className="nx-align-right">
                          <div className="nx-row-actions">
                            <button type="button" className="nx-btn nx-btn-sm" onClick={() => setDetailTodo(r)}>
                              View
                            </button>
                            {isPendingAp && r.can_decide ? (
                              <>
                                <button
                                  type="button"
                                  className="nx-btn nx-btn-sm nx-btn-primary"
                                  disabled={actingTask === r.approval_task}
                                  onClick={() => handleApproveTask(r)}
                                >
                                  Approve
                                </button>
                                <button
                                  type="button"
                                  className="nx-btn nx-btn-sm nx-btn-danger"
                                  disabled={actingTask === r.approval_task}
                                  onClick={() => openRejectModal(r)}
                                >
                                  Reject
                                </button>
                              </>
                            ) : null}
                            {canWrite ? (
                              <button type="button" className="nx-btn nx-btn-sm" onClick={() => openEditTodo(r)}>
                                Edit
                              </button>
                            ) : null}
                            {canWrite && !isBlockedAp && r.status === 'Open' ? (
                              <button
                                type="button"
                                className="nx-btn nx-btn-sm nx-btn-primary"
                                onClick={() => handleSetStatus(r, 'Closed')}
                              >
                                Complete
                              </button>
                            ) : null}
                          </div>
                        </td>
                      ) : null}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        ) : module === 'calendar' ? (
          <div className="nx-table-wrap">
            <table className="nx-table">
              <thead>
                <tr><th>Subject</th><th>Starts</th><th>Ends</th><th>Visibility</th><th>Status</th></tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.name}>
                    <td><strong>{r.subject || r.name}</strong></td>
                    <td>{r.starts_on ? r.starts_on.slice(0, 16) : '—'}</td>
                    <td>{r.ends_on ? r.ends_on.slice(0, 16) : '—'}</td>
                    <td>{r.event_type || 'Private'}</td>
                    <td><StatusBadge status={r.status || 'Open'} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="nx-table-wrap">
            <table className="nx-table">
              <thead>
                <tr><th>File Name</th><th>Size</th><th>Visibility</th><th>Uploaded</th><th>Link</th></tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.name}>
                    <td><strong>{r.file_name || r.name}</strong></td>
                    <td>{formatBytes(r.file_size)}</td>
                    <td>{r.is_private ? 'Private' : 'Public'}</td>
                    <td>{r.creation ? r.creation.slice(0, 10) : '—'}</td>
                    <td>
                      {r.file_url ? (
                        <a href={r.file_url} target="_blank" rel="noreferrer" className="nx-link">
                          Open
                        </a>
                      ) : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {isTodo ? (
        <>
          <Modal
            open={Boolean(detailTodo)}
            onClose={() => setDetailTodo(null)}
            title={detailTodo ? detailTodo.subject || detailTodo.name : 'Task Details'}
            subtitle={detailTodo ? `Task ID: ${detailTodo.name}` : ''}
          >
            {detailTodo ? (() => {
              const dPending = detailTodo.approval_status === 'Pending Approval'
              const dRejected = detailTodo.approval_status === 'Rejected'
              const dBlocked = dPending || dRejected
              const dOverdue = !dBlocked && detailTodo.status === 'Open' && detailTodo.date && detailTodo.date < today
              const dStatusLabel = dPending
                ? 'Pending Approval'
                : dRejected
                  ? 'Rejected'
                  : detailTodo.status === 'Closed'
                    ? 'Completed'
                    : detailTodo.status || 'Open'
              return (
                <div className="nx-form">
                  <div className="nx-row-actions" style={{ flexWrap: 'wrap', gap: 8 }}>
                    <StatusBadge status={dStatusLabel} />
                    <StatusBadge status={detailTodo.priority || 'Medium'} />
                    <StatusBadge status={detailTodo.approval_status || 'Not Required'} />
                    {dOverdue ? <span className="nx-badge nx-badge-danger">Overdue</span> : null}
                  </div>
                  <div className="nx-field">
                    <span>Description</span>
                    <div className="nx-info-box" style={{ whiteSpace: 'pre-wrap' }}>
                      {detailTodo.description || 'No description provided.'}
                    </div>
                  </div>
                  <div className="nx-form-grid">
                    <div className="nx-field">
                      <span>Created By</span>
                      <div><strong>{detailTodo.owner_name || detailTodo.owner || '—'}</strong></div>
                      {detailTodo.owner ? <small className="nx-muted">{detailTodo.owner}</small> : null}
                    </div>
                    <div className="nx-field">
                      <span>Assigned To</span>
                      <div><strong>{detailTodo.allocated_to_name || detailTodo.allocated_to || 'Unassigned'}</strong></div>
                      {detailTodo.allocated_to ? <small className="nx-muted">{detailTodo.allocated_to}</small> : null}
                    </div>
                    <div className="nx-field">
                      <span>Due Date</span>
                      <div style={{ color: dOverdue ? 'var(--nx-danger, #b91c1c)' : undefined, fontWeight: dOverdue ? 600 : undefined }}>
                        {detailTodo.date || 'No due date'}
                      </div>
                    </div>
                    <div className="nx-field">
                      <span>Submitted / Created</span>
                      <div>{(detailTodo.submitted_on || detailTodo.creation || '').slice(0, 16) || '—'}</div>
                    </div>
                  </div>
                  {dRejected && detailTodo.rejection_reason ? (
                    <div className="nx-error-banner">
                      Rejection reason: {detailTodo.rejection_reason}
                    </div>
                  ) : null}
                  <div className="nx-modal-foot" style={{ justifyContent: 'space-between', flexWrap: 'wrap' }}>
                    <div className="nx-row-actions">
                      {dPending && detailTodo.can_decide ? (
                        <>
                          <button
                            type="button"
                            className="nx-btn nx-btn-primary"
                            disabled={actingTask === detailTodo.approval_task}
                            onClick={async () => {
                              await handleApproveTask(detailTodo)
                              setDetailTodo(null)
                            }}
                          >
                            Approve
                          </button>
                          <button
                            type="button"
                            className="nx-btn nx-btn-danger"
                            disabled={actingTask === detailTodo.approval_task}
                            onClick={() => {
                              const t = detailTodo
                              setDetailTodo(null)
                              openRejectModal(t)
                            }}
                          >
                            Reject
                          </button>
                        </>
                      ) : null}
                      {canWrite ? (
                        <button
                          type="button"
                          className="nx-btn"
                          onClick={() => {
                            const t = detailTodo
                            setDetailTodo(null)
                            openEditTodo(t)
                          }}
                        >
                          Edit
                        </button>
                      ) : null}
                      {canWrite && !dBlocked && detailTodo.status === 'Open' ? (
                        <button
                          type="button"
                          className="nx-btn nx-btn-primary"
                          onClick={async () => {
                            await handleSetStatus(detailTodo, 'Closed')
                            setDetailTodo(null)
                          }}
                        >
                          Complete Task
                        </button>
                      ) : null}
                    </div>
                    <button type="button" className="nx-btn" onClick={() => setDetailTodo(null)}>Close</button>
                  </div>
                </div>
              )
            })() : null}
          </Modal>

          <Modal
            open={modalOpen}
            onClose={() => setModalOpen(false)}
            title={editingTodo ? `Edit Task: ${editingTodo.subject}` : 'New To Do Task'}
          >
            <form onSubmit={handleSaveTodo} className="nx-form">
              {formError ? <div className="nx-error-banner">{formError}</div> : null}
              {!isAdmin && !editBlockedApproval && editingTodo?.approval_status !== 'Approved' ? (
                <label className="nx-checkbox">
                  <input
                    type="checkbox"
                    disabled={requireApproval}
                    checked={Boolean(requireApproval || form.request_approval)}
                    onChange={(e) => setForm({ ...form, request_approval: e.target.checked })}
                  />
                  <span>
                    {requireApproval
                      ? 'Tenant Admin approval required (policy enabled)'
                      : 'Request Tenant Admin approval before activating this task'}
                  </span>
                </label>
              ) : null}
              {willRequireApprovalInModal ? (
                <div className="nx-info-box" style={{ fontSize: 12.5 }}>
                  This task will enter <strong>Pending Approval</strong> and cannot be marked completed until approved by Tenant Admin.
                </div>
              ) : null}
              <label className="nx-field">
                <span>Subject *</span>
                <input
                  type="text"
                  required
                  maxLength={200}
                  value={form.subject}
                  onChange={(e) => setForm({ ...form, subject: e.target.value })}
                  placeholder="Brief task title"
                />
              </label>
              <label className="nx-field">
                <span>Description</span>
                <textarea
                  rows={4}
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  placeholder="Optional task details"
                />
              </label>
              <div className="nx-form-grid">
                <label className="nx-field">
                  <span>Due Date</span>
                  <input
                    type="date"
                    value={form.date}
                    onChange={(e) => setForm({ ...form, date: e.target.value })}
                  />
                </label>
                <label className="nx-field">
                  <span>Priority</span>
                  <select value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}>
                    <option value="High">High</option>
                    <option value="Medium">Medium</option>
                    <option value="Low">Low</option>
                  </select>
                </label>
                <label className="nx-field">
                  <span>Status</span>
                  <select
                    value={willRequireApprovalInModal ? 'Open' : form.status}
                    disabled={willRequireApprovalInModal || editBlockedApproval}
                    onChange={(e) => setForm({ ...form, status: e.target.value })}
                  >
                    <option value="Open">{willRequireApprovalInModal ? 'Pending Approval' : 'Open'}</option>
                    <option value="Closed">Completed</option>
                    <option value="Cancelled">Cancelled</option>
                  </select>
                </label>
                <label className="nx-field">
                  <span>Assign To</span>
                  <select
                    value={form.allocated_to}
                    disabled={assignableUsers.length <= 1}
                    onChange={(e) => setForm({ ...form, allocated_to: e.target.value })}
                  >
                    {assignableUsers.map((u) => (
                      <option key={u.name} value={u.name}>
                        {u.full_name} ({u.email})
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <div className="nx-modal-foot">
                <button type="button" className="nx-btn" onClick={() => setModalOpen(false)}>Cancel</button>
                <button type="submit" className="nx-btn nx-btn-primary" disabled={saving}>
                  {saving
                    ? 'Saving...'
                    : willRequireApprovalInModal && !editingTodo
                      ? 'Submit for Approval'
                      : editingTodo
                        ? 'Save Changes'
                        : 'Create Task'}
                </button>
              </div>
            </form>
          </Modal>

          <Modal
            open={Boolean(rejectTarget)}
            onClose={() => setRejectTarget(null)}
            title={rejectTarget ? `Reject Task: ${rejectTarget.subject}` : 'Reject Task'}
            subtitle="Provide a reason. The Staff creator will be notified."
          >
            <form onSubmit={handleConfirmReject} className="nx-form">
              {rejectError ? <div className="nx-error-banner">{rejectError}</div> : null}
              <label className="nx-field">
                <span>Rejection Reason *</span>
                <textarea
                  rows={3}
                  required
                  value={rejectReason}
                  onChange={(e) => setRejectReason(e.target.value)}
                  placeholder="Explain why this task is rejected"
                />
              </label>
              <div className="nx-modal-foot">
                <button type="button" className="nx-btn" onClick={() => setRejectTarget(null)}>Cancel</button>
                <button type="submit" className="nx-btn nx-btn-danger" disabled={Boolean(actingTask)}>
                  {actingTask ? 'Rejecting...' : 'Confirm Reject'}
                </button>
              </div>
            </form>
          </Modal>
        </>
      ) : null}
    </div>
  )
}
