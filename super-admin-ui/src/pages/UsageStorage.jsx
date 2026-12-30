import { useCallback, useEffect, useState } from 'react'
import { apiGet, apiPost } from '../services/api'

const usageEndpoint = '/api/method/netryx.usage_api.'

function unwrap(value) {
  for (let i = 0; i < 5; i++) {
    if (value?.message !== undefined) value = value.message
    else if (value?.data !== undefined && !Array.isArray(value)) value = value.data
    else break
  }
  return value
}

const number = value => Number(value || 0)
const gb = value => `${number(value).toFixed(2)} GB`

async function usageRequest(method, values) {
  const response = await fetch(usageEndpoint + method, {
    method: values ? 'POST' : 'GET',
    credentials: 'same-origin',
    headers: values ? {
      'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
      'X-Frappe-CSRF-Token': window.csrf_token || ''
    } : {},
    body: values ? new URLSearchParams(values) : undefined
  })
  const result = await response.json()
  if (!response.ok || result.exc) throw new Error(result.message || 'Usage settings request failed.')
  return unwrap(result)
}

export default function UsageStorage() {
  const [data, setData] = useState({ tenants: [] })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [editing, setEditing] = useState(null)
  const [saving, setSaving] = useState(false)
  const [platformUsers, setPlatformUsers] = useState('')
  const [platformStorage, setPlatformStorage] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const result = await usageRequest('get_usage_overview')
      setData(result || { tenants: [] })
      setPlatformUsers(String(result?.max_user_limit ?? 0))
      setPlatformStorage(String(result?.max_storage_gb ?? 0))
    } catch (err) {
      setError(err.message || 'Unable to load usage information.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const savePlatform = async () => {
    setSaving(true)
    setError('')
    setMessage('')
    try {
      await usageRequest('save_platform_limits', {
        max_user_limit: platformUsers,
        max_storage_gb: platformStorage
      })
      setMessage('Platform limits saved.')
      await load()
    } catch (err) {
      setError(err.message || 'Unable to save platform limits.')
    } finally {
      setSaving(false)
    }
  }

  const saveTenant = async () => {
    if (!editing) return
    setSaving(true)
    setError('')
    try {
      await apiPost('update_tenant', {
        name: editing.name,
        payload: {
          user_limit: number(editing.user_limit),
          storage_limit_gb: number(editing.storage_limit_gb)
        }
      })
      setEditing(null)
      setMessage('Tenant limits updated.')
      await load()
    } catch (err) {
      setError(err.message || 'Unable to update tenant limits.')
    } finally {
      setSaving(false)
    }
  }

  const tenants = data.tenants || []
  const activeUsers = number(data.active_users)
  const usedStorage = number(data.tenant_storage_used_gb)
  const maxUsers = number(data.max_user_limit)
  const maxStorage = number(data.max_storage_gb)
  const userPercent = maxUsers > 0 ? Math.min(100, activeUsers / maxUsers * 100) : 0
  const storagePercent = maxStorage > 0 ? Math.min(100, usedStorage / maxStorage * 100) : 0

  return (
    <div className="platform-page usage-page-v2">
      <div className="platform-heading">
        <div>
          <div className="platform-breadcrumb">Super Admin / Platform</div>
          <h1>Usage &amp; Storage</h1>
          <p>Monitor platform-wide consumption and manage tenant allocations.</p>
        </div>
        <button className="platform-secondary-btn" onClick={load} disabled={loading}>↻ Refresh</button>
      </div>

      {error && <div className="platform-alert platform-alert-error">{error}</div>}
      {message && <div className="platform-alert platform-alert-success">{message}</div>}

      <div className="platform-stats-grid usage-stats-grid">
        <article className="platform-stat-card">
          <span className="platform-stat-icon">♙</span>
          <small>Active Users</small>
          <strong>{loading ? '—' : activeUsers.toLocaleString()}</strong>
          <span>Sum of active users reported by tenants</span>
          <div className="usage-progress"><i style={{ width: `${userPercent}%` }} /></div>
          <small>{maxUsers ? `${userPercent.toFixed(1)}% of platform user limit` : 'No platform user limit configured'}</small>
        </article>
        <article className="platform-stat-card">
          <span className="platform-stat-icon">▤</span>
          <small>Tenant Storage Used</small>
          <strong>{loading ? '—' : gb(usedStorage)}</strong>
          <span>Sum of tenant-reported storage usage</span>
          <div className="usage-progress"><i style={{ width: `${storagePercent}%` }} /></div>
          <small>{maxStorage ? `${storagePercent.toFixed(1)}% of platform storage quota` : 'No platform storage quota configured'}</small>
        </article>
        <article className="platform-stat-card">
          <span className="platform-stat-icon">♧</span>
          <small>Maximum User Limit</small>
          <strong>{loading ? '—' : maxUsers.toLocaleString()}</strong>
          <span>Editable platform-wide user allowance</span>
        </article>
        <article className="platform-stat-card">
          <span className="platform-stat-icon">▱</span>
          <small>Maximum Storage</small>
          <strong>{loading ? '—' : gb(maxStorage)}</strong>
          <span>Configured platform storage quota</span>
        </article>
      </div>

      <section className="platform-panel">
        <div className="platform-panel-heading">
          <div><h2>Platform Limits</h2><p>These settings are saved centrally in Frappe.</p></div>
          <span className="platform-live-label">CONFIGURATION</span>
        </div>
        <div className="usage-config-grid">
          <label>Maximum platform users
            <input type="number" min="0" value={platformUsers} onChange={e => setPlatformUsers(e.target.value)} />
            <small>Maximum active users allowed across the platform.</small>
          </label>
          <label>Maximum platform storage (GB)
            <input type="number" min="0" step="0.01" value={platformStorage} onChange={e => setPlatformStorage(e.target.value)} />
            <small>Cannot exceed the physical capacity of this server's disk.</small>
          </label>
          <button className="platform-primary-btn usage-save-btn" onClick={savePlatform} disabled={saving || loading}>
            {saving ? 'Saving…' : 'Save Platform Limits'}
          </button>
        </div>
        <div className="usage-server-info">
          <span>Actual server disk capacity: <strong>{gb(data.server_disk_total_gb)}</strong></span>
          <span>Actual server disk free: <strong>{gb(data.server_disk_free_gb)}</strong></span>
          <span>Tenant allocated storage: <strong>{gb(data.allocated_storage_gb)}</strong></span>
        </div>
      </section>

      <section className="platform-panel">
        <div className="platform-panel-heading">
          <div><h2>Tenant Usage</h2><p>Individual usage and allocation limits for each tenant.</p></div>
        </div>
        <div className="platform-table-wrap">
          <table className="platform-table">
            <thead><tr><th>Tenant</th><th>Status</th><th>Users</th><th>Storage Used</th><th>Storage Allocation</th><th>Action</th></tr></thead>
            <tbody>
              {loading ? <tr><td colSpan="6" className="platform-empty">Loading tenant usage…</td></tr> :
                tenants.length ? tenants.map(tenant => {
                  const userPct = number(tenant.user_limit) ? Math.min(100, number(tenant.active_users) / number(tenant.user_limit) * 100) : 0
                  const storagePct = number(tenant.storage_limit_gb) ? Math.min(100, number(tenant.used_storage_gb) / number(tenant.storage_limit_gb) * 100) : 0
                  return (
                    <tr key={tenant.name}>
                      <td><strong>{tenant.tenant_name || tenant.name}</strong><small className="usage-subtext">{tenant.name}</small></td>
                      <td><span className={`platform-status ${String(tenant.status || '').toLowerCase()}`}>{tenant.status || 'Unknown'}</span></td>
                      <td><strong>{number(tenant.active_users)}</strong> / {number(tenant.user_limit)}<div className="usage-mini-progress"><i style={{ width: `${userPct}%` }} /></div></td>
                      <td>{gb(tenant.used_storage_gb)}</td>
                      <td>{gb(tenant.storage_limit_gb)}<div className="usage-mini-progress"><i style={{ width: `${storagePct}%` }} /></div></td>
                      <td><button className="platform-download-btn" onClick={() => setEditing({ ...tenant })}>Manage Limits</button></td>
                    </tr>
                  )
                }) : <tr><td colSpan="6" className="platform-empty">No tenant usage records were returned by the backend.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      {editing && (
        <div className="usage-modal-backdrop" onMouseDown={e => { if (e.target === e.currentTarget) setEditing(null) }}>
          <div className="usage-modal">
            <button className="usage-modal-close" onClick={() => setEditing(null)}>×</button>
            <h2>Manage Tenant Limits</h2>
            <p>{editing.tenant_name || editing.name}</p>
            <label>Maximum users
              <input type="number" min="0" value={editing.user_limit ?? ''} onChange={e => setEditing({ ...editing, user_limit: e.target.value })} />
            </label>
            <label>Maximum storage (GB)
              <input type="number" min="0" step="0.01" value={editing.storage_limit_gb ?? ''} onChange={e => setEditing({ ...editing, storage_limit_gb: e.target.value })} />
            </label>
            <div className="usage-modal-actions">
              <button className="platform-secondary-btn" onClick={() => setEditing(null)}>Cancel</button>
              <button className="platform-primary-btn" onClick={saveTenant} disabled={saving}>{saving ? 'Saving…' : 'Save Changes'}</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
