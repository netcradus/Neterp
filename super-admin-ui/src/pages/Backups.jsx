import { useCallback, useEffect, useState } from 'react'

const endpoint = '/api/method/netryx.backup_api.'

async function request(method, values) {
  const response = await fetch(endpoint + method, {
    method: values ? 'POST' : 'GET',
    credentials: 'same-origin',
    headers: {
      Accept: 'application/json',
      ...(values ? {
        'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
        'X-Frappe-CSRF-Token': window.csrf_token || ''
      } : {})
    },
    body: values ? new URLSearchParams(values) : undefined
  })

  const result = await response.json()
  if (!response.ok || result.exc) {
    let message = result.message || 'Backup request failed.'
    try {
      if (result._server_messages) {
        message = JSON.parse(result._server_messages)
          .map(item => JSON.parse(item).message).join(', ')
      }
    } catch {}
    throw new Error(message)
  }

  let data = result.message
  while (data?.message !== undefined) data = data.message
  return data || {}
}

const bytes = value => {
  if (!value) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  const i = Math.min(Math.floor(Math.log(value) / Math.log(1024)), 4)
  return `${(value / 1024 ** i).toFixed(i ? 2 : 0)} ${units[i]}`
}

const date = value => {
  if (!value) return '—'
  const d = new Date(value)
  return Number.isNaN(d.getTime()) ? value : d.toLocaleString()
}

export default function Backups() {
  const [data, setData] = useState({ backups: [] })
  const [loading, setLoading] = useState(true)
  const [working, setWorking] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [showOptions, setShowOptions] = useState(false)

  const [selection, setSelection] = useState({
    database: true,
    files: true,
    config: true,
    compress: true
  })

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      setData(await request('get_backup_overview'))
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const toggle = key => {
    setSelection(old => ({ ...old, [key]: !old[key] }))
  }

  const performBackup = async () => {
    if (working) return

    if (!selection.database && !selection.files && !selection.config) {
      setError('Select at least one backup component.')
      return
    }

    setWorking(true)
    setError('')
    setNotice('')

    try {
      const result = await request('create_backup', {
        include_database: selection.database ? '1' : '0',
        include_files: selection.files ? '1' : '0',
        include_config: selection.config ? '1' : '0',
        compress: selection.compress ? '1' : '0'
      })

      setNotice(result.message || 'Backup completed successfully.')
      setShowOptions(false)
      await load()
    } catch (e) {
      setError(e.message)
    } finally {
      setWorking(false)
    }
  }

  const backups = data.backups || []

  const options = [
    { key: 'database', icon: '▦', title: 'Database', desc: 'Central site database and records', required: false },
    { key: 'files', icon: '▧', title: 'Files', desc: 'Public and private uploaded files', required: false },
    { key: 'config', icon: '⚙', title: 'Site Configuration', desc: 'Site configuration backup', required: false }
  ]

  return (
    <div className="platform-page backup-page-v2">
      <div className="platform-heading">
        <div>
          <div className="platform-breadcrumb">Super Admin / Platform</div>
          <h1>Backups</h1>
          <p>Choose what to protect and manage your site backups.</p>
        </div>
        <button
          className="platform-primary-btn"
          onClick={() => {
            setError('')
            setNotice('')
            setShowOptions(true)
          }}
          disabled={working || loading}
        >
          ＋ Perform Backup
        </button>
      </div>

      {error && <div className="platform-alert platform-alert-error">{error}</div>}
      {notice && <div className="platform-alert platform-alert-success">{notice}</div>}

      <div className="platform-stats-grid backup-stats-grid">
        <article className="platform-stat-card">
          <span className="platform-stat-icon">◉</span>
          <small>Backup Service</small>
          <strong>Frappe</strong>
          <span>Backup engine</span>
        </article>
        <article className="platform-stat-card">
          <span className="platform-stat-icon">◷</span>
          <small>Latest Backup</small>
          <strong className="backup-date-value">{loading ? '—' : date(data.latest_backup?.created)}</strong>
          <span>{data.latest_backup?.filename || 'No backup found'}</span>
        </article>
        <article className="platform-stat-card">
          <span className="platform-stat-icon">▤</span>
          <small>Backup Files</small>
          <strong>{loading ? '—' : backups.length}</strong>
          <span>Files in backup directory</span>
        </article>
        <article className="platform-stat-card">
          <span className="platform-stat-icon">▱</span>
          <small>Backup Storage Used</small>
          <strong>{loading ? '—' : bytes(data.backup_storage_used)}</strong>
          <span>Actual backup directory size</span>
        </article>
      </div>

      <section className="platform-panel">
        <div className="platform-panel-heading">
          <div>
            <h2>Backup History</h2>
            <p>Previously generated backup files.</p>
          </div>
          <button className="platform-secondary-btn" onClick={load} disabled={loading}>↻ Refresh</button>
        </div>
        <div className="platform-table-wrap">
          <table className="platform-table">
            <thead>
              <tr><th>Backup File</th><th>Created</th><th>Size</th><th>Action</th></tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan="4" className="platform-empty">Loading…</td></tr>
              ) : backups.length ? backups.map(file => (
                <tr key={file.filename}>
                  <td><strong className="backup-filename">{file.filename}</strong></td>
                  <td>{date(file.created)}</td>
                  <td>{bytes(file.size_bytes)}</td>
                  <td>
                    <button className="platform-download-btn" onClick={() => {
                      window.location.href = endpoint + 'download_backup?filename=' + encodeURIComponent(file.filename)
                    }}>↓ Download</button>
                  </td>
                </tr>
              )) : (
                <tr><td colSpan="4" className="platform-empty">No backups available yet.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {showOptions && (
        <div className="backup-options-overlay" onMouseDown={e => {
          if (e.target === e.currentTarget && !working) setShowOptions(false)
        }}>
          <div className="backup-options-modal">
            <button
              className="backup-options-close"
              onClick={() => setShowOptions(false)}
              disabled={working}
            >×</button>

            <div className="platform-breadcrumb">BACKUP CONFIGURATION</div>
            <h2>Perform a Backup</h2>
            <p className="backup-modal-intro">Select which components you want to include in this backup.</p>

            <div className="backup-modal-options">
              {options.map(option => (
                <label
                  key={option.key}
                  className={`backup-modal-option ${selection[option.key] ? 'selected' : ''}`}
                >
                  <input
                    type="checkbox"
                    checked={selection[option.key]}
                    onChange={() => toggle(option.key)}
                    disabled={working}
                  />
                  <span className="backup-choice-icon">{option.icon}</span>
                  <span className="backup-choice-copy">
                    <strong>{option.title}</strong>
                    <small>{option.desc}</small>
                  </span>
                  <span className="backup-option-check">{selection[option.key] ? '✓' : ''}</span>
                </label>
              ))}
            </div>

            <label className="backup-compress-option">
              <input
                type="checkbox"
                checked={selection.compress}
                onChange={() => toggle('compress')}
                disabled={working}
              />
              <span>
                <strong>Compress backup files</strong>
                <small>Save file backups in compressed archives.</small>
              </span>
            </label>

            <div className="backup-selected-summary">
              Selected: {options.filter(o => selection[o.key]).map(o => o.title).join(', ') || 'None'}
            </div>

            <div className="backup-modal-actions">
              <button className="platform-secondary-btn" onClick={() => setShowOptions(false)} disabled={working}>
                Cancel
              </button>
              <button
                className="platform-primary-btn"
                onClick={performBackup}
                disabled={working || !options.some(o => selection[o.key])}
              >
                {working ? 'Performing Backup…' : 'Start Backup'}
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="platform-alert platform-alert-info">
        <strong>Central site:</strong> Backups are created for the central Netryx site. Separately hosted tenant sites require their own backups. Restore is not enabled.
      </div>
    </div>
  )
}
