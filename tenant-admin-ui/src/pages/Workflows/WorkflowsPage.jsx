import { useCallback, useEffect, useState } from 'react'
import { ApprovalDetail } from './ApprovalDetail'
import { ApprovalMatrix } from './ApprovalMatrix'
import { Escalations } from './Escalations'
import { MyTasks } from './MyTasks'
import { PendingApprovals } from './PendingApprovals'
import { WorkflowBuilder } from './WorkflowBuilder'
import { WorkflowDashboard } from './WorkflowDashboard'
import { WorkflowDefinitions } from './WorkflowDefinitions'
import { WorkflowHistory } from './WorkflowHistory'
import './workflows.css'

const ADMIN_TABS = [
  { id: 'dashboard', label: 'Dashboard' },
  { id: 'definitions', label: 'Workflow Definitions' },
  { id: 'matrix', label: 'Approval Matrix' },
  { id: 'pending', label: 'Pending Approvals' },
  { id: 'my-tasks', label: 'My Tasks' },
  { id: 'history', label: 'History' },
  { id: 'escalations', label: 'Escalations' },
]
const STAFF_TABS = [
  { id: 'my-tasks', label: 'My Tasks' },
  { id: 'pending', label: 'Pending Approvals' },
]

function readTab(tabs) {
  const sub = window.location.hash.replace(/^#/, '').split('/')[1] || ''
  return tabs.some((t) => t.id === sub) ? sub : tabs[0].id
}

export function WorkflowsPage({ notify, staffMode = false, currentUser }) {
  const tabs = staffMode ? STAFF_TABS : ADMIN_TABS
  const [tab, setTab] = useState(() => readTab(tabs))
  const [builder, setBuilder] = useState(null) // { name, readOnly }
  const [detail, setDetail] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    const onHash = () => setTab(readTab(tabs))
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [tabs])

  const goTo = useCallback((id) => {
    setBuilder(null)
    window.location.hash = `workflows/${id}`
    setTab(id)
  }, [])

  const bump = useCallback(() => setRefreshKey((k) => k + 1), [])
  const openRequest = useCallback((name) => setDetail(name), [])

  const common = { notify, refreshKey, onChanged: bump, onOpenRequest: openRequest }

  return (
    <div className="nx-page nx-wf">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">{staffMode ? 'Workspace / Approvals' : 'Tenant Admin / Workflows'}</div>
          <h1>{staffMode ? 'My Approvals' : 'Workflow Management Center'}</h1>
          <p className="nx-muted">
            {staffMode
              ? 'Review and decide on the approvals assigned to you.'
              : 'Design approval workflows, route by thresholds, and track every decision across the business.'}
          </p>
        </div>
      </div>

      <nav className="nx-wf-tabs" aria-label="Workflow sections">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`nx-wf-tab${tab === t.id && !builder ? ' is-active' : ''}`}
            onClick={() => goTo(t.id)}
          >
            {t.label}
          </button>
        ))}
      </nav>

      {builder ? (
        <WorkflowBuilder
          key={builder.name || 'new'}
          name={builder.name}
          readOnly={builder.readOnly}
          notify={notify}
          onClose={(saved) => {
            setBuilder(null)
            if (saved) bump()
          }}
        />
      ) : (
        <>
          {tab === 'dashboard' && <WorkflowDashboard {...common} onGoTo={goTo} />}
          {tab === 'definitions' && (
            <WorkflowDefinitions {...common} onOpenBuilder={(name, readOnly = false) => setBuilder({ name, readOnly })} />
          )}
          {tab === 'matrix' && <ApprovalMatrix {...common} />}
          {tab === 'pending' && <PendingApprovals {...common} />}
          {tab === 'my-tasks' && <MyTasks {...common} currentUser={currentUser} />}
          {tab === 'history' && <WorkflowHistory {...common} />}
          {tab === 'escalations' && <Escalations {...common} />}
        </>
      )}

      <ApprovalDetail name={detail} notify={notify} onClose={() => setDetail(null)} onChanged={bump} />
    </div>
  )
}
