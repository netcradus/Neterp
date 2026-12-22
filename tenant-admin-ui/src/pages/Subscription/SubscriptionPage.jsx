import { ProgressBar } from '../../components/ProgressBar'
import { StatCard } from '../../components/StatCard'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet } from '../../services/api'

export function SubscriptionPage() {
  const { data, loading, error, reload } = useAsyncData(
    () => apiGet('netryx.tenant_api.subscription.get_subscription'),
    [],
  )

  if (loading) {
    return (
      <div className="nx-page">
        <div className="nx-loading-box">Loading subscription details...</div>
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

  const usage = data?.usage || {}
  const modules = data?.included_modules || []
  const upgrade = data?.upgrade_info || {}

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">Organization / Subscription</div>
          <h1>Subscription &amp; Usage</h1>
          <p className="nx-muted">
            Read-only view of your assigned plan, resource limits, and renewal schedule.
          </p>
        </div>
        <StatusBadge status={data?.status || 'Not Configured'} />
      </div>

      <div className="nx-kpi-grid">
        <StatCard
          label="Current Plan"
          value={data?.plan || 'Not Assigned'}
          subtext={`Tenant ID: ${data?.tenant_id || '—'}`}
          accent
        />
        <StatCard
          label="Subscription Status"
          value={data?.status || 'Not Configured'}
          subtext={data?.last_synced_at ? `Synced ${data.last_synced_at}` : 'Local site defaults'}
        />
        <StatCard
          label="Active Users"
          value={usage.user_limit ? `${usage.active_users} / ${usage.user_limit}` : usage.active_users ?? 0}
          subtext={`${usage.total_users ?? 0} total accounts`}
        />
        <StatCard
          label="Renewal Date"
          value={data?.expiry_date || 'Not Set'}
          subtext={
            typeof data?.days_remaining === 'number'
              ? `${data.days_remaining} day(s) remaining`
              : 'No expiry date set'
          }
        />
      </div>

      <div className="nx-two-col">
        <section className="nx-card">
          <div className="nx-card-head">
            <div>
              <h2>Usage Limits</h2>
              <p className="nx-muted">Current consumption vs. plan entitlements</p>
            </div>
          </div>

          <div className="nx-stack">
            <ProgressBar
              label="User Seats"
              valueLabel={
                usage.user_limit
                  ? `${usage.active_users} of ${usage.user_limit} active users`
                  : `${usage.active_users} active users (No limit set)`
              }
              percent={usage.user_usage_pct || 0}
            />
            <ProgressBar
              label="File & Media Storage"
              valueLabel={
                usage.storage_limit_gb
                  ? `${Number(usage.storage_used_gb || 0).toFixed(3)} of ${usage.storage_limit_gb} GB`
                  : `${Number(usage.storage_used_gb || 0).toFixed(3)} GB used`
              }
              percent={usage.storage_usage_pct || 0}
            />
          </div>

          <div className="nx-detail-list">
            <div>
              <span>Start Date</span>
              <strong>{data?.start_date || '—'}</strong>
            </div>
            <div>
              <span>Expiry / Renewal Date</span>
              <strong>{data?.expiry_date || '—'}</strong>
            </div>
            <div>
              <span>Last Platform Sync</span>
              <strong>{data?.last_synced_at || 'Not yet synced'}</strong>
            </div>
          </div>
        </section>

        <section className="nx-card">
          <div className="nx-card-head">
            <div>
              <h2>Included Modules &amp; Upgrades</h2>
              <p className="nx-muted">Apps enabled for your subscription tier</p>
            </div>
          </div>

          <div className="nx-chip-wrap">
            {modules.map((mod) => (
              <span key={mod} className="nx-module-chip">
                {mod}
              </span>
            ))}
          </div>

          <div className="nx-info-box">
            <strong>{upgrade.managed_by || 'Netryx Platform Billing'}</strong>
            <p>
              {upgrade.note ||
                'Plan changes, extra seats, and storage upgrades are managed centrally by your platform administrator.'}
            </p>
          </div>
        </section>
      </div>
    </div>
  )
}
