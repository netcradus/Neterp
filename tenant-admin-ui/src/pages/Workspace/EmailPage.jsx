import { useEffect, useMemo, useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { Modal } from '../../components/Modal'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet, apiPost } from '../../services/api'

function stripHtml(raw) {
  return String(raw || '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim()
}

function readFileBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result || ''))
    reader.onerror = () => reject(new Error('Failed to read selected file.'))
    reader.readAsDataURL(file)
  })
}

export function EmailPage({ notify, initialEmailId = '', onClearRouteParam, onUnreadChange }) {
  const [folder, setFolder] = useState('inbox')
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [selectedEmail, setSelectedEmail] = useState(null)
  const [loadingDetail, setLoadingDetail] = useState(false)

  const [composeOpen, setComposeOpen] = useState(false)
  const [compose, setCompose] = useState({ recipients: '', cc: '', bcc: '', subject: '', content: '', in_reply_to: '' })
  const [composeFiles, setComposeFiles] = useState([])
  const [sending, setSending] = useState(false)
  const [composeError, setComposeError] = useState('')

  const [configOpen, setConfigOpen] = useState(false)
  const [savingConfig, setSavingConfig] = useState(false)
  const [configError, setConfigError] = useState('')
  const [configForm, setConfigForm] = useState({
    email_id: '',
    smtp_server: '',
    smtp_port: '587',
    enable_outgoing: true,
    use_tls: true,
    use_ssl_for_outgoing: false,
    enable_incoming: false,
    email_server: '',
    incoming_port: '993',
    use_imap: true,
    use_ssl: true,
    password: '',
  })
  const [syncing, setSyncing] = useState(false)

  useEffect(() => {
    const t = setTimeout(() => setDebouncedSearch(search.trim()), 250)
    return () => clearTimeout(t)
  }, [search])

  const statusQuery = useAsyncData(
    () => apiGet('netryx.tenant_api.communication.get_email_status'),
    [],
  )
  const listQuery = useAsyncData(
    () =>
      apiGet('netryx.tenant_api.communication.list_emails', {
        folder,
        search: debouncedSearch,
        limit: 50,
      }),
    [folder, debouncedSearch],
  )

  const emailStatus = statusQuery.data || {}
  const rows = useMemo(() => listQuery.data?.rows || [], [listQuery.data])
  const isAdmin = Boolean(emailStatus.is_admin)
  const outgoingReady = Boolean(emailStatus.outgoing_ready)
  const incomingReady = Boolean(emailStatus.incoming_ready)
  const canSend = Boolean(emailStatus.can_send)

  const openEmail = async (name) => {
    if (!name) return
    setLoadingDetail(true)
    try {
      const detail = await apiGet('netryx.tenant_api.communication.get_email_detail', { name })
      setSelectedEmail(detail)
      listQuery.reload()
      onUnreadChange?.()
    } catch (err) {
      notify?.(err?.message || 'Unable to open email.', 'error')
    } finally {
      setLoadingDetail(false)
    }
  }

  useEffect(() => {
    if (!initialEmailId) return undefined
    let active = true
    Promise.resolve().then(() => {
      if (!active) return
      openEmail(initialEmailId)
      onClearRouteParam?.()
    })
    return () => { active = false }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialEmailId, onClearRouteParam])

  const openConfigModal = () => {
    const acct = emailStatus.account || {}
    setConfigForm({
      email_id: acct.email_id || '',
      smtp_server: acct.smtp_server || '',
      smtp_port: acct.smtp_port || '587',
      enable_outgoing: acct.enable_outgoing !== undefined ? Boolean(acct.enable_outgoing) : true,
      use_tls: acct.use_tls !== undefined ? Boolean(acct.use_tls) : true,
      use_ssl_for_outgoing: Boolean(acct.use_ssl_for_outgoing),
      enable_incoming: Boolean(acct.enable_incoming),
      email_server: acct.email_server || '',
      incoming_port: acct.incoming_port || '993',
      use_imap: acct.use_imap !== undefined ? Boolean(acct.use_imap) : true,
      use_ssl: acct.use_ssl !== undefined ? Boolean(acct.use_ssl) : true,
      password: '',
    })
    setConfigError('')
    setConfigOpen(true)
  }

  const handleSaveConfig = async (e) => {
    e.preventDefault()
    setConfigError('')
    setSavingConfig(true)
    try {
      await apiPost('netryx.tenant_api.communication.save_email_account_settings', {
        ...configForm,
        enable_outgoing: configForm.enable_outgoing ? 1 : 0,
        use_tls: configForm.use_tls ? 1 : 0,
        use_ssl_for_outgoing: configForm.use_ssl_for_outgoing ? 1 : 0,
        enable_incoming: configForm.enable_incoming ? 1 : 0,
        use_imap: configForm.use_imap ? 1 : 0,
        use_ssl: configForm.use_ssl ? 1 : 0,
      })
      setConfigOpen(false)
      setConfigForm((prev) => ({ ...prev, password: '' }))
      notify?.('Email account settings saved.', 'success')
      statusQuery.reload()
    } catch (err) {
      setConfigError(err?.message || 'Unable to save email settings.')
    } finally {
      setSavingConfig(false)
    }
  }

  const handleSyncInbox = async () => {
    setSyncing(true)
    try {
      const res = await apiPost('netryx.tenant_api.communication.sync_incoming_emails', {})
      notify?.(res?.message || 'Sync complete.', res?.synced ? 'success' : 'info')
      listQuery.reload()
    } catch (err) {
      notify?.(err?.message || 'Unable to sync inbox.', 'error')
    } finally {
      setSyncing(false)
    }
  }

  const openCompose = (preset = {}) => {
    setCompose({
      recipients: preset.recipients || '',
      cc: preset.cc || '',
      bcc: '',
      subject: preset.subject || '',
      content: preset.content || '',
      in_reply_to: preset.in_reply_to || '',
    })
    setComposeFiles([])
    setComposeError('')
    setComposeOpen(true)
  }

  const handleSend = async (e) => {
    e.preventDefault()
    setComposeError('')
    setSending(true)
    try {
      const encoded = await Promise.all(
        composeFiles.map(async (f) => ({
          file_name: f.name,
          content_base64: await readFileBase64(f),
        })),
      )
      await apiPost('netryx.tenant_api.communication.send_email', {
        recipients: compose.recipients,
        cc: compose.cc,
        bcc: compose.bcc,
        subject: compose.subject,
        content: compose.content,
        in_reply_to: compose.in_reply_to || null,
        attachments: JSON.stringify(encoded),
      })
      notify?.('Email sent via SMTP.', 'success')
      setComposeOpen(false)
      setFolder('sent')
      listQuery.reload()
    } catch (err) {
      setComposeError(err?.message || 'Unable to send email.')
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">Workspace / Email</div>
          <h1>Business Email</h1>
          <p className="nx-muted">Integrated Frappe Email Account inbox, sent log, and SMTP/IMAP messaging.</p>
        </div>
        <div className="nx-row-actions" style={{ flexWrap: 'wrap' }}>
          {isAdmin ? (
            <button type="button" className="nx-btn" onClick={openConfigModal}>
              Email Settings
            </button>
          ) : null}
          <button type="button" className="nx-btn" disabled={syncing} onClick={handleSyncInbox}>
            {syncing ? 'Syncing...' : 'Sync Inbox'}
          </button>
          {canSend ? (
            <button type="button" className="nx-btn nx-btn-primary" onClick={() => openCompose()}>
              <Icon name="plus" size={16} />
              Compose
            </button>
          ) : null}
        </div>
      </div>

      {!statusQuery.loading && (!outgoingReady || !incomingReady) ? (
        <div className="nx-info-box" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <strong>Email provider configuration incomplete.</strong>{' '}
            <span className="nx-muted">
              Missing: {(emailStatus.missing_fields || ['SMTP / IMAP credentials']).join(', ')}. Real delivery is disabled until configured (no fake sending).
            </span>
          </div>
          {isAdmin ? (
            <button type="button" className="nx-btn nx-btn-sm nx-btn-primary" onClick={openConfigModal}>
              Configure SMTP / IMAP
            </button>
          ) : null}
        </div>
      ) : null}

      <div className="nx-comm-layout">
        <aside className="nx-card nx-comm-sidebar">
          <div className="nx-row-actions" style={{ marginBottom: 10 }}>
            <button
              type="button"
              className={`nx-btn nx-btn-sm nx-flex-1${folder === 'inbox' ? ' nx-btn-primary' : ''}`}
              onClick={() => { setFolder('inbox'); setSelectedEmail(null) }}
            >
              Inbox
            </button>
            <button
              type="button"
              className={`nx-btn nx-btn-sm nx-flex-1${folder === 'sent' ? ' nx-btn-primary' : ''}`}
              onClick={() => { setFolder('sent'); setSelectedEmail(null) }}
            >
              Sent
            </button>
          </div>
          <div className="nx-search-box" style={{ marginBottom: 10 }}>
            <Icon name="search" size={16} />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search subject or email..."
            />
          </div>

          {listQuery.loading ? (
            <div className="nx-muted" style={{ fontSize: 13 }}>Loading emails...</div>
          ) : listQuery.error ? (
            <div className="nx-error-banner">{listQuery.error}</div>
          ) : rows.length === 0 ? (
            <div className="nx-muted" style={{ fontSize: 12.5 }}>No emails in {folder}.</div>
          ) : (
            <div className="nx-comm-list">
              {rows.map((r) => (
                <button
                  key={r.name}
                  type="button"
                  className={`nx-comm-item${selectedEmail?.name === r.name ? ' is-active' : ''}`}
                  onClick={() => openEmail(r.name)}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 6 }}>
                    <strong style={{ fontSize: 13, fontWeight: r.seen ? 500 : 700 }}>{r.subject}</strong>
                    {r.has_attachment ? <span>📎</span> : null}
                  </div>
                  <div className="nx-cell-sub">{folder === 'inbox' ? r.sender_full_name : r.recipients}</div>
                  <div className="nx-cell-sub">{String(r.communication_date || '').slice(0, 16)}</div>
                </button>
              ))}
            </div>
          )}
        </aside>

        <section className="nx-card nx-comm-main">
          {loadingDetail ? (
            <div className="nx-loading-box">Loading email...</div>
          ) : !selectedEmail ? (
            <EmptyState
              title="Select an email"
              description="Choose a message from Inbox or Sent, or compose a new business email."
            />
          ) : (
            <>
              <div className="nx-comm-header">
                <div>
                  <h2 style={{ margin: 0, fontSize: 17 }}>{selectedEmail.subject}</h2>
                  <div className="nx-cell-sub">From: {selectedEmail.sender_full_name} ({selectedEmail.sender})</div>
                  <div className="nx-cell-sub">To: {selectedEmail.recipients}</div>
                  {selectedEmail.cc ? <div className="nx-cell-sub">CC: {selectedEmail.cc}</div> : null}
                  {selectedEmail.bcc ? <div className="nx-cell-sub">BCC: {selectedEmail.bcc}</div> : null}
                  <div className="nx-cell-sub">{selectedEmail.communication_date}</div>
                </div>
                <div className="nx-row-actions">
                  <StatusBadge status={selectedEmail.status} />
                  {canSend ? (
                    <>
                      <button
                        type="button"
                        className="nx-btn nx-btn-sm"
                        onClick={() =>
                          openCompose({
                            recipients: selectedEmail.sender,
                            subject: selectedEmail.subject.startsWith('Re:') ? selectedEmail.subject : `Re: ${selectedEmail.subject}`,
                            in_reply_to: selectedEmail.name,
                            content: `\n\n--- Original Message ---\n${stripHtml(selectedEmail.content)}`,
                          })
                        }
                      >
                        Reply
                      </button>
                      <button
                        type="button"
                        className="nx-btn nx-btn-sm"
                        onClick={() =>
                          openCompose({
                            subject: selectedEmail.subject.startsWith('Fwd:') ? selectedEmail.subject : `Fwd: ${selectedEmail.subject}`,
                            content: `\n\n--- Forwarded Message ---\nFrom: ${selectedEmail.sender}\n${stripHtml(selectedEmail.content)}`,
                          })
                        }
                      >
                        Forward
                      </button>
                    </>
                  ) : null}
                </div>
              </div>
              <div style={{ whiteSpace: 'pre-wrap', padding: '14px 0', lineHeight: 1.6, fontSize: 13.5 }}>
                {stripHtml(selectedEmail.content)}
              </div>
              {(selectedEmail.attachments || []).length > 0 ? (
                <div style={{ borderTop: '1px solid var(--nx-border)', paddingTop: 10 }}>
                  <strong style={{ fontSize: 12.5 }}>Attachments</strong>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, marginTop: 6 }}>
                    {selectedEmail.attachments.map((att) => (
                      <a
                        key={att.name}
                        href={`/api/method/netryx.tenant_api.communication.download_email_attachment?file_id=${encodeURIComponent(att.name)}`}
                        className="nx-link"
                      >
                        📎 {att.file_name}
                      </a>
                    ))}
                  </div>
                </div>
              ) : null}
            </>
          )}
        </section>
      </div>

      <Modal open={composeOpen} onClose={() => setComposeOpen(false)} title="Compose Email">
        <form onSubmit={handleSend} className="nx-form">
          {composeError ? <div className="nx-error-banner">{composeError}</div> : null}
          {!outgoingReady ? (
            <div className="nx-info-box" style={{ fontSize: 12.5 }}>
              Outgoing SMTP is not configured yet. Submitting will report the configuration requirement rather than faking delivery.
            </div>
          ) : null}
          <label className="nx-field">
            <span>To *</span>
            <input type="text" required value={compose.recipients} onChange={(e) => setCompose({ ...compose, recipients: e.target.value })} placeholder="alice@company.com, bob@company.com" />
          </label>
          <div className="nx-form-grid">
            <label className="nx-field">
              <span>CC</span>
              <input type="text" value={compose.cc} onChange={(e) => setCompose({ ...compose, cc: e.target.value })} placeholder="Optional CC emails" />
            </label>
            <label className="nx-field">
              <span>BCC</span>
              <input type="text" value={compose.bcc} onChange={(e) => setCompose({ ...compose, bcc: e.target.value })} placeholder="Optional BCC emails" />
            </label>
          </div>
          <label className="nx-field">
            <span>Subject *</span>
            <input type="text" required maxLength={240} value={compose.subject} onChange={(e) => setCompose({ ...compose, subject: e.target.value })} />
          </label>
          <label className="nx-field">
            <span>Message *</span>
            <textarea rows={6} required value={compose.content} onChange={(e) => setCompose({ ...compose, content: e.target.value })} />
          </label>
          <label className="nx-field">
            <span>Attachments</span>
            <input type="file" multiple onChange={(e) => setComposeFiles(Array.from(e.target.files || []))} />
          </label>
          <div className="nx-modal-foot">
            <button type="button" className="nx-btn" onClick={() => setComposeOpen(false)}>Cancel</button>
            <button type="submit" className="nx-btn nx-btn-primary" disabled={sending}>
              {sending ? 'Sending...' : 'Send Email'}
            </button>
          </div>
        </form>
      </Modal>

      <Modal open={configOpen} onClose={() => setConfigOpen(false)} title="Email Account Settings (SMTP / IMAP)" subtitle="Credentials are stored securely server-side and never returned to the browser.">
        <form onSubmit={handleSaveConfig} className="nx-form">
          {configError ? <div className="nx-error-banner">{configError}</div> : null}
          <label className="nx-field">
            <span>Sender Email Address *</span>
            <input type="email" required value={configForm.email_id} onChange={(e) => setConfigForm({ ...configForm, email_id: e.target.value })} placeholder="noreply@yourcompany.com" />
          </label>
          <label className="nx-field">
            <span>Password / App Password (write-only)</span>
            <input type="password" autoComplete="new-password" value={configForm.password} onChange={(e) => setConfigForm({ ...configForm, password: e.target.value })} placeholder="Leave blank to keep existing password" />
          </label>
          <div className="nx-form-grid">
            <label className="nx-field">
              <span>SMTP Server</span>
              <input type="text" value={configForm.smtp_server} onChange={(e) => setConfigForm({ ...configForm, smtp_server: e.target.value })} placeholder="smtp.gmail.com" />
            </label>
            <label className="nx-field">
              <span>SMTP Port</span>
              <input type="number" value={configForm.smtp_port} onChange={(e) => setConfigForm({ ...configForm, smtp_port: e.target.value })} />
            </label>
          </div>
          <div className="nx-row-actions" style={{ flexWrap: 'wrap' }}>
            <label className="nx-checkbox"><input type="checkbox" checked={configForm.enable_outgoing} onChange={(e) => setConfigForm({ ...configForm, enable_outgoing: e.target.checked })} /><span>Enable Outgoing SMTP</span></label>
            <label className="nx-checkbox"><input type="checkbox" checked={configForm.use_tls} onChange={(e) => setConfigForm({ ...configForm, use_tls: e.target.checked })} /><span>Use TLS</span></label>
            <label className="nx-checkbox"><input type="checkbox" checked={configForm.use_ssl_for_outgoing} onChange={(e) => setConfigForm({ ...configForm, use_ssl_for_outgoing: e.target.checked })} /><span>Use SSL</span></label>
          </div>
          <div className="nx-form-grid">
            <label className="nx-field">
              <span>IMAP Server</span>
              <input type="text" value={configForm.email_server} onChange={(e) => setConfigForm({ ...configForm, email_server: e.target.value })} placeholder="imap.gmail.com" />
            </label>
            <label className="nx-field">
              <span>IMAP Port</span>
              <input type="number" value={configForm.incoming_port} onChange={(e) => setConfigForm({ ...configForm, incoming_port: e.target.value })} />
            </label>
          </div>
          <div className="nx-row-actions" style={{ flexWrap: 'wrap' }}>
            <label className="nx-checkbox"><input type="checkbox" checked={configForm.enable_incoming} onChange={(e) => setConfigForm({ ...configForm, enable_incoming: e.target.checked })} /><span>Enable Incoming IMAP</span></label>
            <label className="nx-checkbox"><input type="checkbox" checked={configForm.use_imap} onChange={(e) => setConfigForm({ ...configForm, use_imap: e.target.checked })} /><span>Use IMAP</span></label>
            <label className="nx-checkbox"><input type="checkbox" checked={configForm.use_ssl} onChange={(e) => setConfigForm({ ...configForm, use_ssl: e.target.checked })} /><span>Use SSL</span></label>
          </div>
          <div className="nx-modal-foot">
            <button type="button" className="nx-btn" onClick={() => setConfigOpen(false)}>Cancel</button>
            <button type="submit" className="nx-btn nx-btn-primary" disabled={savingConfig}>
              {savingConfig ? 'Saving...' : 'Save Settings'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
