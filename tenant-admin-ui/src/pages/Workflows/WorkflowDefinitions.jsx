import { useEffect, useState } from 'react'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { Pagination } from '../../components/Pagination'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { formatDate, workflowApi } from './workflowApi'

const PAGE_LENGTH = 15

const CONFIRMS = {
  activate: {
    title: 'Activate workflow',
    message: 'New documents matching this workflow will require approval from now on.',
    confirmLabel: 'Activate',
    call: (wf) => workflowApi.activate(wf.name),
    toast: (wf) => `"${wf.workflow_name}" is now active.`,
  },
  deactivate: {
    title: 'Deactivate workflow',
    message:
      'New documents will no longer require this approval. Requests already in progress continue with their recorded stages.',
    confirmLabel: 'Deactivate',
    danger: true,
    call: (wf) => workflowApi.deactivate(wf.name),
    toast: (wf) => `"${wf.workflow_name}" deactivated.`,
  },
  duplicate: {
    title: 'Duplicate workflow',
    message: 'A copy is created as a draft so you can adjust it before activating.',
    confirmLabel: 'Duplicate',
    call: (wf) => workflowApi.duplicate(wf.name),
    toast: (wf) => `Draft copy of "${wf.workflow_name}" created.`,
  },
  delete: {
    title: 'Delete draft workflow',
    message: 'This draft will be permanently removed. This cannot be undone.',
    confirmLabel: 'Delete Draft',
    danger: true,
    call: (wf) => workflowApi.remove(wf.name),
    toast: (wf) => `Draft "${wf.workflow_name}" deleted.`,
  },
}

export function WorkflowDefinitions({ notify, onOpenBuilder, refreshKey, onChanged }) {
  const [search, setSearch] = useState('')
  const [debounced, setDebounced] = useState('')
  const [status, setStatus] = useState('')
  const [moduleFilter, setModuleFilter] = useState('')
  const [docType, setDocType] = useState('')
  const [page, setPage] = useState(1)
  const [confirm, setConfirm] = useState(null)

  useEffect(() => {
    const t = setTimeout(() => {
      setDebounced(search)
      setPage(1)
    }, 300)
    return () => clearTimeout(t)
  }, [search])

  const { data: options } = useAsyncData(() => workflowApi.options(), [])
  const { data, loading, error, reload } = useAsyncData(
    () =>
      workflowApi.definitions({
        search: debounced,
        status,
        module: moduleFilter,
        document_type: docType,
        page,
        page_length: PAGE_LENGTH,
      }),
    [debounced, status, moduleFilter, docType, page, refreshKey],
  )

  const rows = data?.rows || []
  const cfg = confirm ? CONFIRMS[confirm.kind] : null

  const runConfirm = async () => {
    await cfg.call(confirm.wf)
    notify(cfg.toast(confirm.wf), 'success')
    reload()
    onChanged?.()
  }

  const filterSelect = (value, onChange, label, items) => (
    <select
      className="nx-select"
      value={value}
      onChange={(e) => {
        onChange(e.target.value)
        setPage(1)
      }}
      aria-label={label}
    >
      <option value="">{label}</option>
      {items.map((i) => (
        <option key={i} value={i}>
          {i}
        </option>
      ))}
    </select>
  )

  return (
    <section className="nx-card">
      <div className="nx-card-head">
        <div>
          <h2>Workflow Definitions</h2>
          <p className="nx-muted">Approval workflows configured for this tenant</p>
        </div>
        <button type="button" className="nx-btn nx-btn-primary" onClick={() => onOpenBuilder(null)}>
          <Icon name="plus" size={16} /> Create Workflow
        </button>
      </div>

      <div className="nx-toolbar">
        <div className="nx-search-box nx-flex-1">
          <Icon name="search" size={16} />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search workflow, document type, description…"
          />
        </div>
        {filterSelect(status, setStatus, 'All statuses', ['Active', 'Draft', 'Inactive'])}
        {filterSelect(moduleFilter, setModuleFilter, 'All modules', options?.modules || [])}
        {filterSelect(docType, setDocType, 'All document types', (options?.document_types || []).map((d) => d.name))}
      </div>

      {loading && !data ? (
        <div className="nx-loading-box">Loading workflows…</div>
      ) : error ? (
        <div className="nx-error-banner">
          <span>{error}</span>
          <button type="button" className="nx-btn" onClick={reload}>
            Retry
          </button>
        </div>
      ) : rows.length === 0 ? (
        <EmptyState
          title={debounced || status || moduleFilter || docType ? 'No workflows match these filters' : 'No workflows yet'}
          description="Create a workflow to require approval before documents proceed."
          action={
            <button type="button" className="nx-btn nx-btn-primary" onClick={() => onOpenBuilder(null)}>
              Create Workflow
            </button>
          }
        />
      ) : (
        <>
          <div className="nx-table-wrap">
            <table className="nx-table nx-wf-table">
              <thead>
                <tr>
                  <th>Workflow Name</th>
                  <th>Module</th>
                  <th>Document Type</th>
                  <th>Trigger</th>
                  <th>Approval Stages</th>
                  <th>Assigned Approvers</th>
                  <th>Status</th>
                  <th>Created</th>
                  <th className="nx-align-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((wf) => (
                  <tr key={wf.name}>
                    <td>
                      <button type="button" className="nx-link-btn" onClick={() => onOpenBuilder(wf.name, true)}>
                        {wf.workflow_name}
                      </button>
                      <div className="nx-cell-sub">
                        {wf.name}
                        {wf.pending_requests ? ` · ${wf.pending_requests} pending` : ''}
                      </div>
                    </td>
                    <td>{wf.module}</td>
                    <td>{wf.document_type}</td>
                    <td>
                      {wf.trigger_event}
                      {wf.watch_field ? <div className="nx-cell-sub">{wf.watch_field}</div> : null}
                    </td>
                    <td>{wf.stage_source === 'Approval Matrix' ? 'Approval Matrix' : wf.stage_count}</td>
                    <td className="nx-wf-approvers">
                      {wf.stage_source === 'Approval Matrix'
                        ? 'By threshold'
                        : wf.approvers.length
                          ? wf.approvers.join(' → ')
                          : '—'}
                    </td>
                    <td>
                      <StatusBadge status={wf.status} />
                    </td>
                    <td>{formatDate(wf.creation)}</td>
                    <td className="nx-align-right">
                      <div className="nx-row-actions nx-wf-row-actions">
                        <button type="button" className="nx-btn nx-btn-sm" onClick={() => onOpenBuilder(wf.name, true)}>
                          View
                        </button>
                        <button type="button" className="nx-btn nx-btn-sm" onClick={() => onOpenBuilder(wf.name)}>
                          Edit
                        </button>
                        <button type="button" className="nx-btn nx-btn-sm" onClick={() => setConfirm({ kind: 'duplicate', wf })}>
                          Duplicate
                        </button>
                        {wf.status === 'Active' ? (
                          <button type="button" className="nx-btn nx-btn-sm nx-btn-danger" onClick={() => setConfirm({ kind: 'deactivate', wf })}>
                            Deactivate
                          </button>
                        ) : (
                          <button type="button" className="nx-btn nx-btn-sm nx-btn-primary" onClick={() => setConfirm({ kind: 'activate', wf })}>
                            Activate
                          </button>
                        )}
                        {wf.status === 'Draft' ? (
                          <button type="button" className="nx-btn nx-btn-sm nx-btn-danger" onClick={() => setConfirm({ kind: 'delete', wf })}>
                            Delete
                          </button>
                        ) : null}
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

      <ConfirmDialog
        open={Boolean(cfg)}
        title={cfg?.title}
        message={cfg ? `${confirm.wf.workflow_name}: ${cfg.message}` : ''}
        confirmLabel={cfg?.confirmLabel}
        danger={cfg?.danger}
        onConfirm={runConfirm}
        onClose={() => setConfirm(null)}
      />
    </section>
  )
}
