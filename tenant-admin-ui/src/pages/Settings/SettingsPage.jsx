import { useState } from 'react'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet, apiPost } from '../../services/api'

export function SettingsPage({ notify, onBrandingUpdated }) {
  const { data, setData, loading, error, reload } = useAsyncData(
    () => apiGet('netryx.tenant_api.settings.get_settings'),
    [],
  )

  const [draftProfile, setDraftProfile] = useState(null)
  const [draftConfig, setDraftConfig] = useState(null)
  const [saving, setSaving] = useState(false)

  const profile = draftProfile ?? data?.profile
  const config = draftConfig ?? data?.config

  if (loading || !profile || !config) {
    return (
      <div className="nx-page">
        <div className="nx-loading-box">Loading tenant settings...</div>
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

  const options = data?.options || {
    countries: [],
    languages: [],
    timezones: ['UTC'],
    date_formats: ['dd-mm-yyyy', 'yyyy-mm-dd'],
    time_formats: ['HH:mm:ss', 'HH:mm'],
  }

  const updateProfile = (key, value) => setDraftProfile({ ...profile, [key]: value })
  const updateConfig = (key, value) => setDraftConfig({ ...config, [key]: value })

  const handleSubmit = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      const updated = await apiPost('netryx.tenant_api.settings.save_settings', {
        profile,
        config,
      })
      setData((prev) => ({ ...(prev || {}), profile: updated.profile, config: updated.config }))
      setDraftProfile(null)
      setDraftConfig(null)
      onBrandingUpdated?.({ business_name: updated.profile.business_name })
      notify('Tenant settings saved.', 'success')
    } catch (err) {
      notify(err.message || 'Unable to save tenant settings.', 'error')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">Organization / Settings</div>
          <h1>Tenant Settings</h1>
          <p className="nx-muted">
            Manage your organization profile, contact details, address, and regional defaults.
          </p>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="nx-stack">
        <section className="nx-card">
          <h2>Organization Profile</h2>
          <div className="nx-form-grid">
            <label className="nx-field">
              <span>Business Name *</span>
              <input
                type="text"
                required
                value={profile.business_name}
                onChange={(e) => updateProfile('business_name', e.target.value)}
              />
            </label>
            <label className="nx-field">
              <span>Legal Entity Name</span>
              <input
                type="text"
                value={profile.legal_name}
                onChange={(e) => updateProfile('legal_name', e.target.value)}
              />
            </label>
            <label className="nx-field">
              <span>Industry / Sector</span>
              <input
                type="text"
                value={profile.industry}
                onChange={(e) => updateProfile('industry', e.target.value)}
              />
            </label>
            <label className="nx-field">
              <span>Website</span>
              <input
                type="url"
                value={profile.website}
                onChange={(e) => updateProfile('website', e.target.value)}
                placeholder="https://example.com"
              />
            </label>
          </div>
          <label className="nx-field">
            <span>Organization Description</span>
            <textarea
              rows={3}
              value={profile.description}
              onChange={(e) => updateProfile('description', e.target.value)}
            />
          </label>
        </section>

        <section className="nx-card">
          <h2>Contact &amp; Address</h2>
          <div className="nx-form-grid">
            <label className="nx-field">
              <span>Contact Email</span>
              <input
                type="email"
                value={profile.email}
                onChange={(e) => updateProfile('email', e.target.value)}
              />
            </label>
            <label className="nx-field">
              <span>Contact Phone</span>
              <input
                type="text"
                value={profile.phone}
                onChange={(e) => updateProfile('phone', e.target.value)}
              />
            </label>
            <label className="nx-field">
              <span>Address Line 1</span>
              <input
                type="text"
                value={profile.address_line1}
                onChange={(e) => updateProfile('address_line1', e.target.value)}
              />
            </label>
            <label className="nx-field">
              <span>Address Line 2</span>
              <input
                type="text"
                value={profile.address_line2}
                onChange={(e) => updateProfile('address_line2', e.target.value)}
              />
            </label>
            <label className="nx-field">
              <span>City</span>
              <input
                type="text"
                value={profile.city}
                onChange={(e) => updateProfile('city', e.target.value)}
              />
            </label>
            <label className="nx-field">
              <span>State / Province</span>
              <input
                type="text"
                value={profile.state}
                onChange={(e) => updateProfile('state', e.target.value)}
              />
            </label>
            <label className="nx-field">
              <span>Postal Code</span>
              <input
                type="text"
                value={profile.pincode}
                onChange={(e) => updateProfile('pincode', e.target.value)}
              />
            </label>
            <label className="nx-field">
              <span>Country</span>
              <select
                value={profile.country}
                onChange={(e) => updateProfile('country', e.target.value)}
              >
                <option value="">Select country</option>
                {options.countries.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </section>

        <section className="nx-card">
          <h2>Regional Configuration</h2>
          <div className="nx-form-grid">
            <label className="nx-field">
              <span>Time Zone</span>
              <select
                value={config.time_zone}
                onChange={(e) => updateConfig('time_zone', e.target.value)}
              >
                {options.timezones.map((tz) => (
                  <option key={tz} value={tz}>
                    {tz}
                  </option>
                ))}
              </select>
            </label>
            <label className="nx-field">
              <span>Default Language</span>
              <select
                value={config.language}
                onChange={(e) => updateConfig('language', e.target.value)}
              >
                {options.languages.map((lang) => (
                  <option key={lang.code} value={lang.code}>
                    {lang.name} ({lang.code})
                  </option>
                ))}
              </select>
            </label>
            <label className="nx-field">
              <span>Date Format</span>
              <select
                value={config.date_format}
                onChange={(e) => updateConfig('date_format', e.target.value)}
              >
                {options.date_formats.map((df) => (
                  <option key={df} value={df}>
                    {df}
                  </option>
                ))}
              </select>
            </label>
            <label className="nx-field">
              <span>Time Format</span>
              <select
                value={config.time_format}
                onChange={(e) => updateConfig('time_format', e.target.value)}
              >
                {options.time_formats.map((tf) => (
                  <option key={tf} value={tf}>
                    {tf}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </section>

        <div className="nx-form-actions">
          <button type="submit" className="nx-btn nx-btn-primary" disabled={saving}>
            {saving ? 'Saving Settings...' : 'Save Settings'}
          </button>
        </div>
      </form>
    </div>
  )
}
