import { useEffect, useMemo, useRef, useState } from 'react'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { EmptyState } from '../../components/EmptyState'
import { StatusBadge } from '../../components/StatusBadge'
import { apiGet, apiPost } from '../../services/api'
import './customization.css'

const RPC = 'netryx.customization.api'
const FORM_TYPES = [
  'Netryx Customer',
  'Netryx Supplier',
  'Netryx Item',
  'Netryx Warehouse',
  'Netryx Stock Transfer',
  'Netryx Stock Adjustment',
]
const FIELD_TYPES = ['Data', 'Small Text', 'Long Text', 'Int', 'Float', 'Currency', 'Date', 'Datetime', 'Check', 'Select', 'Link']
const TEXT_CAPABLE_FIELDTYPES = ['Data', 'Small Text', 'Long Text']
// Mirrors backend VALIDATION_TYPE_FIELDTYPES in netryx/customization/field_validation.py.
const VALIDATION_TYPE_FIELDTYPES = {
  none: FIELD_TYPES,
  email: TEXT_CAPABLE_FIELDTYPES,
  phone: TEXT_CAPABLE_FIELDTYPES,
  url: TEXT_CAPABLE_FIELDTYPES,
  numeric: [...TEXT_CAPABLE_FIELDTYPES, 'Int', 'Float', 'Currency'],
  integer: [...TEXT_CAPABLE_FIELDTYPES, 'Int'],
  decimal: [...TEXT_CAPABLE_FIELDTYPES, 'Float', 'Currency'],
  date: [...TEXT_CAPABLE_FIELDTYPES, 'Date'],
  alphanumeric: TEXT_CAPABLE_FIELDTYPES,
  tax_id: TEXT_CAPABLE_FIELDTYPES,
  custom_regex: TEXT_CAPABLE_FIELDTYPES,
}
const EMPTY_FIELDS = []
const EMPTY_PAYLOAD = (doctype) => ({ doctype, tabs: [], sections: [], overrides: [], custom_fields: [], layout: {} })

function clonePayload(data, doctype) {
  const source = data?.edit_payload || EMPTY_PAYLOAD(doctype)
  return JSON.parse(JSON.stringify({ ...EMPTY_PAYLOAD(doctype), ...source, doctype }))
}

function makeKey(value, prefix) {
  const slug = value
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .slice(0, 40)
  return `${prefix}${slug || 'section'}`
}

function parseOptions(value) {
  return String(value || '')
    .split(/\r?\n|,/)
    .map((item) => item.trim())
    .filter(Boolean)
}

function customizationApiError(error, fallback) {
  if (error?.payload?.exc_type === 'SessionExpired' && !window.location.pathname.startsWith('/login')) {
    const redirectTarget = `${window.location.pathname}${window.location.hash || ''}`
    window.location.href = `/login?redirect-to=${encodeURIComponent(redirectTarget)}`
    return new Error('Session expired. Redirecting to login...')
  }
  if (error?.status === 403 || ['PermissionError', 'DoesNotExistError'].includes(error?.payload?.exc_type)) {
    return new Error(fallback)
  }
  const safeMessage = String(error?.message || fallback)
    .replace(/<[^>]*>/g, ' ')
    .replace(/&nbsp;/gi, ' ')
    .replace(/&amp;/gi, '&')
    .replace(/&lt;/gi, '<')
    .replace(/&gt;/gi, '>')
    .replace(/&quot;/gi, '"')
    .replace(/&#39;|&apos;/gi, "'")
    .replace(/<[^>]*>/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
  return new Error(safeMessage || fallback)
}

function mergePreview(fields, payload) {
  const overrides = new Map((payload.overrides || []).map((item) => [item.fieldname, item]))
  const base = fields.map((field) => {
    const override = overrides.get(field.fieldname) || {}
    return {
      ...field,
      label: override.label ?? field.label,
      hidden: override.hidden ?? field.hidden,
      reqd: Boolean(field.base_reqd || override.reqd || field.reqd),
      read_only: Boolean(field.read_only || override.read_only),
      default: override.default ?? field.default,
      tab_key: override.tab_key || '',
      section_key: override.section_key || '',
      is_custom: false,
    }
  })
  const custom = (payload.custom_fields || []).map((field) => ({
    ...field,
    fieldname: field.field_key,
    is_custom: true,
  }))
  return [...base, ...custom].sort((a, b) => Number(a.sort_order || 0) - Number(b.sort_order || 0))
}

export function CustomizationPage({ notify, canManage }) {
  const [doctype, setDoctype] = useState(FORM_TYPES[0])
  const [data, setData] = useState(null)
  const [history, setHistory] = useState([])
  const [draft, setDraft] = useState(() => EMPTY_PAYLOAD(FORM_TYPES[0]))
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [historyError, setHistoryError] = useState('')
  const [saving, setSaving] = useState(false)
  const [restoreVersion, setRestoreVersion] = useState(null)
  const [addFieldName, setAddFieldName] = useState('')
  const [newTabLabel, setNewTabLabel] = useState('')
  const [newSectionLabel, setNewSectionLabel] = useState('')
  const [validationRegistry, setValidationRegistry] = useState(null)
  const [registryError, setRegistryError] = useState('')
  const [registryLoading, setRegistryLoading] = useState(false)
  const requestId = useRef(0)
  const registryRequestId = useRef(0)

  const loadValidationRegistry = async () => {
    const id = ++registryRequestId.current
    setRegistryLoading(true)
    setRegistryError('')
    try {
      const res = await apiGet(`${RPC}.get_validation_registry`)
      if (id !== registryRequestId.current) return
      if (!res || typeof res !== 'object' || !Array.isArray(res.countries)) {
        throw new Error('Validation registry response was incomplete.')
      }
      setValidationRegistry(res)
    } catch (err) {
      if (id !== registryRequestId.current) return
      setValidationRegistry(null)
      setRegistryError(customizationApiError(err, 'Unable to load validation registry.').message)
    } finally {
      if (id === registryRequestId.current) setRegistryLoading(false)
    }
  }

  const reload = async (target = doctype) => {
    const id = ++requestId.current
    setLoading(true)
    setLoadError('')
    setHistoryError('')
    try {
      const results = await Promise.allSettled([
        apiGet(`${RPC}.get_form_customization`, { doctype: target }),
        apiGet(`${RPC}.get_customization_history`, { doctype: target, limit: 50 }),
      ])
      if (id !== requestId.current) return
      if (results[0].status === 'rejected') throw results[0].reason
      const form = results[0].value
      const versions = results[1].status === 'fulfilled' ? results[1].value : null
      setData(form)
      setDraft(clonePayload(form, target))
      setHistory(Array.isArray(versions?.versions) ? versions.versions : [])
      if (results[1].status === 'rejected') {
        setHistoryError(customizationApiError(results[1].reason, 'Unable to load customization history.').message)
      } else if (versions?.available === false) {
        setHistoryError('Version history storage is not installed on this site.')
      }
    } catch (err) {
      if (id !== requestId.current) return
      setLoadError(customizationApiError(err, 'Unable to load form customization.').message)
    } finally {
      if (id === requestId.current) setLoading(false)
    }
  }

  useEffect(() => {
    // Loading is an external request triggered by the selected DocType.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    reload(doctype)
    return () => {
      requestId.current += 1
    }
    // Reload is intentionally bound to the selected DocType only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [doctype])

  useEffect(() => {
    // Loading is an external request triggered on mount.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    loadValidationRegistry()
    return () => {
      registryRequestId.current += 1
    }
  }, [])

  const fields = data?.available_fields || EMPTY_FIELDS
  const configurableFields = fields.filter((field) => field.is_configurable)
  const fieldByName = useMemo(() => new Map(fields.map((field) => [field.fieldname, field])), [fields])
  const previewFields = useMemo(() => mergePreview(fields, draft), [fields, draft])
  const activeOverrides = draft.overrides || []
  const activeCustomFields = draft.custom_fields || []
  const dirty = Boolean(data) && JSON.stringify(draft) !== JSON.stringify(clonePayload(data, doctype))
  const recoveryRequired = history.some((version) => version.status === 'RECOVERY_REQUIRED')
  const editable = canManage && data?.storage_available !== false && !recoveryRequired && (!data?.exists || Boolean(data?.edit_payload))

  const updateDraft = (key, value) => setDraft((current) => ({ ...current, [key]: value }))

  const updateOverride = (fieldname, key, value) => {
    setDraft((current) => {
      const currentOverrides = current.overrides || []
      const found = currentOverrides.find((item) => item.fieldname === fieldname)
      const next = found
        ? currentOverrides.map((item) => (item.fieldname === fieldname ? { ...item, [key]: value } : item))
        : [...currentOverrides, { fieldname, [key]: value }]
      return { ...current, overrides: next }
    })
  }

  const clearOverrideProperty = (fieldname, key) => {
    setDraft((current) => ({
      ...current,
      overrides: (current.overrides || [])
        .map((item) => {
          if (item.fieldname !== fieldname) return item
          const next = { ...item }
          delete next[key]
          return next
        })
        .filter((item) => Object.keys(item).length > 1),
    }))
  }

  const addOverride = () => {
    if (!addFieldName || activeOverrides.some((item) => item.fieldname === addFieldName)) return
    updateDraft('overrides', [...activeOverrides, { fieldname: addFieldName }])
    setAddFieldName('')
  }

  const removeOverride = (fieldname) =>
    updateDraft('overrides', activeOverrides.filter((item) => item.fieldname !== fieldname))

  const addTab = () => {
    const label = newTabLabel.trim()
    if (!label) return
    const base = makeKey(label, 'tab_')
    let key = base
    let suffix = 2
    while ((draft.tabs || []).some((tab) => tab.key === key)) key = `${base}_${suffix++}`
    updateDraft('tabs', [...(draft.tabs || []), { key, label, sort_order: (draft.tabs || []).length }])
    setNewTabLabel('')
  }

  const addSection = () => {
    const label = newSectionLabel.trim()
    if (!label) return
    const base = makeKey(label, 'sec_')
    let key = base
    let suffix = 2
    while ((draft.sections || []).some((section) => section.key === key)) key = `${base}_${suffix++}`
    updateDraft('sections', [
      ...(draft.sections || []),
      { key, label, sort_order: (draft.sections || []).length, ...(draft.tabs?.[0] ? { tab_key: draft.tabs[0].key } : {}) },
    ])
    setNewSectionLabel('')
  }

  const addCustomField = () => {
    const sequence = activeCustomFields.length + 1
    updateDraft('custom_fields', [
      ...activeCustomFields,
      { field_key: `cf_new_field_${sequence}`, label: 'New field', fieldtype: 'Data', reqd: false, hidden: false, read_only: false, sort_order: 1000 + sequence },
    ])
  }

  const updateCustomField = (fieldKey, key, value) =>
    updateDraft(
      'custom_fields',
      activeCustomFields.map((field) => (field.field_key === fieldKey ? { ...field, [key]: value } : field)),
    )

  const patchCustomField = (fieldKey, patch) =>
    updateDraft(
      'custom_fields',
      activeCustomFields.map((field) => (field.field_key === fieldKey ? { ...field, ...patch } : field)),
    )

  const validationTypes = validationRegistry?.validation_types || [
    { value: 'none', label: 'None' },
    { value: 'email', label: 'Email' },
    { value: 'phone', label: 'Phone' },
    { value: 'url', label: 'URL' },
    { value: 'numeric', label: 'Numeric' },
    { value: 'integer', label: 'Integer' },
    { value: 'decimal', label: 'Decimal' },
    { value: 'date', label: 'Date' },
    { value: 'alphanumeric', label: 'Alphanumeric' },
    { value: 'tax_id', label: 'Tax / Business ID' },
    { value: 'custom_regex', label: 'Custom Regex' },
  ]
  const validationCountries = validationRegistry?.countries || []
  const fallbackPolicies = validationRegistry?.fallback_policies || [
    { value: 'allow_any', label: 'Allow any plain text' },
    { value: 'alphanumeric', label: 'Alphanumeric only' },
    { value: 'custom_regex', label: 'Custom regex' },
  ]
  const verificationNotice =
    validationRegistry?.verification_notice ||
    'Format/syntax validation only — does not verify official government registration.'

  const handleSave = async () => {
    if (!editable || !dirty || saving) return
    const tabKeys = new Set()
    for (const tab of draft.tabs || []) {
      if (!tab.label?.trim() || tab.label.length > 80 || tabKeys.has(tab.key)) {
        notify('Tab labels must be unique and contain 1 to 80 characters.', 'error')
        return
      }
      tabKeys.add(tab.key)
    }
    const sectionKeys = new Set()
    for (const section of draft.sections || []) {
      if (!section.label?.trim() || section.label.length > 80 || sectionKeys.has(section.key)) {
        notify('Section labels must be unique and contain 1 to 80 characters.', 'error')
        return
      }
      sectionKeys.add(section.key)
    }
    const customKeys = new Set()
    for (const field of draft.custom_fields || []) {
      if (!/^cf_[a-z][a-z0-9_]{1,48}$/.test(field.field_key || '') || customKeys.has(field.field_key)) {
        notify('Custom field keys must be valid and unique.', 'error')
        return
      }
      if (!field.label?.trim() || field.label.length > 80) {
        notify(`Enter a label of 1 to 80 characters for ${field.field_key}.`, 'error')
        return
      }
      if (field.fieldtype === 'Select' && (!Array.isArray(field.options) || field.options.length === 0)) {
        notify(`Add at least one option for ${field.field_key}.`, 'error')
        return
      }
      if (field.validation_type === 'custom_regex' && !String(field.validation_regex || '').trim()) {
        notify(`Enter a safe custom regex for ${field.field_key}.`, 'error')
        return
      }
      if (field.validation_type === 'tax_id') {
        const matchedCountry = validationCountries.find((c) => c.code === field.validation_country)
        const matchedId = matchedCountry?.id_types?.find((i) => i.id_type === field.validation_id_type)
        if ((!matchedCountry || !matchedId) && field.validation_fallback === 'custom_regex' && !String(field.validation_regex || '').trim()) {
          notify(`Enter a safe fallback regex for ${field.field_key}.`, 'error')
          return
        }
      }
      customKeys.add(field.field_key)
    }
    setSaving(true)
    try {
      const { layout: draftLayout, ...payload } = draft
      const result = await apiPost(`${RPC}.save_form_customization`, {
        payload: { ...payload, doctype },
        layout: draftLayout || {},
        expected_version: Number(data?.version || 0),
        change_summary: `Updated ${doctype} customization in Tenant Admin`,
      })
      notify(`Customization saved as version ${result.version}.`, 'success')
      await reload(doctype)
    } catch (err) {
      notify(customizationApiError(err, 'Unable to save form customization.').message, 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleRestore = async () => {
    if (!restoreVersion || !editable) return
    const version = restoreVersion
    try {
      const result = await apiPost(`${RPC}.restore_customization_version`, {
        doctype,
        version_number: Number(version.version_number),
        expected_version: Number(data?.version || 0),
        change_summary: `Restored version ${version.version_number} from Tenant Admin`,
      })
      setRestoreVersion(null)
      notify(`Version ${version.version_number} restored as version ${result.version}.`, 'success')
      await reload(doctype)
    } catch (err) {
      const error = customizationApiError(err, 'Unable to restore this version.')
      notify(error.message, 'error')
      throw error
    }
  }

  const cancelDraft = () => {
    setDraft(clonePayload(data, doctype))
    setAddFieldName('')
  }

  if (!canManage) {
    return (
      <div className="nx-page">
        <div className="nx-error-banner">Customization management requires the Tenant Admin role.</div>
      </div>
    )
  }

  if (loading) {
    return <div className="nx-page"><div className="nx-loading-box">Loading form customization...</div></div>
  }

  if (loadError) {
    return (
      <div className="nx-page">
        <div className="nx-error-banner"><span>{loadError}</span><button type="button" className="nx-btn" onClick={() => reload()}>Retry</button></div>
      </div>
    )
  }

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">Tenant Admin / Customization</div>
          <h1>Form Customization</h1>
          <p className="nx-muted">Manage safe field labels, layout, and tenant-specific fields for registered ERP forms.</p>
        </div>
        <div className="nx-head-actions">
          <label className="nx-field nx-customization-doctype">
            <span>Form</span>
            <select value={doctype} onChange={(event) => setDoctype(event.target.value)}>
              {FORM_TYPES.map((form) => <option key={form} value={form}>{form}</option>)}
            </select>
          </label>
          <button type="button" className="nx-btn" onClick={() => reload()} disabled={saving}>Refresh</button>
        </div>
      </div>

      {recoveryRequired ? <div className="nx-error-banner">This form has an unresolved recovery incident. Editing and restore are disabled until it is reviewed.</div> : null}
      {data?.storage_available === false ? <div className="nx-error-banner">Customization storage is incomplete on this site. Editing, save, and restore are unavailable until the required customization DocTypes are installed.</div> : null}
      {!data?.edit_payload && data?.exists ? <div className="nx-error-banner">No active versioned payload is available for safe editing. The existing configuration is preserved.</div> : null}
      {historyError ? <div className="nx-error-banner">Version history could not be loaded: {historyError}</div> : null}
      {registryError ? (
        <div className="nx-error-banner">
          <span>Validation registry could not be loaded: {registryError}</span>
          <button type="button" className="nx-btn nx-btn-sm" onClick={loadValidationRegistry} disabled={registryLoading}>
            {registryLoading ? 'Retrying…' : 'Retry'}
          </button>
        </div>
      ) : null}

      <div className="nx-customization-grid">
        <fieldset className="nx-stack nx-customization-editor" disabled={!editable || saving}>
          <section className="nx-card nx-form">
            <div className="nx-card-head">
              <div><h2>Form structure</h2><p className="nx-muted">Tabs and sections are stored with this form version.</p></div>
              <StatusBadge status={data?.exists ? (data.configuration_status || 'Not Configured') : (data?.storage_available === false ? 'Unavailable' : 'Not Configured')} />
            </div>
            <div className="nx-customization-layout-edit">
              <div className="nx-subpanel">
                <strong>Tabs</strong>
                {(draft.tabs || []).map((tab, index) => (
                  <label className="nx-field" key={tab.key}>
                    <span>{tab.key}</span>
                    <div className="nx-customization-inline">
                      <input value={tab.label} onChange={(event) => updateDraft('tabs', draft.tabs.map((item, itemIndex) => itemIndex === index ? { ...item, label: event.target.value } : item))} />
                      <button type="button" className="nx-btn nx-btn-sm nx-btn-danger" onClick={() => {
                        updateDraft('tabs', draft.tabs.filter((item) => item.key !== tab.key))
                        updateDraft('sections', draft.sections.map((item) => item.tab_key === tab.key ? { ...item, tab_key: undefined } : item))
                      }}>Remove</button>
                    </div>
                  </label>
                ))}
                <div className="nx-customization-inline">
                  <input value={newTabLabel} onChange={(event) => setNewTabLabel(event.target.value)} placeholder="New tab label" aria-label="New tab label" />
                  <button type="button" className="nx-btn nx-btn-sm" onClick={addTab} disabled={!newTabLabel.trim()}>Add tab</button>
                </div>
              </div>
              <div className="nx-subpanel">
                <strong>Sections</strong>
                {(draft.sections || []).map((section, index) => (
                  <label className="nx-field" key={section.key}>
                    <span>{section.key}</span>
                    <div className="nx-customization-inline">
                      <input value={section.label} onChange={(event) => updateDraft('sections', draft.sections.map((item, itemIndex) => itemIndex === index ? { ...item, label: event.target.value } : item))} />
                      <select aria-label={`Tab for ${section.label}`} value={section.tab_key || ''} onChange={(event) => updateDraft('sections', draft.sections.map((item, itemIndex) => itemIndex === index ? { ...item, tab_key: event.target.value || undefined } : item))}>
                        <option value="">No tab</option>
                        {(draft.tabs || []).map((tab) => <option key={tab.key} value={tab.key}>{tab.label}</option>)}
                      </select>
                      <button type="button" className="nx-btn nx-btn-sm nx-btn-danger" onClick={() => updateDraft('sections', draft.sections.filter((item) => item.key !== section.key))}>Remove</button>
                    </div>
                  </label>
                ))}
                <div className="nx-customization-inline">
                  <input value={newSectionLabel} onChange={(event) => setNewSectionLabel(event.target.value)} placeholder="New section label" aria-label="New section label" />
                  <button type="button" className="nx-btn nx-btn-sm" onClick={addSection} disabled={!newSectionLabel.trim()}>Add section</button>
                </div>
              </div>
            </div>
          </section>

          <section className="nx-card nx-form">
            <div className="nx-card-head"><div><h2>Field overrides</h2><p className="nx-muted">Only changed properties are sent to the server. Protected fields are not offered.</p></div></div>
            <div className="nx-customization-inline">
              <select className="nx-select nx-flex-1" value={addFieldName} onChange={(event) => setAddFieldName(event.target.value)} aria-label="Choose configurable field">
                <option value="">Select a configurable field</option>
                {configurableFields.filter((field) => !activeOverrides.some((item) => item.fieldname === field.fieldname)).map((field) => <option key={field.fieldname} value={field.fieldname}>{field.label} · {field.fieldname}</option>)}
              </select>
              <button type="button" className="nx-btn nx-btn-primary" onClick={addOverride} disabled={!addFieldName}>Add field</button>
            </div>
            {activeOverrides.length ? activeOverrides.map((override) => {
              const base = fieldByName.get(override.fieldname)
              if (!base) return null
              return (
                <article className="nx-customization-field-card" key={override.fieldname}>
                  <div className="nx-card-head">
                    <div><h3>{base.label}</h3><small className="nx-muted">{override.fieldname} · {base.fieldtype}</small></div>
                    <button type="button" className="nx-btn nx-btn-sm nx-btn-danger" onClick={() => removeOverride(override.fieldname)}>Remove override</button>
                  </div>
                  <div className="nx-form-grid">
                    <label className="nx-field"><span>Label</span><input value={override.label ?? base.label} maxLength={80} onChange={(event) => updateOverride(override.fieldname, 'label', event.target.value)} /><button type="button" className="nx-link-button" onClick={() => clearOverrideProperty(override.fieldname, 'label')}>Use base label</button></label>
                    <label className="nx-field"><span>Default value</span><input value={override.default ?? base.default ?? ''} maxLength={200} onChange={(event) => updateOverride(override.fieldname, 'default', event.target.value)} /><button type="button" className="nx-link-button" onClick={() => clearOverrideProperty(override.fieldname, 'default')}>Use base default</button></label>
                    <label className="nx-field"><span>Help text</span><input value={override.help_text ?? ''} maxLength={240} onChange={(event) => updateOverride(override.fieldname, 'help_text', event.target.value)} /><button type="button" className="nx-link-button" onClick={() => clearOverrideProperty(override.fieldname, 'help_text')}>Clear help text</button></label>
                    {base.is_extensible_select ? <label className="nx-field"><span>Additional options</span><textarea rows={2} value={(override.extra_options || []).join('\n')} onChange={(event) => updateOverride(override.fieldname, 'extra_options', parseOptions(event.target.value))} /><small className="nx-muted">One option per line. Existing options stay available.</small></label> : null}
                  </div>
                  <div className="nx-checkbox-row">
                    <label className="nx-checkbox"><input type="checkbox" checked={override.hidden ?? base.hidden} disabled={base.base_reqd} onChange={(event) => updateOverride(override.fieldname, 'hidden', event.target.checked)} /> Hidden</label>
                    <label className="nx-checkbox"><input type="checkbox" checked={override.reqd ?? base.reqd} disabled={base.base_reqd} onChange={(event) => updateOverride(override.fieldname, 'reqd', event.target.checked)} /> Required</label>
                    <label className="nx-checkbox"><input type="checkbox" checked={override.read_only ?? base.read_only} onChange={(event) => updateOverride(override.fieldname, 'read_only', event.target.checked)} /> Read only</label>
                  </div>
                  <div className="nx-form-grid nx-customization-placement">
                    <label className="nx-field"><span>Tab</span><select value={override.tab_key || ''} onChange={(event) => updateOverride(override.fieldname, 'tab_key', event.target.value || null)}><option value="">No tab</option>{(draft.tabs || []).map((tab) => <option key={tab.key} value={tab.key}>{tab.label}</option>)}</select></label>
                    <label className="nx-field"><span>Section</span><select value={override.section_key || ''} onChange={(event) => updateOverride(override.fieldname, 'section_key', event.target.value || null)}><option value="">No section</option>{(draft.sections || []).map((section) => <option key={section.key} value={section.key}>{section.label}</option>)}</select></label>
                  </div>
                </article>
              )
            }) : <p className="nx-muted">No base-field overrides are configured.</p>}
          </section>

          <section className="nx-card nx-form">
            <div className="nx-card-head"><div><h2>Custom fields</h2><p className="nx-muted">Removing a saved custom field hides and deactivates it; its database column is retained.</p></div><button type="button" className="nx-btn nx-btn-sm" onClick={addCustomField} disabled={!editable || activeCustomFields.length >= 50}>Add custom field</button></div>
            {activeCustomFields.map((field, index) => (
              <article className="nx-customization-field-card" key={`${field.field_key}-${index}`}>
                <div className="nx-form-grid">
                  <label className="nx-field"><span>Field key</span><input value={field.field_key} pattern="cf_[a-z][a-z0-9_]{1,48}" onChange={(event) => updateCustomField(field.field_key, 'field_key', event.target.value)} required /></label>
                  <label className="nx-field"><span>Label</span><input value={field.label} maxLength={80} onChange={(event) => updateCustomField(field.field_key, 'label', event.target.value)} required /></label>
                  <label className="nx-field">
                    <span>Field type</span>
                    <select
                      value={field.fieldtype}
                      onChange={(event) => {
                        const nextFieldtype = event.target.value
                        const currentRule = field.validation_type || (field.validation_regex ? 'custom_regex' : 'none')
                        const supportedForNext = (VALIDATION_TYPE_FIELDTYPES[currentRule] || []).includes(nextFieldtype)
                        if (supportedForNext) {
                          updateCustomField(field.field_key, 'fieldtype', nextFieldtype)
                        } else {
                          patchCustomField(field.field_key, {
                            fieldtype: nextFieldtype,
                            validation_type: 'none',
                            validation_country: undefined,
                            validation_id_type: undefined,
                            validation_fallback: undefined,
                            validation_regex: undefined,
                            validation_normalize: undefined,
                          })
                        }
                      }}
                    >
                      {FIELD_TYPES.map((type) => <option key={type} value={type}>{type}</option>)}
                    </select>
                  </label>
                  {field.fieldtype === 'Select' || field.fieldtype === 'Link' ? <label className="nx-field"><span>{field.fieldtype === 'Select' ? 'Options (one per line)' : 'Allowed target DocType'}</span><textarea rows={2} value={Array.isArray(field.options) ? field.options.join('\n') : field.options || ''} onChange={(event) => updateCustomField(field.field_key, 'options', field.fieldtype === 'Select' ? parseOptions(event.target.value) : event.target.value)} /></label> : null}
                  <label className="nx-field"><span>Default value</span><input value={field.default ?? ''} maxLength={200} onChange={(event) => updateCustomField(field.field_key, 'default', event.target.value)} /></label>
                  <label className="nx-field"><span>Help text</span><input value={field.help_text || ''} maxLength={240} onChange={(event) => updateCustomField(field.field_key, 'help_text', event.target.value)} /></label>
                  {(() => {
                    const allowedValidationTypes = validationTypes.filter((vt) =>
                      (VALIDATION_TYPE_FIELDTYPES[vt.value] || []).includes(field.fieldtype),
                    )
                    if (allowedValidationTypes.length <= 1) return null
                    const currentValidationType = field.validation_type || (field.validation_regex ? 'custom_regex' : 'none')
                    const isTaxIdSupported = allowedValidationTypes.some((vt) => vt.value === 'tax_id')
                    const isCustomRegexSupported = allowedValidationTypes.some((vt) => vt.value === 'custom_regex')
                    return (
                    <>
                      <label className="nx-field">
                        <span>Validation rule</span>
                        <select
                          value={allowedValidationTypes.some((vt) => vt.value === currentValidationType) ? currentValidationType : 'none'}
                          onChange={(event) => {
                            const nextType = event.target.value
                            if (nextType === 'tax_id') {
                              patchCustomField(field.field_key, {
                                validation_type: 'tax_id',
                                validation_country: field.validation_country || '',
                                validation_id_type: field.validation_id_type || '',
                                validation_fallback: field.validation_fallback || 'allow_any',
                                validation_normalize: field.validation_normalize ?? true,
                                validation_regex: field.validation_fallback === 'custom_regex' ? (field.validation_regex || '') : undefined,
                              })
                            } else if (nextType === 'custom_regex') {
                              patchCustomField(field.field_key, {
                                validation_type: 'custom_regex',
                                validation_country: undefined,
                                validation_id_type: undefined,
                                validation_fallback: undefined,
                                validation_normalize: field.validation_normalize ?? true,
                                validation_regex: field.validation_regex || '',
                              })
                            } else {
                              patchCustomField(field.field_key, {
                                validation_type: nextType,
                                validation_country: undefined,
                                validation_id_type: undefined,
                                validation_fallback: undefined,
                                validation_regex: undefined,
                                validation_normalize: nextType === 'none' ? undefined : (field.validation_normalize ?? true),
                              })
                            }
                          }}
                        >
                          {allowedValidationTypes.map((vt) => (
                            <option key={vt.value} value={vt.value}>{vt.label}</option>
                          ))}
                        </select>
                      </label>
                      {isTaxIdSupported && currentValidationType === 'tax_id' ? (() => {
                        const selectedCountry = validationCountries.find((c) => c.code === field.validation_country)
                        const idTypes = selectedCountry?.id_types || []
                        const selectedId = idTypes.find((i) => i.id_type === field.validation_id_type) || idTypes[0]
                        const isUnsupported = !selectedCountry || !selectedId
                        return (
                          <>
                            <label className="nx-field">
                              <span>Country</span>
                              <select
                                value={field.validation_country || ''}
                                onChange={(event) => {
                                  const nextCode = event.target.value
                                  const match = validationCountries.find((c) => c.code === nextCode)
                                  patchCustomField(field.field_key, {
                                    validation_country: nextCode,
                                    validation_id_type: match?.id_types?.[0]?.id_type || '',
                                  })
                                }}
                              >
                                <option value="">Other / Unsupported country</option>
                                {validationCountries.map((country) => (
                                  <option key={country.code} value={country.code}>{country.name} ({country.code})</option>
                                ))}
                              </select>
                            </label>
                            {selectedCountry ? (
                              <label className="nx-field">
                                <span>ID Type</span>
                                <select
                                  value={field.validation_id_type || selectedId?.id_type || ''}
                                  onChange={(event) => updateCustomField(field.field_key, 'validation_id_type', event.target.value)}
                                >
                                  {idTypes.map((item) => (
                                    <option key={item.id_type} value={item.id_type}>{item.label}</option>
                                  ))}
                                </select>
                                {selectedId ? <small className="nx-muted">{selectedId.hint} (e.g. {selectedId.example})</small> : null}
                              </label>
                            ) : (
                              <label className="nx-field">
                                <span>Fallback for unsupported country</span>
                                <select
                                  value={field.validation_fallback || 'allow_any'}
                                  onChange={(event) => {
                                    const nextFb = event.target.value
                                    patchCustomField(field.field_key, {
                                      validation_fallback: nextFb,
                                      validation_regex: nextFb === 'custom_regex' ? (field.validation_regex || '') : undefined,
                                    })
                                  }}
                                >
                                  {fallbackPolicies.map((fb) => (
                                    <option key={fb.value} value={fb.value}>{fb.label}</option>
                                  ))}
                                </select>
                              </label>
                            )}
                            {isUnsupported && field.validation_fallback === 'custom_regex' ? (
                              <label className="nx-field">
                                <span>Fallback custom regex</span>
                                <input
                                  value={field.validation_regex || ''}
                                  maxLength={120}
                                  placeholder="e.g. [A-Z0-9]{8,15}"
                                  onChange={(event) => updateCustomField(field.field_key, 'validation_regex', event.target.value)}
                                />
                              </label>
                            ) : null}
                            <small className="nx-muted">{verificationNotice}</small>
                          </>
                        )
                      })() : null}
                      {isCustomRegexSupported && currentValidationType === 'custom_regex' ? (
                        <label className="nx-field">
                          <span>Custom regex (max 120 chars)</span>
                          <input
                            value={field.validation_regex || ''}
                            maxLength={120}
                            placeholder="e.g. [A-Z]{2}[0-9]{6}"
                            onChange={(event) => updateCustomField(field.field_key, 'validation_regex', event.target.value)}
                          />
                          <small className="nx-muted">Safe subset only (no nested quantifiers, backreferences, or lookarounds).</small>
                        </label>
                      ) : null}
                      {currentValidationType && currentValidationType !== 'none' && allowedValidationTypes.some((vt) => vt.value === currentValidationType) ? (
                        <label className="nx-checkbox">
                          <input
                            type="checkbox"
                            checked={field.validation_normalize !== false}
                            onChange={(event) => updateCustomField(field.field_key, 'validation_normalize', event.target.checked)}
                          />
                          Auto-normalize value (where permitted)
                        </label>
                      ) : null}
                    </>
                    )
                  })()}
                </div>
                <div className="nx-checkbox-row">
                  <label className="nx-checkbox"><input type="checkbox" checked={Boolean(field.reqd)} onChange={(event) => updateCustomField(field.field_key, 'reqd', event.target.checked)} /> Required</label>
                  <label className="nx-checkbox"><input type="checkbox" checked={Boolean(field.hidden)} onChange={(event) => updateCustomField(field.field_key, 'hidden', event.target.checked)} /> Hidden</label>
                  <label className="nx-checkbox"><input type="checkbox" checked={Boolean(field.read_only)} onChange={(event) => updateCustomField(field.field_key, 'read_only', event.target.checked)} /> Read only</label>
                  <button type="button" className="nx-btn nx-btn-sm nx-btn-danger" onClick={() => updateDraft('custom_fields', activeCustomFields.filter((item) => item !== field))}>Remove from active form</button>
                </div>
              </article>
            ))}
          </section>

          <div className="nx-customization-actions">
            <span className="nx-muted">Version {data?.version || 0}{dirty ? ' · Unsaved changes' : ''}</span>
            <div className="nx-row-actions">
              <button type="button" className="nx-btn" onClick={cancelDraft} disabled={!dirty || saving}>Cancel</button>
              <button type="button" className="nx-btn nx-btn-primary" onClick={handleSave} disabled={!editable || !dirty || saving}>{saving ? 'Saving…' : 'Save customization'}</button>
            </div>
          </div>
        </fieldset>

        <aside className="nx-stack">
          <section className="nx-card nx-customization-preview">
            <div className="nx-card-head"><div><h2>Live preview</h2><p className="nx-muted">Generated from the current draft and registered form schema.</p></div></div>
            {(draft.tabs || []).length ? <div className="nx-customization-preview-tabs">{draft.tabs.map((tab) => <span key={tab.key}>{tab.label}</span>)}</div> : null}
            {(draft.sections || []).length ? <div className="nx-customization-preview-sections">{draft.sections.map((section) => <span key={section.key}>{section.label}{section.tab_key ? ` · ${draft.tabs.find((tab) => tab.key === section.tab_key)?.label || 'Tab'}` : ''}</span>)}</div> : null}
            {previewFields.length ? <div className="nx-customization-preview-list">{previewFields.map((field) => {
              const tabLabel = draft.tabs.find((tab) => tab.key === field.tab_key)?.label
              const sectionLabel = draft.sections.find((section) => section.key === field.section_key)?.label
              return <div className={`nx-customization-preview-row${field.hidden ? ' is-hidden' : ''}`} key={field.fieldname}><div><strong>{field.label || field.fieldname}</strong><small>{field.fieldname} · {field.fieldtype}{field.reqd ? ' · Required' : ''}{field.read_only ? ' · Read only' : ''}{sectionLabel ? ` · ${sectionLabel}` : ''}{tabLabel ? ` · ${tabLabel}` : ''}</small></div>{field.hidden ? <StatusBadge status="Hidden" /> : <span className="nx-customization-preview-input">{field.default ?? ''}</span>}</div>
            })}</div> : <EmptyState title="No registered fields found" description="Select a registered ERP form to preview its layout." />}
          </section>
          <section className="nx-card">
            <div className="nx-card-head"><div><h2>Version history</h2><p className="nx-muted">Restore creates a new version; prior history stays unchanged.</p></div></div>
            {history.length ? <div className="nx-customization-history">{history.map((version) => <article className="nx-customization-history-row" key={version.name}><div><div className="nx-customization-history-head"><strong>Version {version.version_number}</strong><StatusBadge status={version.status} /></div><p>{version.change_summary}</p><small>{version.changed_by} · {version.changed_on ? new Date(version.changed_on).toLocaleString() : 'Date unavailable'}</small></div><button type="button" className="nx-btn nx-btn-sm" disabled={!editable || ['Pending', 'Failed', 'RECOVERY_REQUIRED'].includes(version.status)} onClick={() => setRestoreVersion(version)}>Restore</button></article>)}</div> : <EmptyState title="No saved versions" description="The first successful save will appear here." />}
          </section>
        </aside>
      </div>

      <ConfirmDialog
        open={Boolean(restoreVersion)}
        title="Restore customization version?"
        message={restoreVersion ? `Version ${restoreVersion.version_number} will be restored as a new version for ${doctype}. Existing history will remain unchanged.` : ''}
        confirmLabel="Restore version"
        onClose={() => setRestoreVersion(null)}
        onConfirm={handleRestore}
      />
    </div>
  )
}
