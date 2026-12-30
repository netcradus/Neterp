import { useEffect, useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { ProgressBar } from '../../components/ProgressBar'
import { StatCard } from '../../components/StatCard'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet } from '../../services/api'

function formatEventDateTime(ev) {
  if (!ev?.starts_on) return '—'
  if (ev.all_day) return `${String(ev.starts_on).slice(0, 10)} · All day`
  const start = String(ev.starts_on).slice(0, 16).replace('T', ' ')
  const end = ev.ends_on ? String(ev.ends_on).slice(0, 16).replace('T', ' ') : ''
  if (end && end.slice(0, 10) === start.slice(0, 10)) return `${start} – ${end.slice(11, 16)}`
  return end ? `${start} → ${end}` : start
}

function DashboardEventsSection({ eventsData, onNavigate }) {
  const [activeTab, setActiveTab] = useState('upcoming')
  const todayEvents = eventsData?.today_events || []
  const upcomingEvents = eventsData?.upcoming_events || []
  const pendingInvitations = eventsData?.pending_invitations || []
  const recentEvents = eventsData?.recent_events || []

  if (eventsData && eventsData.available === false) return null

  const tabs = [
    { id: 'today', label: "Today's Events", count: todayEvents.length, items: todayEvents },
    { id: 'upcoming', label: 'Upcoming Events', count: upcomingEvents.length, items: upcomingEvents },
    { id: 'pending', label: 'Pending Invitations', count: pendingInvitations.length, items: pendingInvitations },
    { id: 'recent', label: 'Recently Created', count: recentEvents.length, items: recentEvents },
  ]
  const current = tabs.find((t) => t.id === activeTab) || tabs[1]
  const canOpenCalendar = Boolean(eventsData?.can_open_calendar)

  return (
    <section className="nx-card">
      <div className="nx-card-head" style={{ flexWrap: 'wrap', gap: 10 }}>
        <div>
          <h2>Calendar &amp; Events</h2>
          <p className="nx-muted">Invited meetings, today&apos;s schedule, and recently created tenant events</p>
        </div>
        {canOpenCalendar ? (
          <button type="button" className="nx-btn nx-btn-sm" onClick={() => onNavigate('calendar')}>
            Open Calendar
          </button>
        ) : null}
      </div>

      <div className="nx-row-actions" style={{ flexWrap: 'wrap', marginBottom: 12 }}>
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            className={`nx-btn nx-btn-sm${activeTab === tab.id ? ' nx-btn-primary' : ''}`}
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label} ({tab.count})
          </button>
        ))}
      </div>

      {current.items.length === 0 ? (
        <EmptyState
          title={`No ${current.label.toLowerCase()}`}
          description="Events you create or are invited to will appear here automatically."
        />
      ) : (
        <div className="nx-event-card-grid">
          {current.items.map((ev) => (
            <button
              key={ev.name}
              type="button"
              className="nx-event-mini-card"
              onClick={() => canOpenCalendar && onNavigate(`calendar/${ev.name}`)}
              disabled={!canOpenCalendar}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                <strong style={{ textAlign: 'left', fontSize: 13.5 }}>{ev.subject}</strong>
                <StatusBadge status={ev.status || 'Open'} />
              </div>
              <div className="nx-cell-sub">{formatEventDateTime(ev)}</div>
              <div className="nx-cell-sub">
                {ev.event_category || 'Event'} · {ev.event_type || 'Public'} · By {ev.owner_name || ev.owner}
              </div>
              {ev.location ? (
                <div className="nx-cell-sub">
                  Location: {ev.location}
                </div>
              ) : null}
              <div className="nx-cell-sub">
                {ev.participants?.length
                  ? `Participants (${ev.participants.length}): ${ev.participants.map((p) => p.full_name || p.email).slice(0, 3).join(', ')}${ev.participants.length > 3 ? '…' : ''}`
                  : 'No participants listed'}
              </div>
            </button>
          ))}
        </div>
      )}
    </section>
  )
}

function DashboardTasksSection({ tasksData, onNavigate }) {
  const [activeTab, setActiveTab] = useState('open')
  const openTasks = tasksData?.open_tasks || []
  const dueTodayTasks = tasksData?.due_today_tasks || []
  const overdueTasks = tasksData?.overdue_tasks || []
  const recentTasks = tasksData?.recent_assigned_tasks || []

  if (tasksData && tasksData.available === false) return null

  const tabs = [
    { id: 'open', label: 'Open Tasks', count: openTasks.length, items: openTasks },
    { id: 'today', label: 'Due Today', count: dueTodayTasks.length, items: dueTodayTasks },
    { id: 'overdue', label: 'Overdue', count: overdueTasks.length, items: overdueTasks },
    { id: 'recent', label: 'Recently Assigned', count: recentTasks.length, items: recentTasks },
  ]
  const current = tabs.find((t) => t.id === activeTab) || tabs[0]
  const canOpenTodo = Boolean(tasksData?.can_open_todo)

  return (
    <section className="nx-card">
      <div className="nx-card-head" style={{ flexWrap: 'wrap', gap: 10 }}>
        <div>
          <h2>Tasks &amp; To Do</h2>
          <p className="nx-muted">Assigned tasks, deadlines, and recent updates</p>
        </div>
        {canOpenTodo ? (
          <button type="button" className="nx-btn nx-btn-sm" onClick={() => onNavigate('todo')}>
            Open To Do
          </button>
        ) : null}
      </div>

      <div className="nx-row-actions" style={{ flexWrap: 'wrap', marginBottom: 12 }}>
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            className={`nx-btn nx-btn-sm${activeTab === tab.id ? ' nx-btn-primary' : ''}`}
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label} ({tab.count})
          </button>
        ))}
      </div>

      {current.items.length === 0 ? (
        <EmptyState
          title={`No ${current.label.toLowerCase()}`}
          description="Tasks assigned to you will appear here automatically."
        />
      ) : (
        <div className="nx-event-card-grid">
          {current.items.map((task) => {
            const st = task.approval_status === 'Pending Approval'
              ? 'Pending Approval'
              : task.approval_status === 'Rejected'
                ? 'Rejected'
                : task.status === 'Closed'
                  ? 'Completed'
                  : task.status || 'Open'
            return (
              <button
                key={task.name}
                type="button"
                className="nx-event-mini-card"
                onClick={() => canOpenTodo && onNavigate(`todo/${task.name}`)}
                disabled={!canOpenTodo}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                  <strong style={{ textAlign: 'left', fontSize: 13.5 }}>{task.subject}</strong>
                  <StatusBadge status={st} />
                </div>
                {task.description ? (
                  <div className="nx-cell-sub" style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {task.description}
                  </div>
                ) : null}
                <div className="nx-cell-sub">
                  Priority: {task.priority || 'Medium'} · Due: {task.date || 'No deadline'}
                </div>
                <div className="nx-cell-sub">
                  From {task.owner_name || task.owner} → {task.allocated_to_name || task.allocated_to || 'Unassigned'}
                </div>
              </button>
            )
          })}
        </div>
      )}
    </section>
  )
}

export function DashboardPage({ onNavigate }) {
  const { data, loading, error, reload } = useAsyncData(
    () => apiGet('netryx.tenant_api.dashboard.get_dashboard_overview'),
    [],
  )

  useEffect(() => {
    const onFocus = () => {
      if (document.visibilityState === 'visible') reload()
    }
    const timer = setInterval(onFocus, 30000)
    window.addEventListener('focus', onFocus)
    document.addEventListener('visibilitychange', onFocus)
    return () => {
      clearInterval(timer)
      window.removeEventListener('focus', onFocus)
      document.removeEventListener('visibilitychange', onFocus)
    }
  }, [reload])

  if (loading) {
    return (
      <div className="nx-page">
        <div className="nx-loading-grid">
          <div className="nx-skeleton nx-skeleton-card" />
          <div className="nx-skeleton nx-skeleton-card" />
          <div className="nx-skeleton nx-skeleton-card" />
          <div className="nx-skeleton nx-skeleton-card" />
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="nx-page">
        <div className="nx-error-banner">
          <span>{error}</span>
          <button type="button" className="nx-btn" onClick={reload}>
            Retry
          </button>
        </div>
      </div>
    )
  }

  const kpis = data?.kpis || {}
  const sub = data?.subscription || {}
  const stats = data?.usage_stats || {}
  const activity = data?.recent_activity || []
  const notifications = data?.notifications || []
  const adoption = stats.module_adoption || []

  if (data?.staff_mode) {
    const modToRoute = {
      Dashboard: 'overview',
      'To Do': 'todo',
      Calendar: 'calendar',
      Event: 'calendar',
      Files: 'files',
      'Workflow & Approvals': 'workflows',
      Reports: 'reports',
      Masters: 'masters',
      Inventory: 'inventory',
      Purchasing: 'orders',
      Sales: 'sales',
    }
    const assigned = Array.isArray(data.assigned_modules) ? data.assigned_modules : []
    return (
      <div className="nx-page">
        <div className="nx-page-head">
          <div>
            <div className="nx-crumb">Staff Workspace / Overview</div>
            <h1>Welcome Back</h1>
            <p className="nx-muted">
              Your live workspace summary and authorized modules for{' '}
              <strong>{data?.branding?.business_name || 'your organization'}</strong>.
            </p>
          </div>
          <div className="nx-head-actions">
            <button type="button" className="nx-btn" onClick={reload}>Refresh</button>
            <button type="button" className="nx-btn nx-btn-primary" onClick={() => onNavigate('account')}>
              My Account
            </button>
          </div>
        </div>

        <div className="nx-kpi-grid">
          <StatCard label="Assigned Modules" value={kpis.assigned_modules_count ?? assigned.length} subtext="Granted by Tenant Admin" accent />
          <StatCard label="Open To Dos" value={kpis.pending_todos ?? 0} subtext="Assigned to your account" />
          <StatCard label="Upcoming Events" value={kpis.upcoming_events_count ?? 0} subtext="Today & upcoming invitations" />
          <StatCard label="Pending Approvals" value={kpis.pending_approvals ?? 0} subtext="Open workflow tasks" />
        </div>

        <DashboardEventsSection eventsData={data?.events} onNavigate={onNavigate} />
        <DashboardTasksSection tasksData={data?.tasks} onNavigate={onNavigate} />

        <div className="nx-two-col">
          <section className="nx-card">
            <div className="nx-card-head">
              <div>
                <h2>Authorized Modules</h2>
                <p className="nx-muted">Only modules assigned to your account and enabled in the tenant plan appear here.</p>
              </div>
            </div>
            {assigned.length === 0 ? (
              <EmptyState title="No modules assigned yet" description="Contact your Tenant Admin to request module permissions." />
            ) : (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
                {assigned.map((mod) => {
                  const route = modToRoute[mod]
                  return route ? (
                    <button key={mod} type="button" className="nx-btn" onClick={() => onNavigate(route)}>
                      {mod}
                    </button>
                  ) : (
                    <span key={mod} className="nx-badge nx-badge-neutral">{mod} (Not available in UI)</span>
                  )
                })}
              </div>
            )}
          </section>

          <section className="nx-card">
            <div className="nx-card-head">
              <div>
                <h2>Recent Notifications</h2>
                <p className="nx-muted">Event invitations, task decisions, and updates</p>
              </div>
              <button type="button" className="nx-btn nx-btn-sm" onClick={() => onNavigate('notifications')}>
                View all
              </button>
            </div>
            {notifications.length === 0 ? (
              <EmptyState title="No notifications" description="You're all caught up." />
            ) : (
              <ul className="nx-list">
                {notifications.map((item) => (
                  <li key={item.id} className="nx-list-item">
                    <div>
                      <div className="nx-list-title" style={{ opacity: item.read ? 0.72 : 1 }}>{item.title}</div>
                      <small className="nx-muted">{item.timestamp}</small>
                    </div>
                    {item.link ? (
                      <button type="button" className="nx-btn nx-btn-sm" onClick={() => onNavigate(item.link)}>
                        Open
                      </button>
                    ) : (
                      <StatusBadge status={item.type || 'Info'} />
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>
    )
  }

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">Tenant Admin / Overview</div>
          <h1>Dashboard Overview</h1>
          <p className="nx-muted">
            Monitor users, subscription quotas, approvals, and workspace activity for{' '}
            <strong>{data?.branding?.business_name || 'your organization'}</strong>.
          </p>
        </div>
        <div className="nx-head-actions">
          <button type="button" className="nx-btn" onClick={reload}>
            Refresh
          </button>
          <button type="button" className="nx-btn" onClick={() => onNavigate('workflows')}>
            Workflow Center
          </button>
          <button
            type="button"
            className="nx-btn nx-btn-primary"
            onClick={() => onNavigate('users')}
          >
            <Icon name="plus" size={16} />
            Manage Users
          </button>
        </div>
      </div>

      <div className="nx-kpi-grid">
        <StatCard
          label="Total Users"
          value={kpis.total_users ?? 0}
          subtext={`${stats.active_ratio_pct ?? 0}% active rate`}
          icon={<Icon name="users" size={18} />}
        />
        <StatCard
          label="Active Users"
          value={kpis.active_users ?? 0}
          subtext={
            sub.user_limit ? `of ${sub.user_limit} plan limit` : 'Enabled workspace accounts'
          }
          accent
        />
        <StatCard
          label="Inactive Users"
          value={kpis.inactive_users ?? 0}
          subtext="Disabled or suspended accounts"
        />
        <StatCard
          label="Subscription Plan"
          value={sub.plan || 'Standard'}
          subtext={sub.expiry_date ? `Renews ${sub.expiry_date}` : `Status: ${sub.status || 'Active'}`}
          icon={<Icon name="subscription" size={18} />}
        />
      </div>

      <div className="nx-two-col">
        <section className="nx-card">
          <div className="nx-card-head">
            <div>
              <h2>Plan Usage &amp; Quotas</h2>
              <p className="nx-muted">Live consumption against your central entitlement</p>
            </div>
            <StatusBadge status={sub.status || 'Not Configured'} />
          </div>

          <div className="nx-stack">
            <ProgressBar
              label="Active User Seats"
              valueLabel={
                sub.user_limit ? `${sub.user_used} / ${sub.user_limit}` : `${sub.user_used} (Unlimited)`
              }
              percent={sub.user_usage_pct || 0}
            />
            <ProgressBar
              label="Storage Used"
              valueLabel={
                sub.storage_limit_gb
                  ? `${Number(sub.storage_used_gb || 0).toFixed(2)} / ${sub.storage_limit_gb} GB`
                  : `${Number(sub.storage_used_gb || 0).toFixed(2)} GB`
              }
              percent={sub.storage_usage_pct || 0}
            />
          </div>

          <div className="nx-inline-stats">
            <div>
              <small>Active Workflows</small>
              <strong>{kpis.active_workflows ?? 0}</strong>
            </div>
            <div>
              <small>Pending Work</small>
              <strong>{(kpis.pending_approvals ?? 0) + (kpis.pending_todos ?? 0)}</strong>
              {kpis.overdue_approvals > 0 ? (
                <div className="nx-muted" style={{ fontSize: 11 }}>{kpis.overdue_approvals} overdue</div>
              ) : null}
            </div>
            <div>
              <small>{kpis.employee_module_installed ? 'Active Employees' : 'Entitled Modules'}</small>
              <strong>
                {kpis.employee_module_installed
                  ? (kpis.total_employees ?? 0)
                  : (sub.included_modules || []).length}
              </strong>
            </div>
          </div>
        </section>

        <section className="nx-card">
          <div className="nx-card-head">
            <div>
              <h2>Important Notifications</h2>
              <p className="nx-muted">Quota alerts, pending approvals, and system notices</p>
            </div>
            <button type="button" className="nx-btn nx-btn-sm" onClick={() => onNavigate('notifications')}>
              View all
            </button>
          </div>

          {notifications.length === 0 ? (
            <EmptyState
              title="All clear"
              description="No quota warnings or pending alerts right now."
            />
          ) : (
            <ul className="nx-list">
              {notifications.map((item) => (
                <li key={item.id} className="nx-list-item">
                  <div>
                    <div className="nx-list-title">{item.title}</div>
                    <small className="nx-muted">{item.timestamp}</small>
                  </div>
                  <StatusBadge status={item.type || 'Info'} />
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <DashboardEventsSection eventsData={data?.events} onNavigate={onNavigate} />
      <DashboardTasksSection tasksData={data?.tasks} onNavigate={onNavigate} />

      <div className="nx-two-col">
        <section className="nx-card">
          <div className="nx-card-head">
            <div>
              <h2>Usage Statistics</h2>
              <p className="nx-muted">Users enabled per workspace module</p>
            </div>
          </div>

          {adoption.length === 0 ? (
            <EmptyState
              title="No module assignments yet"
              description="Assign modules to users in User Management to see adoption metrics."
            />
          ) : (
            <div className="nx-stack">
              {adoption.map((row) => {
                const maxUsers = Math.max(1, kpis.total_users || 1)
                return (
                  <ProgressBar
                    key={row.module}
                    label={row.module}
                    valueLabel={`${row.users} user${row.users === 1 ? '' : 's'}`}
                    percent={Math.round((row.users / maxUsers) * 100)}
                  />
                )
              })}
            </div>
          )}
        </section>

        <section className="nx-card">
          <div className="nx-card-head">
            <div>
              <h2>Recent Activity</h2>
              <p className="nx-muted">Latest tenant account and configuration events</p>
            </div>
            <button type="button" className="nx-btn nx-btn-sm" onClick={() => onNavigate('reports')}>
              Audit Log
            </button>
          </div>

          {activity.length === 0 ? (
            <EmptyState
              title="No recent activity recorded"
              description="User logins, updates, and workflow changes will appear here."
            />
          ) : (
            <ul className="nx-list">
              {activity.map((item) => (
                <li key={item.id} className="nx-list-item">
                  <div>
                    <div className="nx-list-title">{item.title}</div>
                    <small className="nx-muted">
                      {item.actor} • {item.timestamp}
                    </small>
                  </div>
                  <StatusBadge status={item.category || 'Activity'} />
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  )
}
