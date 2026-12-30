import { useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { Modal } from '../../components/Modal'
import { StatCard } from '../../components/StatCard'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet, apiPost } from '../../services/api'

export function AppsPage({ notify, onNavigate }) {
  const { data, loading, error, reload } = useAsyncData(
    () => apiGet('netryx.tenant_api.apps.get_applications'),
    [],
  )
  const usersQuery = useAsyncData(
    () => apiGet('netryx.tenant_api.users.list_users', { status: 'active', limit: 100 }),
    [],
  )

  const [savingApp, setSavingApp] = useState('')
  const [assignModalApp, setAssignModalApp] = useState(null)
  const [selectedUsers, setSelectedUsers] = useState([])
  const [assigning, setAssigning] = useState(false)

  const apps = data?.apps || []
  const activeUsers = usersQuery.data?.users || []

  const handleToggleWorkspace = async (app) => {
    if (!app.is_entitled) return
    setSavingApp(app.name)
    try {
      await apiPost('netryx.tenant_api.apps.update_app_preferences', {
        module: app.name,
        workspace_enabled: app.workspace_enabled ? 0 : 1,
        pinned: app.pinned ? 1 : 0,
      })
      notify(
        `${app.name} ${app.workspace_enabled ? 'hidden from' : 'enabled in'} workspace preferences.`,
        'success',
      )
      reload()
    } catch (err) {
      notify(err.message || 'Unable to update application preference.', 'error')
    } finally {
      setSavingApp('')
    }
  }

  const handleTogglePin = async (app) => {
    if (!app.is_entitled || !app.workspace_enabled) return
    setSavingApp(app.name)
    try {
      await apiPost('netryx.tenant_api.apps.update_app_preferences', {
        module: app.name,
        workspace_enabled: 1,
        pinned: app.pinned ? 0 : 1,
      })
      notify(`${app.name} ${app.pinned ? 'unpinned' : 'pinned'}.`, 'success')
      reload()
    } catch (err) {
      notify(err.message || 'Unable to update pin state.', 'error')
    } finally {
      setSavingApp('')
    }
  }

  const openAssignModal = (app) => {
    setAssignModalApp(app)
    setSelectedUsers(Array.isArray(app.assigned_users) ? app.assigned_users : [])
  }

  const toggleUserSelection = (userName) => {
    setSelectedUsers((prev) =>
      prev.includes(userName) ? prev.filter((u) => u !== userName) : [...prev, userName],
    )
  }

  const handleAssignSubmit = async (e) => {
    e.preventDefault()
    if (!assignModalApp) return
    setAssigning(true)
    try {
      await apiPost('netryx.tenant_api.apps.assign_app_users', {
        module: assignModalApp.name,
        users: selectedUsers,
      })
      notify(`Updated user access for ${assignModalApp.name}.`, 'success')
      setAssignModalApp(null)
      reload()
    } catch (err) {
      notify(err.message || 'Unable to update application assignments.', 'error')
    } finally {
      setAssigning(false)
    }
  }

  const openAppTarget = (app) => {
    if (app.name === 'Chat') {
      onNavigate('chat')
      return
    }
    if (app.name === 'Email') {
      onNavigate('email')
      return
    }
    if (app.route && app.route.startsWith('/tenant#')) {
      const target = app.route.replace('/tenant#', '')
      if (target === 'approvals') {
        onNavigate('workflows')
      } else {
        onNavigate(target)
      }
      return
    }
    if (app.route) {
      window.open(app.route, '_blank', 'noopener,noreferrer')
    }
  }

  if (loading) {
    return (
      <div className="nx-page">
        <div className="nx-loading-box">Loading workspace applications and entitlements...</div>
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

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">Tenant Admin / Applications</div>
          <h1>Applications &amp; Modules</h1>
          <p className="nx-muted">
            Configure tenant preferences and user access for applications included in your{' '}
            <strong>{data?.plan || 'Standard'}</strong> plan. Restricted modules stay locked by
            central billing policy.
          </p>
        </div>
        <div className="nx-head-actions">
          <button type="button" className="nx-btn" onClick={reload}>
            Refresh
          </button>
        </div>
      </div>

      <div className="nx-kpi-grid">
        <StatCard
          label="Entitled Applications"
          value={data?.entitled_count ?? 0}
          subtext={`of ${data?.total_count ?? 0} platform modules`}
          accent
        />
        <StatCard
          label="Assigned Plan"
          value={data?.plan || 'Standard'}
          subtext={`Subscription: ${data?.status || 'Active'}`}
        />
        <StatCard
          label="Active Tenant Users"
          value={data?.active_users ?? 0}
          subtext="Eligible for module access"
        />
        <StatCard
          label="Restricted Modules"
          value={Math.max(0, (data?.total_count ?? 0) - (data?.entitled_count ?? 0))}
          subtext="Upgrade plan via Super Admin"
        />
      </div>

      {apps.length === 0 ? (
        <div className="nx-card">
          <EmptyState
            title="No application catalog loaded"
            description="Central platform entitlements have not registered modules yet."
          />
        </div>
      ) : (
        <div className="nx-apps-grid">
          {apps.map((app) => (
            <article
              key={app.name}
              className={`nx-card nx-app-card${app.is_entitled ? '' : ' is-locked'}`}
            >
              <div className="nx-card-head">
                <div>
                  <span className="nx-role-tag">{app.category}</span>
                  <h2 style={{ marginTop: 8 }}>{app.name}</h2>
                </div>
                <StatusBadge status={app.is_entitled ? 'Active' : 'Suspended'} />
              </div>

              <p className="nx-muted" style={{ minHeight: 40 }}>
                {app.description}
              </p>

              <div className="nx-app-meta">
                <small className="nx-muted">
                  {app.is_entitled
                    ? `${app.assigned_user_count} active user${app.assigned_user_count === 1 ? '' : 's'} assigned`
                    : 'Not included in current subscription plan'}
                </small>
                {!app.doctype_available && app.is_entitled ? (
                  <small className="nx-muted">• Module backend pending on site</small>
                ) : null}
              </div>

              <div className="nx-row-actions" style={{ marginTop: 14, flexWrap: 'wrap' }}>
                {app.is_entitled ? (
                  <>
                    <button
                      type="button"
                      className="nx-btn nx-btn-sm nx-btn-primary"
                      onClick={() => openAppTarget(app)}
                      disabled={!app.workspace_enabled || !app.doctype_available}
                      title={!app.doctype_available ? 'Required backend DocType is not installed on this site' : ''}
                    >
                      {app.doctype_available ? 'Open' : 'Unavailable'}
                    </button>
                    <button
                      type="button"
                      className="nx-btn nx-btn-sm"
                      onClick={() => openAssignModal(app)}
                    >
                      Assign Users
                    </button>
                    <button
                      type="button"
                      className="nx-btn nx-btn-sm"
                      disabled={savingApp === app.name}
                      onClick={() => handleToggleWorkspace(app)}
                    >
                      {app.workspace_enabled ? 'Hide' : 'Enable'}
                    </button>
                    <button
                      type="button"
                      className="nx-btn nx-btn-sm"
                      disabled={savingApp === app.name || !app.workspace_enabled}
                      onClick={() => handleTogglePin(app)}
                    >
                      {app.pinned ? 'Unpin' : 'Pin'}
                    </button>
                  </>
                ) : (
                  <span className="nx-muted">Locked by Central Entitlement</span>
                )}
              </div>
            </article>
          ))}
        </div>
      )}

      <Modal
        open={Boolean(assignModalApp)}
        onClose={() => setAssignModalApp(null)}
        title={assignModalApp ? `Assign Users: ${assignModalApp.name}` : 'Assign Users'}
        subtitle="Select active tenant users permitted to open this entitled module."
      >
        <form onSubmit={handleAssignSubmit} className="nx-form">
          {activeUsers.length === 0 ? (
            <EmptyState
              title="No active tenant users"
              description="Activate or create tenant users first to assign application access."
            />
          ) : (
            <div className="nx-checkbox-grid">
              {activeUsers.map((u) => (
                <label key={u.name} className="nx-checkbox">
                  <input
                    type="checkbox"
                    checked={selectedUsers.includes(u.name)}
                    onChange={() => toggleUserSelection(u.name)}
                  />
                  <span>{u.full_name || u.email}</span>
                </label>
              ))}
            </div>
          )}
          <div className="nx-modal-foot">
            <button type="button" className="nx-btn" onClick={() => setAssignModalApp(null)}>
              Cancel
            </button>
            <button type="submit" className="nx-btn nx-btn-primary" disabled={assigning}>
              {assigning ? 'Saving...' : 'Save Access'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
