import { useEffect, useMemo, useState } from 'react'
import { apiGet } from '../../services/api'
import { validateCustomFieldValue, VERIFICATION_NOTICE } from './fieldValidation'
import './masters-form.css'

const LINK_MASTER_TYPES = {
  'Netryx Customer': { masterType: 'customer', codeField: 'customer_code', nameField: 'customer_name' },
  'Netryx Supplier': { masterType: 'supplier', codeField: 'supplier_code', nameField: 'supplier_name' },
  'Netryx Item': { masterType: 'item', codeField: 'item_code', nameField: 'item_name' },
  'Netryx Warehouse': { masterType: 'warehouse', codeField: 'warehouse_code', nameField: 'warehouse_name' },
}

function parseLines(raw) {
  if (!raw || typeof raw !== 'string') return []
  return raw
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
}

function toDatetimeLocal(value) {
  if (!value) return ''
  const normalized = String(value).trim().replace(' ', 'T')
  const match = normalized.match(/^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2})/)
  return match ? match[1] : normalized
}

function coerceDefaultValue(field) {
  const raw = field.default
  if (field.fieldtype === 'Check') {
    if (typeof raw === 'string') return ['1', 'true', 'yes', 'on'].includes(raw.trim().toLowerCase()) ? 1 : 0
    return raw ? 1 : 0
  }
  if (field.fieldtype === 'Int' || field.fieldtype === 'Float' || field.fieldtype === 'Currency') {
    if (raw === null || raw === undefined || raw === '') return 0
    const num = Number(raw)
    return Number.isFinite(num) ? num : 0
  }
  if (raw === null || raw === undefined) return ''
  return String(raw)
}

/**
 * Build a normalized effective schema strictly from `available_fields` +
 * `field_customizations` + `tabs` + `sections`. Works identically for both
 * Tenant Admin and Tenant Staff without relying on `edit_payload`.
 */
// eslint-disable-next-line react-refresh/only-export-components
export function buildEffectiveFormSchema(customization) {
  if (
    !customization ||
    !customization.exists ||
    !Number(customization.enabled) ||
    customization.configuration_status !== 'Active'
  ) {
    return null
  }

  const baseFields = Array.isArray(customization.available_fields) ? customization.available_fields : []
  if (!baseFields.length) return null

  const rows = Array.isArray(customization.field_customizations) ? customization.field_customizations : []
  const validations = customization.field_validations && typeof customization.field_validations === 'object'
    ? customization.field_validations
    : {}
  const overrideByField = new Map()
  const activeCustomRows = []

  for (const row of rows) {
    const fieldname = String(row?.fieldname || '').trim()
    if (!fieldname || !Number(row?.is_active)) continue
    if (Number(row?.is_custom_field)) {
      activeCustomRows.push(row)
    } else {
      overrideByField.set(fieldname, row)
    }
  }

  const tabs = [...(Array.isArray(customization.tabs) ? customization.tabs : [])]
    .filter((tab) => tab && tab.key && tab.label)
    .sort((a, b) => Number(a.sort_order || 0) - Number(b.sort_order || 0))

  const sections = [...(Array.isArray(customization.sections) ? customization.sections : [])]
    .filter((section) => section && section.key && section.label)
    .sort((a, b) => Number(a.sort_order || 0) - Number(b.sort_order || 0))

  const validTabKeys = new Set(tabs.map((tab) => tab.key))
  const validSectionKeys = new Set(sections.map((section) => section.key))

  const fields = []

  for (const base of baseFields) {
    const override = !base.is_locked && base.is_configurable ? overrideByField.get(base.fieldname) : null
    const baseOpts = Array.isArray(base.select_options) ? base.select_options : parseLines(base.options)
    let selectOptions = [...baseOpts]
    if (override && base.is_extensible_select && override.select_options) {
      for (const opt of parseLines(override.select_options)) {
        if (!selectOptions.includes(opt)) selectOptions.push(opt)
      }
    }

    const tabKey = override?.tab_key && validTabKeys.has(override.tab_key) ? override.tab_key : ''
    const sectionKey = override?.section_key && validSectionKeys.has(override.section_key) ? override.section_key : ''

    fields.push({
      fieldname: base.fieldname,
      label: override?.custom_label || base.label || base.fieldname,
      fieldtype: base.fieldtype,
      reqd: Boolean(base.base_reqd || base.reqd || Number(override?.mandatory || 0)),
      base_reqd: Boolean(base.base_reqd),
      read_only: Boolean(base.read_only || Number(override?.read_only || 0)),
      hidden: base.base_reqd ? false : Boolean(override ? Number(override.hidden || 0) : base.hidden),
      default: override?.default_value !== undefined && override?.default_value !== '' ? override.default_value : base.default,
      options: base.options || '',
      select_options: selectOptions,
      length: base.length || null,
      help_text: override?.help_text || '',
      sort_order: override?.display_order ? Number(override.display_order) : Number(base.sort_order || 0),
      tab_key: tabKey,
      section_key: sectionKey,
      is_custom: false,
      is_locked: Boolean(base.is_locked),
    })
  }

  for (const row of activeCustomRows) {
    const fieldtype = row.custom_fieldtype || 'Data'
    const rawOptions = row.select_options || ''
    const tabKey = row.tab_key && validTabKeys.has(row.tab_key) ? row.tab_key : ''
    const sectionKey = row.section_key && validSectionKeys.has(row.section_key) ? row.section_key : ''
    fields.push({
      fieldname: row.fieldname,
      label: row.custom_label || row.fieldname,
      fieldtype,
      reqd: Boolean(Number(row.mandatory || 0)),
      base_reqd: false,
      read_only: Boolean(Number(row.read_only || 0)),
      hidden: Boolean(Number(row.hidden || 0)),
      default: row.default_value ?? '',
      options: rawOptions,
      select_options: fieldtype === 'Select' ? parseLines(rawOptions) : [],
      length: null,
      help_text: row.help_text || '',
      validation: validations[row.fieldname] || null,
      sort_order: Number(row.display_order || 1000),
      tab_key: tabKey,
      section_key: sectionKey,
      is_custom: true,
      is_locked: false,
    })
  }

  fields.sort((a, b) => Number(a.sort_order || 0) - Number(b.sort_order || 0))

  return {
    version: Number(customization.version || 0),
    tabs,
    sections,
    fields,
  }
}

// eslint-disable-next-line react-refresh/only-export-components
export function buildDefaultFormValues(schema, baseEmpty) {
  const values = { ...baseEmpty }
  if (!schema) return values
  for (const field of schema.fields) {
    if (field.is_custom || (field.default !== null && field.default !== undefined && field.default !== '')) {
      values[field.fieldname] = coerceDefaultValue(field)
    } else if (!(field.fieldname in values)) {
      values[field.fieldname] = coerceDefaultValue(field)
    }
  }
  return values
}

function isMissingRequired(field, value) {
  if (!field.reqd) return false
  if (field.fieldtype === 'Check') return false
  if (field.fieldtype === 'Int' || field.fieldtype === 'Float' || field.fieldtype === 'Currency') {
    return value === '' || value === null || value === undefined || !Number.isFinite(Number(value))
  }
  return value === null || value === undefined || String(value).trim() === ''
}

function fieldTabKey(field, schema, sectionMap) {
  if (field.tab_key) return field.tab_key
  if (field.section_key) {
    const sec = sectionMap.get(field.section_key)
    if (sec?.tab_key) return sec.tab_key
  }
  return schema.tabs[0]?.key || ''
}

function FieldControl({ field, value, onChange, linkOptions }) {
  const disabled = Boolean(field.read_only)
  const commonProps = {
    disabled,
    required: Boolean(field.reqd),
    'aria-describedby': field.help_text ? `help-${field.fieldname}` : undefined,
  }

  if (field.fieldtype === 'Check') {
    return (
      <label className="nx-checkbox">
        <input
          type="checkbox"
          checked={Boolean(value && Number(value) !== 0)}
          disabled={disabled}
          onChange={(e) => onChange(e.target.checked ? 1 : 0)}
        />
        <span>
          {field.label}
          {field.reqd ? ' *' : ''}
        </span>
      </label>
    )
  }

  const isWide = field.fieldtype === 'Small Text' || field.fieldtype === 'Long Text'

  let inputEl
  if (field.fieldtype === 'Select') {
    inputEl = (
      <select {...commonProps} value={value ?? ''} onChange={(e) => onChange(e.target.value)}>
        {!field.reqd ? <option value="">Select...</option> : null}
        {field.select_options.map((opt) => (
          <option key={opt} value={opt}>
            {opt}
          </option>
        ))}
      </select>
    )
  } else if (field.fieldtype === 'Link') {
    const opts = linkOptions[field.options] || []
    const cfg = LINK_MASTER_TYPES[field.options]
    const hasCurrentValue = Boolean(value) && !opts.some((opt) => opt.name === value)
    inputEl = (
      <select {...commonProps} value={value ?? ''} onChange={(e) => onChange(e.target.value)}>
        <option value="">None</option>
        {hasCurrentValue ? (
          <option value={value}>
            {field.options === 'Netryx Warehouse' ? `${value} (Inactive)` : value}
          </option>
        ) : null}
        {opts.map((opt) => (
          <option key={opt.name} value={opt.name}>
            {cfg ? `${opt[cfg.codeField]} — ${opt[cfg.nameField]}` : opt.name}
          </option>
        ))}
      </select>
    )
  } else if (field.fieldtype === 'Small Text' || field.fieldtype === 'Long Text') {
    inputEl = (
      <textarea
        {...commonProps}
        rows={field.fieldtype === 'Long Text' ? 4 : 2}
        value={value ?? ''}
        onChange={(e) => onChange(e.target.value)}
      />
    )
  } else if (field.fieldtype === 'Int') {
    inputEl = (
      <input
        {...commonProps}
        type="number"
        step="1"
        value={value ?? 0}
        onChange={(e) => onChange(e.target.value === '' ? '' : Number(e.target.value))}
      />
    )
  } else if (field.fieldtype === 'Float' || field.fieldtype === 'Currency') {
    inputEl = (
      <input
        {...commonProps}
        type="number"
        step="0.01"
        value={value ?? 0}
        onChange={(e) => onChange(e.target.value === '' ? '' : Number(e.target.value))}
      />
    )
  } else if (field.fieldtype === 'Date') {
    inputEl = <input {...commonProps} type="date" value={value ?? ''} onChange={(e) => onChange(e.target.value)} />
  } else if (field.fieldtype === 'Datetime') {
    inputEl = (
      <input
        {...commonProps}
        type="datetime-local"
        value={toDatetimeLocal(value)}
        onChange={(e) => onChange(e.target.value ? e.target.value.replace('T', ' ') : '')}
      />
    )
  } else {
    const isEmail = String(field.options || '').trim().toLowerCase() === 'email'
    inputEl = (
      <input
        {...commonProps}
        type={isEmail ? 'email' : 'text'}
        maxLength={field.length || undefined}
        value={value ?? ''}
        onChange={(e) => onChange(e.target.value)}
      />
    )
  }

  return (
    <label className={`nx-field nx-cmf-field${isWide ? ' nx-cmf-field-full' : ''}`}>
      <span>
        {field.label}
        {field.reqd ? ' *' : ''}
      </span>
      {inputEl}
      {field.help_text ? (
        <small id={`help-${field.fieldname}`} className="nx-cmf-help">
          {field.help_text}
        </small>
      ) : null}
      {field.validation && field.validation.validation_type && field.validation.validation_type !== 'none' ? (
        <small className="nx-cmf-help">
          {field.validation.validation_type === 'tax_id'
            ? `${field.validation.label}${field.validation.example ? ` · e.g. ${field.validation.example}` : ''} · ${VERIFICATION_NOTICE}`
            : field.validation.hint}
        </small>
      ) : null}
    </label>
  )
}

export function CustomizedMasterForm({ schema, form, setForm, onSubmit, onCancel, saving, submitLabel, notify }) {
  const [activeTabKey, setActiveTabKey] = useState(schema.tabs[0]?.key || '')
  const [linkOptions, setLinkOptions] = useState({})
  const effectiveActiveTabKey = schema.tabs.some((t) => t.key === activeTabKey)
    ? activeTabKey
    : schema.tabs[0]?.key || ''

  const linkTargetsKey = useMemo(() => {
    const targets = new Set()
    for (const field of schema.fields) {
      if (!field.hidden && field.fieldtype === 'Link' && LINK_MASTER_TYPES[field.options]) {
        targets.add(field.options)
      }
    }
    return [...targets].sort().join('|')
  }, [schema.fields])

  useEffect(() => {
    if (!linkTargetsKey) return undefined
    let active = true
    const targets = linkTargetsKey.split('|').filter(Boolean)
    Promise.all(
      targets.map(async (target) => {
        const cfg = LINK_MASTER_TYPES[target]
        try {
          const res = await apiGet('netryx.tenant_api.masters.list_masters', {
            master_type: cfg.masterType,
            limit: 100,
            ...(target === 'Netryx Warehouse' ? { status: 'Active' } : {}),
          })
          return [target, res?.rows || []]
        } catch {
          return [target, []]
        }
      }),
    ).then((entries) => {
      if (!active) return
      setLinkOptions(Object.fromEntries(entries))
    })
    return () => {
      active = false
    }
  }, [linkTargetsKey])

  const sectionMap = useMemo(() => new Map(schema.sections.map((s) => [s.key, s])), [schema.sections])
  const visibleFields = useMemo(() => schema.fields.filter((f) => !f.hidden), [schema.fields])

  const handleFieldChange = (fieldname, value) => {
    setForm((current) => ({ ...current, [fieldname]: value }))
  }

  const handleFormSubmit = (e) => {
    e.preventDefault()
    const normalizedPatch = {}
    for (const field of visibleFields) {
      if (field.read_only) continue
      if (isMissingRequired(field, form[field.fieldname])) {
        const targetTab = fieldTabKey(field, schema, sectionMap)
        if (targetTab && targetTab !== effectiveActiveTabKey) setActiveTabKey(targetTab)
        if (notify) notify(`${field.label} is required.`, 'error')
        return
      }
      if (field.validation && field.validation.validation_type && field.validation.validation_type !== 'none') {
        const check = validateCustomFieldValue(form[field.fieldname], field)
        if (!check.ok) {
          const targetTab = fieldTabKey(field, schema, sectionMap)
          if (targetTab && targetTab !== effectiveActiveTabKey) setActiveTabKey(targetTab)
          if (notify) notify(check.error, 'error')
          return
        }
        if (check.value !== form[field.fieldname]) {
          normalizedPatch[field.fieldname] = check.value
        }
      }
    }
    const nextForm = Object.keys(normalizedPatch).length ? { ...form, ...normalizedPatch } : form
    if (Object.keys(normalizedPatch).length) {
      setForm(nextForm)
    }
    onSubmit(e, nextForm)
  }

  const renderFieldGroup = (groupFields) => (
    <div className="nx-form-grid">
      {groupFields.map((field) => (
        <FieldControl
          key={field.fieldname}
          field={field}
          value={form[field.fieldname]}
          onChange={(val) => handleFieldChange(field.fieldname, val)}
          linkOptions={linkOptions}
        />
      ))}
    </div>
  )

  const renderTabBody = (currentTabKey) => {
    const isFirstTab = !schema.tabs.length || currentTabKey === schema.tabs[0]?.key
    const tabSections = schema.tabs.length
      ? schema.sections.filter((section) => (section.tab_key || schema.tabs[0]?.key) === currentTabKey)
      : schema.sections

    const sectionIds = new Set(tabSections.map((s) => s.key))
    const unassignedFields = visibleFields.filter((field) => {
      if (field.section_key && sectionMap.has(field.section_key)) return false
      if (field.tab_key) return field.tab_key === currentTabKey
      return isFirstTab
    })

    const hasAnyContent = tabSections.length > 0 || unassignedFields.length > 0

    return (
      <div>
        {tabSections.map((section) => {
          const sectionFields = visibleFields.filter((field) => field.section_key === section.key)
          return (
            <section className="nx-cmf-section" key={section.key}>
              <h3 className="nx-cmf-section-title">{section.label}</h3>
              {sectionFields.length > 0 ? (
                renderFieldGroup(sectionFields)
              ) : (
                <p className="nx-cmf-empty-note">No fields assigned to this section yet.</p>
              )}
            </section>
          )
        })}

        {unassignedFields.length > 0 ? (
          <section className="nx-cmf-section">
            {tabSections.length > 0 || sectionIds.size > 0 ? (
              <h3 className="nx-cmf-section-title">
                {unassignedFields.every((f) => f.is_custom) ? 'Custom Fields' : 'Fields'}
              </h3>
            ) : null}
            {renderFieldGroup(unassignedFields)}
          </section>
        ) : null}

        {!hasAnyContent ? (
          <p className="nx-cmf-empty-note">No fields or sections are assigned to this tab yet.</p>
        ) : null}
      </div>
    )
  }

  return (
    <form onSubmit={handleFormSubmit} className="nx-form" noValidate>
      <div className="nx-cmf-meta-pill">Customized form · Version {schema.version}</div>

      {schema.tabs.length > 0 ? (
        <div className="nx-tabs nx-cmf-tabs" role="tablist">
          {schema.tabs.map((t) => (
            <button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={effectiveActiveTabKey === t.key}
              className={`nx-tab${effectiveActiveTabKey === t.key ? ' is-active' : ''}`}
              onClick={() => setActiveTabKey(t.key)}
            >
              {t.label}
            </button>
          ))}
        </div>
      ) : null}

      {renderTabBody(schema.tabs.length > 0 ? effectiveActiveTabKey : '')}

      <div className="nx-modal-foot">
        <button type="button" className="nx-btn" onClick={onCancel}>
          Cancel
        </button>
        <button type="submit" className="nx-btn nx-btn-primary" disabled={saving}>
          {saving ? 'Saving...' : submitLabel}
        </button>
      </div>
    </form>
  )
}
