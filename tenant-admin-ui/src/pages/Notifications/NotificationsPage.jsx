import { useEffect, useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet, apiPost } from '../../services/api'

export function NotificationsPage({ notify, onNavigate, onUnreadChange, staffMode = false }) {
  const [unreadOnly, setUnreadOnly] = useState(false)
  const { data, loading, error, reload } = useAsyncData(
    () =>
      apiGet('netryx.tenant_api.notifications.get_notifications', {
        unread_only: unreadOnly ? 1 : 0,
        limit: 50,
      }).then((res) => {
        onUnreadChange?.(res?.unread_count ?? 0)
        return res
      }),
    [unreadOnly],
  )

  useEffect(() => {
    const onFocus = () => {
      if (document.visibilityState === 'visible') reload()
    }
    window.addEventListener('focus', onFocus)
    document.addEventListener('visibilitychange', onFocus)
    return () => {
      window.removeEventListener('focus', onFocus)
      document.removeEventListener('visibilitychange', onFocus)
    }
  }, [reload])

  const [draftUserSettings, setDraftUserSettings] = useState(null)
  const [draftTenantPrefs, setDraftTenantPrefs] = useState(null)
  const [saving, setSaving] = useState(false)

  const isAdmin = !staffMode && data?.is_admin !== false
  const userSettings = draftUserSettings ?? data?.user_settings
  const tenantPrefs = draftTenantPrefs ?? data?.tenant_alert_prefs ?? {}

  const handleMarkRead = async (item) => {
    try {
      await apiPost('netryx.tenant_api.notifications.mark_notification_read', {
        name: item.name,
        read: item.read ? 0 : 1,
      })
      reload()
    } catch (err) {
      notify(err.message || 'Unable to update notification state.', 'error')
    }
  }

  const handleMarkAllRead = async () => {
    try {
      const res = await apiPost('netryx.tenant_api.notifications.mark_all_notifications_read', {})
      notify(`Marked ${res.updated || 0} notification(s) as read.`, 'success')
      reload()
    } catch (err) {
      notify(err.message || 'Unable to mark notifications read.', 'error')
    }
  }

  const handleSavePreferences = async (e) => {
    e.preventDefault()
    if (!userSettings || !tenantPrefs) return
    setSaving(true)
    try {
      await apiPost('netryx.tenant_api.notifications.save_notification_preferences', {
        enabled: userSettings.enabled ? 1 : 0,
        enable_email_notifications: userSettings.enable_email_notifications ? 1 : 0,
        enable_email_assignment: userSettings.enable_email_assignment ? 1 : 0,
        enable_email_mention: userSettings.enable_email_mention ? 1 : 0,
        enable_email_share: userSettings.enable_email_share ? 1 : 0,
        enable_email_event_reminders: userSettings.enable_email_event_reminders ? 1 : 0,
        enable_email_threads_on_assigned_document:
          userSettings.enable_email_threads_on_assigned_document ? 1 : 0,
        quota_warning_pct: Number(tenantPrefs.quota_warning_pct || 80),
        notify_pending_approvals: tenantPrefs.notify_pending_approvals ? 1 : 0,
        notify_subscription_alerts: tenantPrefs.notify_subscription_alerts ? 1 : 0,
        daily_digest_enabled: tenantPrefs.daily_digest_enabled ? 1 : 0,
      })
      setDraftUserSettings(null)
      setDraftTenantPrefs(null)
      notify('Notification preferences saved.', 'success')
      reload()
    } catch (err) {
      notify(err.message || 'Unable to save preferences.', 'error')
    } finally {
      setSaving(false)
    }
  }

  if (loading || !userSettings) {
    return (
      <div className="nx-page">
        <div className="nx-loading-box">Loading notifications and alert preferences...</div>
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

  const items = data?.notifications || []
  const systemAlerts = data?.system_alerts || []

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">{isAdmin ? 'Tenant Admin' : 'Workspace'} / Notifications</div>
          <h1>Notifications &amp; Alerts</h1>
          <p className="nx-muted">
            {isAdmin
              ? 'Monitor live tenant quota notices, event invitations, workflow alerts, and delivery preferences.'
              : 'View your event invitations, task updates, and personal delivery preferences.'}
          </p>
        </div>
        <div className="nx-head-actions">
          <button
            type="button"
            className="nx-btn"
            onClick={() => setUnreadOnly((prev) => !prev)}
          >
            {unreadOnly ? 'Show All' : `Unread Only (${data?.unread_count ?? 0})`}
          </button>
          <button type="button" className="nx-btn nx-btn-primary" onClick={handleMarkAllRead}>
            Mark All Read
          </button>
        </div>
      </div>

      <div className="nx-two-col">
        <section className="nx-card">
          {isAdmin ? (
            <>
              <div className="nx-card-head">
                <div>
                  <h2>Tenant Health Alerts</h2>
                  <p className="nx-muted">Real-time quota, workflow queue, and plan status checks</p>
                </div>
                <span className="nx-role-tag">{systemAlerts.length} active</span>
              </div>

              {systemAlerts.length === 0 ? (
                <EmptyState
                  title="No active tenant alerts"
                  description="Quotas, pending queues, and subscription status are healthy."
                />
              ) : (
                <ul className="nx-list">
                  {systemAlerts.map((alert) => (
                    <li key={alert.id} className="nx-list-item">
                      <div>
                        <div className="nx-list-title">{alert.title}</div>
                        <small className="nx-muted">
                          {alert.source} • {alert.timestamp}
                        </small>
                      </div>
                      <div className="nx-row-actions">
                        <StatusBadge status={alert.type} />
                        {alert.link && onNavigate ? (
                          <button
                            type="button"
                            className="nx-btn nx-btn-sm"
                            onClick={() => onNavigate(alert.link)}
                          >
                            Open
                          </button>
                        ) : null}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </>
          ) : null}

          <div className="nx-card-head" style={{ marginTop: isAdmin ? 22 : 0 }}>
            <div>
              <h2>Inbox Notifications</h2>
              <p className="nx-muted">Direct in-app notifications scoped to your account</p>
            </div>
          </div>

          {items.length === 0 ? (
            <EmptyState
              title="Inbox is empty"
              description={
                unreadOnly
                  ? 'All notifications have been read.'
                  : 'New workflow, assignment, and mention notifications will appear here.'
              }
            />
          ) : (
            <ul className="nx-list">
              {items.map((item) => (
                <li key={item.name} className="nx-list-item">
                  <div>
                    {item.link && onNavigate ? (
                      <button
                        type="button"
                        onClick={async () => {
                          if (!item.read) {
                            try {
                              await apiPost('netryx.tenant_api.notifications.mark_notification_read', {
                                name: item.name,
                                read: 1,
                              })
                              onUnreadChange?.(Math.max(0, (data?.unread_count ?? 1) - 1))
                            } catch {
                              // Navigation proceeds even if mark-read fails transiently.
                            }
                          }
                          onNavigate(item.link)
                        }}
                        style={{ background: 'transparent', border: 0, padding: 0, textAlign: 'left', cursor: 'pointer', color: 'inherit' }}
                      >
                        <div className="nx-list-title" style={{ opacity: item.read ? 0.7 : 1, color: 'var(--nx-primary, #fd7004)' }}>
                          {item.title}
                        </div>
                      </button>
                    ) : (
                      <div className="nx-list-title" style={{ opacity: item.read ? 0.7 : 1 }}>
                        {item.title}
                      </div>
                    )}
                    {item.description ? <p className="nx-muted">{item.description}</p> : null}
                    <small className="nx-muted">
                      From {item.from_user_name || item.from_user} • {item.creation}
                    </small>
                  </div>
                  <div className="nx-row-actions">
                    <StatusBadge status={item.read ? 'Completed' : 'Open'} />
                    {item.link && onNavigate ? (
                      <button
                        type="button"
                        className="nx-btn nx-btn-sm"
                        onClick={async () => {
                          if (!item.read) {
                            try {
                              await apiPost('netryx.tenant_api.notifications.mark_notification_read', {
                                name: item.name,
                                read: 1,
                              })
                              onUnreadChange?.(Math.max(0, (data?.unread_count ?? 1) - 1))
                            } catch {
                              // Navigation should proceed even if mark-read fails transiently.
                            }
                          }
                          onNavigate(item.link)
                        }}
                      >
                        Open
                      </button>
                    ) : null}
                    <button
                      type="button"
                      className="nx-btn nx-btn-sm"
                      onClick={() => handleMarkRead(item)}
                    >
                      {item.read ? 'Mark Unread' : 'Mark Read'}
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="nx-card">
          <div className="nx-card-head">
            <div>
              <h2>Delivery &amp; Alert Preferences</h2>
              <p className="nx-muted">Personal Frappe Notification Settings &amp; tenant thresholds</p>
            </div>
          </div>

          <form onSubmit={handleSavePreferences} className="nx-form">
            <div className="nx-stack">
              <label className="nx-checkbox">
                <input
                  type="checkbox"
                  checked={Boolean(userSettings.enabled)}
                  onChange={(e) =>
                    setDraftUserSettings({ ...userSettings, enabled: e.target.checked ? 1 : 0 })
                  }
                />
                <span>Enable System Notifications</span>
              </label>
              <label className="nx-checkbox">
                <input
                  type="checkbox"
                  checked={Boolean(userSettings.enable_email_notifications)}
                  onChange={(e) =>
                    setDraftUserSettings({
                      ...userSettings,
                      enable_email_notifications: e.target.checked ? 1 : 0,
                    })
                  }
                />
                <span>Enable Email Notifications</span>
              </label>
              <label className="nx-checkbox">
                <input
                  type="checkbox"
                  checked={Boolean(userSettings.enable_email_assignment)}
                  onChange={(e) =>
                    setDraftUserSettings({
                      ...userSettings,
                      enable_email_assignment: e.target.checked ? 1 : 0,
                    })
                  }
                />
                <span>Notify on Task / Document Assignments</span>
              </label>
              <label className="nx-checkbox">
                <input
                  type="checkbox"
                  checked={Boolean(userSettings.enable_email_mention)}
                  onChange={(e) =>
                    setDraftUserSettings({
                      ...userSettings,
                      enable_email_mention: e.target.checked ? 1 : 0,
                    })
                  }
                />
                <span>Notify on @Mentions</span>
              </label>
              <label className="nx-checkbox">
                <input
                  type="checkbox"
                  checked={Boolean(userSettings.enable_email_share)}
                  onChange={(e) =>
                    setDraftUserSettings({
                      ...userSettings,
                      enable_email_share: e.target.checked ? 1 : 0,
                    })
                  }
                />
                <span>Notify on Document Shares</span>
              </label>
              <label className="nx-checkbox">
                <input
                  type="checkbox"
                  checked={Boolean(userSettings.enable_email_event_reminders)}
                  onChange={(e) =>
                    setDraftUserSettings({
                      ...userSettings,
                      enable_email_event_reminders: e.target.checked ? 1 : 0,
                    })
                  }
                />
                <span>Send Event Reminders</span>
              </label>
            </div>

            {isAdmin ? (
              <>
                <hr style={{ border: 0, borderTop: '1px solid var(--nx-line)', margin: '8px 0' }} />

                <label className="nx-field">
                  <span>Tenant Quota Warning Threshold (%)</span>
                  <input
                    type="number"
                    min={50}
                    max={99}
                    value={tenantPrefs.quota_warning_pct ?? 80}
                    onChange={(e) =>
                      setDraftTenantPrefs({ ...tenantPrefs, quota_warning_pct: Number(e.target.value) })
                    }
                  />
                </label>

                <div className="nx-stack">
                  <label className="nx-checkbox">
                    <input
                      type="checkbox"
                      checked={Boolean(tenantPrefs.notify_pending_approvals)}
                      onChange={(e) =>
                        setDraftTenantPrefs({
                          ...tenantPrefs,
                          notify_pending_approvals: e.target.checked,
                        })
                      }
                    />
                    <span>Show Pending Workflow Approval Alerts</span>
                  </label>
                  <label className="nx-checkbox">
                    <input
                      type="checkbox"
                      checked={Boolean(tenantPrefs.notify_subscription_alerts)}
                      onChange={(e) =>
                        setDraftTenantPrefs({
                          ...tenantPrefs,
                          notify_subscription_alerts: e.target.checked,
                        })
                      }
                    />
                    <span>Show Subscription Expiry / Suspension Warnings</span>
                  </label>
                  <label className="nx-checkbox">
                    <input
                      type="checkbox"
                      checked={Boolean(tenantPrefs.daily_digest_enabled)}
                      onChange={(e) =>
                        setDraftTenantPrefs({
                          ...tenantPrefs,
                          daily_digest_enabled: e.target.checked,
                        })
                      }
                    />
                    <span>Enable Tenant Admin Operational Digest</span>
                  </label>
                </div>
              </>
            ) : null}

            <div className="nx-form-foot">
              <button type="submit" className="nx-btn nx-btn-primary" disabled={saving}>
                {saving ? 'Saving...' : 'Save Preferences'}
              </button>
            </div>
          </form>
        </section>
      </div>
    </div>
  )
}
