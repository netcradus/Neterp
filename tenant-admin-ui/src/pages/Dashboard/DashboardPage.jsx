import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { ProgressBar } from '../../components/ProgressBar'
import { StatCard } from '../../components/StatCard'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet } from '../../services/api'

export function DashboardPage({ onNavigate }) {
  const { data, loading, error, reload } = useAsyncData(
    () => apiGet('netryx.tenant_api.dashboard.get_dashboard_overview'),
    [],
  )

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
