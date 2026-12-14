import { useState } from 'react'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet, apiPost, uploadBrandingAsset } from '../../services/api'

const DEFAULT_BRANDING = {
  business_name: 'Netryx Workspace',
  logo: '',
  favicon: '',
  primary_color: '#FD7004',
  secondary_color: '#171717',
}

export function BrandingPage({ notify, theme, onToggleTheme, onBrandingUpdated }) {
  const { data, setData, loading, error, reload } = useAsyncData(
    () => apiGet('netryx.tenant_api.branding.get_branding'),
    [],
  )

  const [draftForm, setDraftForm] = useState(null)
  const [saving, setSaving] = useState(false)
  const [uploading, setUploading] = useState('')

  const form = draftForm ?? {
    business_name: data?.business_name || DEFAULT_BRANDING.business_name,
    logo: data?.logo || '',
    favicon: data?.favicon || '',
    primary_color: data?.primary_color || DEFAULT_BRANDING.primary_color,
    secondary_color: data?.secondary_color || DEFAULT_BRANDING.secondary_color,
  }
  const setForm = (next) =>
    setDraftForm((prev) => (typeof next === 'function' ? next(prev ?? form) : next))

  if (loading) {
    return (
      <div className="nx-page">
        <div className="nx-loading-box">Loading branding configuration...</div>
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

  const handleFileChange = async (kind, file) => {
    if (!file) return
    setUploading(kind)
    try {
      const res = await uploadBrandingAsset(kind, file)
      const next = res.branding || { ...form, [kind]: res.file_url }
      setData(next)
      setDraftForm(null)
      onBrandingUpdated?.(next)
      notify(`${kind === 'logo' ? 'Organization logo' : 'Favicon'} uploaded.`, 'success')
    } catch (err) {
      notify(err.message || 'File upload failed.', 'error')
    } finally {
      setUploading('')
    }
  }

  const handleSave = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      const updated = await apiPost('netryx.tenant_api.branding.save_branding', form)
      setData(updated)
      setDraftForm(null)
      onBrandingUpdated?.(updated)
      notify('Branding saved.', 'success')
    } catch (err) {
      notify(err.message || 'Unable to save branding.', 'error')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">Organization / Branding</div>
          <h1>Branding &amp; Appearance</h1>
          <p className="nx-muted">
            Customize your organization logo, favicon, theme colors, and workspace identity.
          </p>
        </div>
      </div>

      <div className="nx-two-col">
        <form onSubmit={handleSave} className="nx-card nx-form">
          <h2>Brand Identity</h2>

          <label className="nx-field">
            <span>Organization Name *</span>
            <input
              type="text"
              required
              value={form.business_name}
              onChange={(e) => setForm({ ...form, business_name: e.target.value })}
            />
          </label>

          <div className="nx-form-grid">
            <div className="nx-field">
              <span>Organization Logo (PNG, JPG, WEBP)</span>
              <input
                type="file"
                accept=".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp"
                disabled={uploading === 'logo'}
                onChange={(e) => handleFileChange('logo', e.target.files?.[0])}
              />
              <div className="nx-asset-preview">
                {form.logo ? (
                  <img src={form.logo} alt="Organization logo" />
                ) : (
                  <span className="nx-muted">No custom logo uploaded</span>
                )}
              </div>
              {form.logo ? (
                <button
                  type="button"
                  className="nx-btn nx-btn-sm"
                  onClick={() => setForm({ ...form, logo: '' })}
                >
                  Remove Logo
                </button>
              ) : null}
            </div>

            <div className="nx-field">
              <span>Favicon (PNG, ICO)</span>
              <input
                type="file"
                accept=".png,.ico,image/png,image/x-icon"
                disabled={uploading === 'favicon'}
                onChange={(e) => handleFileChange('favicon', e.target.files?.[0])}
              />
              <div className="nx-asset-preview">
                {form.favicon ? (
                  <img src={form.favicon} alt="Favicon" className="nx-favicon-img" />
                ) : (
                  <span className="nx-muted">No custom favicon uploaded</span>
                )}
              </div>
              {form.favicon ? (
                <button
                  type="button"
                  className="nx-btn nx-btn-sm"
                  onClick={() => setForm({ ...form, favicon: '' })}
                >
                  Remove Favicon
                </button>
              ) : null}
            </div>
          </div>

          <div className="nx-form-grid">
            <label className="nx-field">
              <span>Primary Accent Color</span>
              <div className="nx-color-input">
                <input
                  type="color"
                  value={form.primary_color}
                  onChange={(e) => setForm({ ...form, primary_color: e.target.value })}
                />
                <input
                  type="text"
                  value={form.primary_color}
                  onChange={(e) => setForm({ ...form, primary_color: e.target.value })}
                  pattern="^#[0-9A-Fa-f]{6}$"
                />
              </div>
            </label>

            <label className="nx-field">
              <span>Secondary / Sidebar Color</span>
              <div className="nx-color-input">
                <input
                  type="color"
                  value={form.secondary_color}
                  onChange={(e) => setForm({ ...form, secondary_color: e.target.value })}
                />
                <input
                  type="text"
                  value={form.secondary_color}
                  onChange={(e) => setForm({ ...form, secondary_color: e.target.value })}
                  pattern="^#[0-9A-Fa-f]{6}$"
                />
              </div>
            </label>
          </div>

          <div className="nx-field">
            <span>Workspace Theme Mode</span>
            <div className="nx-row-actions">
              <button
                type="button"
                className={`nx-btn${theme === 'light' ? ' nx-btn-primary' : ''}`}
                onClick={() => theme !== 'light' && onToggleTheme()}
              >
                Light Mode
              </button>
              <button
                type="button"
                className={`nx-btn${theme === 'dark' ? ' nx-btn-primary' : ''}`}
                onClick={() => theme !== 'dark' && onToggleTheme()}
              >
                Dark Mode
              </button>
            </div>
          </div>

          <div className="nx-modal-foot">
            <button type="submit" className="nx-btn nx-btn-primary" disabled={saving}>
              {saving ? 'Saving Branding...' : 'Save Branding'}
            </button>
          </div>
        </form>

        <section className="nx-card">
          <h2>Live Branding Preview</h2>
          <p className="nx-muted">Instant preview of your workspace identity</p>

          <div
            className="nx-brand-preview"
            style={{
              '--preview-primary': form.primary_color,
              '--preview-secondary': form.secondary_color,
            }}
          >
            <div className="nx-preview-sidebar">
              <div className="nx-preview-logo">
                <img
                  src={form.logo || '/assets/netryx/images/netryx-icon-512.png'}
                  alt=""
                />
                <strong>{form.business_name || 'Your Business'}</strong>
              </div>
              <div className="nx-preview-nav-item is-on">Dashboard</div>
              <div className="nx-preview-nav-item">Users</div>
              <div className="nx-preview-nav-item">Workflows</div>
            </div>
            <div className="nx-preview-main">
              <div className="nx-preview-header">
                <span>Tenant Admin</span>
                <span className="nx-preview-btn">Primary Action</span>
              </div>
              <div className="nx-preview-card">
                <small>Primary Accent</small>
                <strong>{form.primary_color}</strong>
              </div>
              <div className="nx-preview-card">
                <small>Sidebar Surface</small>
                <strong>{form.secondary_color}</strong>
              </div>
            </div>
          </div>
        </section>
      </div>
    </div>
  )
}
