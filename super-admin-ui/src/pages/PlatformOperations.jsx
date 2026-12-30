
import React, { useEffect, useMemo, useState } from 'react'
import { apiGet, apiPost } from '../services/api'

function PageHeader({ title, description, action }) {
  return (
    <div className="platform-ops-header">
      <div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {action}
    </div>
  )
}

function Status({ value }) {
  const status = String(value || 'Unknown').toLowerCase()
  return <span className={`ops-status ops-${status.replaceAll(' ', '-')}`}>{value || 'Unknown'}</span>
}

function Empty({ text }) {
  return <div className="ops-empty">{text}</div>
}

function usePlatformData(method, params = {}) {
  const [data, setData] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const reload = async () => {
    setLoading(true)
    setError('')
    try {
      const result = await apiGet(method, params)
      setData(result?.message ?? result?.data ?? result ?? [])
    } catch (e) {
      setError(e.message || 'Unable to load data')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { reload() }, [method])

  return { data, loading, error, reload }
}

/* SUPPORT REQUESTS */
export function SupportRequests() {
  const { data, loading, error, reload } = usePlatformData('list_support_requests')
  const [filter, setFilter] = useState('All')
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState(null)
  const [reply, setReply] = useState('')
  const [saving, setSaving] = useState(false)

  const tickets = Array.isArray(data) ? data : data?.requests || []
  const visible = tickets.filter(t => {
    const matchesStatus = filter === 'All' || t.status === filter
    const q = search.toLowerCase()
    return matchesStatus && `${t.name} ${t.subject} ${t.tenant_name} ${t.category}`.toLowerCase().includes(q)
  })

  const updateTicket = async (status) => {
    if (!selected) return
    setSaving(true)
    try {
      await apiPost('update_support_request', {
        name: selected.name,
        status,
        reply
      })
      setSelected(null)
      setReply('')
      await reload()
    } catch (e) {
      alert(e.message || 'Could not update request')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="platform-ops-page">
      <PageHeader title="Support Requests" description="Review and resolve problems reported by tenants." />
      <div className="ops-summary-grid">
        {['Open', 'In Progress', 'Resolved'].map(status => (
          <div className="ops-summary-card" key={status}>
            <span>{status}</span>
            <strong>{tickets.filter(t => t.status === status).length}</strong>
          </div>
        ))}
      </div>

      <div className="ops-toolbar">
        <input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search tenant or request..." />
        <select value={filter} onChange={e => setFilter(e.target.value)}>
          {['All', 'Open', 'In Progress', 'Resolved', 'Closed'].map(x => <option key={x}>{x}</option>)}
        </select>
        <button className="ops-secondary" onClick={reload}>Refresh</button>
      </div>

      {loading ? <Empty text="Loading support requests..." /> :
       error ? <Empty text={error} /> :
       <div className="ops-table-wrap"><table className="ops-table">
        <thead><tr><th>Request</th><th>Tenant</th><th>Category</th><th>Priority</th><th>Created</th><th>Status</th><th></th></tr></thead>
        <tbody>
          {visible.map(t => <tr key={t.name}>
            <td><strong>{t.subject}</strong><small>{t.name}</small></td>
            <td>{t.tenant_name || t.tenant}</td>
            <td>{t.category}</td>
            <td><Status value={t.priority} /></td>
            <td>{t.creation ? new Date(t.creation).toLocaleDateString() : '—'}</td>
            <td><Status value={t.status} /></td>
            <td><button className="ops-link" onClick={() => setSelected(t)}>View</button></td>
          </tr>)}
        </tbody>
       </table>{!visible.length && <Empty text="No support requests found." />}</div>
      }

      {selected && <div className="ops-overlay" onMouseDown={e => e.target === e.currentTarget && setSelected(null)}>
        <div className="ops-modal">
          <button className="ops-close" onClick={() => setSelected(null)}>×</button>
          <h2>{selected.subject}</h2>
          <p className="ops-muted">{selected.name} · {selected.tenant_name || selected.tenant}</p>
          <div className="ops-detail-grid">
            <div><label>Category</label><strong>{selected.category || '—'}</strong></div>
            <div><label>Priority</label><strong>{selected.priority || 'Normal'}</strong></div>
            <div><label>Status</label><Status value={selected.status} /></div>
          </div>
          <label>Description</label>
          <div className="ops-description">{selected.description || 'No description provided.'}</div>
          <label>Reply / internal update</label>
          <textarea value={reply} onChange={e => setReply(e.target.value)} placeholder="Write an update for this request..." />
          <div className="ops-modal-actions">
            <button className="ops-secondary" disabled={saving} onClick={() => updateTicket('In Progress')}>Mark In Progress</button>
            <button className="ops-primary" disabled={saving} onClick={() => updateTicket('Resolved')}>{saving ? 'Saving...' : 'Resolve Request'}</button>
          </div>
        </div>
      </div>}
    </div>
  )
}

/* ANNOUNCEMENTS */
export function Announcements() {
  const { data, loading, error, reload } = usePlatformData('list_announcements')
  const items = Array.isArray(data) ? data : data?.announcements || []
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState({ title: '', message: '', audience: 'All Tenants', status: 'Published' })
  const [saving, setSaving] = useState(false)

  const publish = async () => {
    if (!form.title.trim() || !form.message.trim()) return alert('Enter a title and message.')
    setSaving(true)
    try {
      await apiPost('create_announcement', form)
      setForm({ title: '', message: '', audience: 'All Tenants', status: 'Published' })
      setShowForm(false)
      await reload()
    } catch (e) {
      alert(e.message || 'Unable to publish announcement')
    } finally {
      setSaving(false)
    }
  }

  const changeStatus = async (item, status) => {
    try {
      await apiPost('update_announcement', { name: item.name, status })
      await reload()
    } catch (e) { alert(e.message || 'Unable to update announcement') }
  }

  return <div className="platform-ops-page">
    <PageHeader title="Announcements" description="Publish platform updates and important messages to tenants."
      action={<button className="ops-primary" onClick={() => setShowForm(true)}>＋ New Announcement</button>} />
    {loading ? <Empty text="Loading announcements..." /> : error ? <Empty text={error} /> :
      <div className="ops-announcement-list">
        {items.map(item => <article className="ops-announcement" key={item.name}>
          <div className="ops-announcement-top"><Status value={item.status} /><span>{item.audience || 'All Tenants'}</span></div>
          <h3>{item.title}</h3><p>{item.message}</p>
          <div className="ops-announcement-bottom">
            <small>{item.creation ? new Date(item.creation).toLocaleString() : ''}</small>
            {item.status === 'Published'
              ? <button className="ops-link" onClick={() => changeStatus(item, 'Archived')}>Archive</button>
              : <button className="ops-link" onClick={() => changeStatus(item, 'Published')}>Publish</button>}
          </div>
        </article>)}
        {!items.length && <Empty text="No announcements have been published." />}
      </div>}
    {showForm && <div className="ops-overlay"><div className="ops-modal">
      <button className="ops-close" onClick={() => setShowForm(false)}>×</button>
      <h2>Create announcement</h2>
      <label>Title</label><input value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} />
      <label>Message</label><textarea rows="5" value={form.message} onChange={e => setForm({ ...form, message: e.target.value })} />
      <label>Audience</label><select value={form.audience} onChange={e => setForm({ ...form, audience: e.target.value })}>
        <option>All Tenants</option><option>Active Tenants</option>
      </select>
      <div className="ops-modal-actions">
        <button className="ops-secondary" onClick={() => setShowForm(false)}>Cancel</button>
        <button className="ops-primary" disabled={saving} onClick={publish}>{saving ? 'Publishing...' : 'Publish'}</button>
      </div>
    </div></div>}
  </div>
}

/* PLATFORM TEAM */
export function PlatformTeam() {
  const { data, loading, error, reload } = usePlatformData('get_platform_team')
  const members = Array.isArray(data) ? data : data?.members || []
  const [search, setSearch] = useState('')

  const visible = useMemo(() => members.filter(m =>
    `${m.full_name} ${m.email} ${m.role}`.toLowerCase().includes(search.toLowerCase())
  ), [members, search])

  return <div className="platform-ops-page">
    <PageHeader title="Platform Team" description="People responsible for operating and supporting Netryx."
      action={<button className="ops-secondary" onClick={reload}>Refresh</button>} />
    <div className="ops-toolbar"><input placeholder="Search team members..." value={search} onChange={e => setSearch(e.target.value)} /></div>
    {loading ? <Empty text="Loading team..." /> : error ? <Empty text={error} /> :
      <div className="ops-team-grid">{visible.map(m => <article className="ops-team-card" key={m.email}>
        <div className="ops-avatar">{(m.full_name || m.email || '?').charAt(0).toUpperCase()}</div>
        <div><h3>{m.full_name || m.email}</h3><p>{m.email}</p><span>{m.role || 'Platform User'}</span></div>
        <Status value={m.enabled ? 'Active' : 'Disabled'} />
      </article>)}
      {!visible.length && <Empty text="No team members found." />}</div>}
  </div>
}

/* SYSTEM HEALTH */
export function SystemHealth() {
  const { data, loading, error, reload } = usePlatformData('get_system_health')
  const health = data?.checks ? data : data?.message?.checks ? data.message : null
  const checks = health?.checks || []

  return <div className="platform-ops-page">
    <PageHeader title="System Health" description="Live operational checks for the central Netryx platform."
      action={<button className="ops-secondary" onClick={reload}>↻ Refresh checks</button>} />
    {loading ? <Empty text="Checking platform services..." /> :
     error ? <Empty text={error} /> :
     <><div className="ops-health-banner">
       <div><span>Overall platform status</span><h2>{health?.overall_status || 'Unknown'}</h2></div>
       <Status value={health?.overall_status} />
      </div>
      <div className="ops-health-grid">{checks.map(c => <article className="ops-health-card" key={c.name}>
        <div className="ops-health-icon">◈</div>
        <div><h3>{c.label || c.name}</h3><p>{c.message || 'No diagnostic details available.'}</p></div>
        <Status value={c.status} />
      </article>)}</div>
      <p className="ops-health-time">Last checked: {health?.checked_at ? new Date(health.checked_at).toLocaleString() : 'Not reported'}</p>
     </>}
  </div>
}
