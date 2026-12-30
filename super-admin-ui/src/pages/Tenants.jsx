
import { useCallback, useEffect, useMemo, useState } from 'react'
import { apiGet, apiPost } from '../services/api'

const STATUSES = ['Active', 'Inactive', 'Pending', 'Suspended']

const SECTORS = [
  'Travel & Tourism',
  'Retail',
  'E-Commerce',
  'Education',
  'Healthcare',
  'Manufacturing',
  'Real Estate',
  'Finance',
  'Hospitality',
  'Information Technology',
  'Logistics',
  'Construction',
  'Media & Entertainment',
  'Food & Beverage',
  'Professional Services',
  'Automotive',
  'Telecommunications',
  'Agriculture',
  'Non-Profit',
  'Other',
]

function getTodayDate() {
  const date = new Date()
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function addMonthsToDate(dateString, months) {
  if (!dateString) return ''

  const [year, month, day] = dateString.split('-').map(Number)

  if (!year || !month || !day) return ''

  const targetMonthIndex = month - 1 + months
  const targetYear = year + Math.floor(targetMonthIndex / 12)
  const targetMonth = targetMonthIndex % 12

  const lastDay = new Date(
    targetYear,
    targetMonth + 1,
    0
  ).getDate()

  const targetDay = Math.min(day, lastDay)

  return [
    targetYear,
    String(targetMonth + 1).padStart(2, '0'),
    String(targetDay).padStart(2, '0'),
  ].join('-')
}

function calculateExpiryDate(startDate, subscription) {
  const durations = {
    Monthly: 1,
    Quarterly: 3,
    'Half-Yearly': 6,
    Yearly: 12,
  }

  const months = durations[subscription] || 1

  return addMonthsToDate(startDate, months)
}

const EMPTY_FORM = {
  tenant_name: '',
  subdomain: '',
  customer: '',
  admin_name: '',
  admin_email: '',
  admin_password: '',
  plan: '',
  subscription: 'Monthly',
  status: 'Pending',
  user_limit: 5,
  storage_limit_gb: 5,
  start_date: getTodayDate(),
  expiry_date: '',
  company_logo: '',
  favicon: '',
  sectors: [],
}

function getData(response) {
  return response?.data ?? response ?? []
}

function normaliseStatus(status) {
  const value = String(status || 'Pending').trim().toLowerCase()

  const match = STATUSES.find(
    item => item.toLowerCase() === value
  )

  return match || 'Pending'
}

function formatDate(value) {
  if (!value) return '—'

  const date = new Date(`${value}`.slice(0, 10) + 'T00:00:00')

  if (Number.isNaN(date.getTime())) return value

  return date.toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  })
}

function getSectorNames(sectors) {
  if (!sectors) return []

  if (Array.isArray(sectors)) {
    return sectors.map(item => {
      if (typeof item === 'string') return item
      return item?.sector || item?.sector_name || item?.name || ''
    }).filter(Boolean)
  }

  if (typeof sectors === 'string') {
    try {
      const parsed = JSON.parse(sectors)
      return getSectorNames(parsed)
    } catch {
      return sectors.split(',').map(item => item.trim()).filter(Boolean)
    }
  }

  return []
}

function getErrorMessage(error) {
  return (
    error?.message ||
    error?.response?.data?.message ||
    error?.response?.data?.exception ||
    'Something went wrong. Please try again.'
  )
}

function StatCard({ label, value, icon, tone, selected, onClick }) {
  return (
    <button
      type="button"
      className={`tenant-stat-card ${tone || ''} ${selected ? 'selected' : ''}`}
      onClick={onClick}
      aria-pressed={Boolean(selected)}
      title={`Show ${label.toLowerCase()}`}
    >
      <div className="tenant-stat-info">
        <span className="tenant-stat-label">{label}</span>
        <strong className="tenant-stat-value">{value}</strong>
      </div>
      <div className="tenant-stat-icon">{icon}</div>
    </button>
  )
}

function TenantModal({
  open,
  tenant,
  plans,
  onClose,
  onSaved,
  onDelete,
}) {
  const [form, setForm] = useState({ ...EMPTY_FORM })
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [logoName, setLogoName] = useState('')
  const [faviconName, setFaviconName] = useState('')

  const isEdit = Boolean(tenant?.name)

  useEffect(() => {
    if (!open) return

    let cancelled = false

    async function loadTenant() {
      setError('')

      if (!isEdit) {
        const initialForm = {
          ...EMPTY_FORM,
          start_date: getTodayDate(),
        }

        initialForm.expiry_date = calculateExpiryDate(
          initialForm.start_date,
          initialForm.subscription
        )

        setForm(initialForm)
        setLogoName('')
        setFaviconName('')
        return
      }

      setLoading(true)

      try {
        const response = await apiGet(
          'get_tenant',
          { name: tenant.name }
        )

        const data = getData(response)

        if (cancelled) return

        const startDate = data?.start_date || getTodayDate()
        const subscription = data?.subscription || 'Monthly'

        setForm({
          ...EMPTY_FORM,
          ...data,
          admin_password: '',
          start_date: startDate,
          subscription,
          expiry_date: calculateExpiryDate(startDate, subscription),
          status: normaliseStatus(data?.status),
          sectors: getSectorNames(data?.sectors),
          user_limit: data?.user_limit ?? 5,
          storage_limit_gb: data?.storage_limit_gb ?? 5,
        })
      } catch (err) {
        if (!cancelled) {
          setError(getErrorMessage(err))
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    loadTenant()

    return () => {
      cancelled = true
    }
  }, [open, tenant, isEdit])

  const updateField = (field, value) => {
    setForm(previous => {
      const updated = {
        ...previous,
        [field]: value,
      }

      if (field === 'start_date' || field === 'subscription') {
        updated.expiry_date = calculateExpiryDate(
          updated.start_date,
          updated.subscription
        )
      }

      return updated
    })
  }

  const toggleSector = sector => {
    setForm(previous => {
      const selected = previous.sectors || []

      return {
        ...previous,
        sectors: selected.includes(sector)
          ? selected.filter(item => item !== sector)
          : [...selected, sector],
      }
    })
  }

  const handleFile = (field, file) => {
    if (!file) return

    if (file.size > 4 * 1024 * 1024) {
      setError('Image size must be 4 MB or less.')
      return
    }

    const allowedTypes = [
      'image/png',
      'image/jpeg',
      'image/x-icon',
      'image/vnd.microsoft.icon',
    ]

    if (
      !allowedTypes.includes(file.type) &&
      !file.name.toLowerCase().endsWith('.ico')
    ) {
      setError('Please select a PNG, JPG or ICO image.')
      return
    }

    const reader = new FileReader()

    reader.onload = () => {
      updateField(field, reader.result)

      if (field === 'company_logo') setLogoName(file.name)
      if (field === 'favicon') setFaviconName(file.name)

      setError('')
    }

    reader.onerror = () => {
      setError('Unable to read the selected image.')
    }

    reader.readAsDataURL(file)
  }

  const handleSubmit = async event => {
    event.preventDefault()
    setError('')

    if (!form.tenant_name.trim()) {
      setError('Tenant Name is required.')
      return
    }

    if (!form.subdomain.trim()) {
      setError('Subdomain is required.')
      return
    }

    if (!form.admin_email.trim()) {
      setError('Administrator email is required.')
      return
    }

    if (!isEdit && (!form.admin_password || form.admin_password.length < 8)) {
      setError('Administrator password must be at least 8 characters.')
      return
    }

    if (!form.plan) {
      setError('Please select a plan.')
      return
    }

    if (!form.sectors?.length) {
      setError('Please select at least one sector.')
      return
    }

    if (!form.start_date) {
      setError('Please select a start date.')
      return
    }

    const calculatedExpiry = calculateExpiryDate(
      form.start_date,
      form.subscription
    )

    if (!calculatedExpiry) {
      setError('Unable to calculate the expiry date.')
      return
    }

    if (!STATUSES.includes(form.status)) {
      setError('Please select a valid tenant status.')
      return
    }

    const payload = {
      tenant_name: form.tenant_name.trim(),
      subdomain: form.subdomain.trim(),
      customer: form.customer?.trim() || '',
      admin_name: form.admin_name?.trim() || '',
      admin_email: form.admin_email.trim(),
      plan: form.plan,
      subscription: form.subscription,
      status: form.status,
      user_limit: Number(form.user_limit) || 0,
      storage_limit_gb: Number(form.storage_limit_gb) || 0,
      start_date: form.start_date,
      expiry_date: calculatedExpiry,
      sectors: form.sectors,
      company_logo: form.company_logo || '',
      favicon: form.favicon || '',
    }

    if (!isEdit) {
      payload.admin_password = form.admin_password
    }

    setSaving(true)

    try {
      if (isEdit) {
        await apiPost('update_tenant', {
          name: tenant.name,
          ...payload,
        })
      } else {
        await apiPost('create_tenant', payload)
      }

      onSaved()
      onClose()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  if (!open) return null

  return (
    <div
      className="tenant-modal-overlay"
      onMouseDown={event => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div className="tenant-modal">
        <div className="tenant-modal-header">
          <div>
            <h2>{isEdit ? 'Edit Tenant' : 'Add New Tenant'}</h2>
            <p>
              {isEdit
                ? 'Update tenant information and subscription details.'
                : 'Enter the details to register a new tenant.'}
            </p>
          </div>

          <button
            type="button"
            className="tenant-modal-close"
            onClick={onClose}
            aria-label="Close"
          >
            ×
          </button>
        </div>

        {loading ? (
          <div className="tenant-loading">
            Loading tenant information...
          </div>
        ) : (
          <form className="tenant-modal-form" onSubmit={handleSubmit}>
            <div className="tenant-modal-body">
              {error && (
                <div className="tenant-error">
                  {error}
                </div>
              )}

              <section className="tenant-form-section">
                <h3>Tenant Information</h3>

                {isEdit && (
                  <div className="tenant-field full-width">
                    <label>Tenant ID</label>
                    <input
                      value={tenant.name}
                      readOnly
                    />
                  </div>
                )}

                <div className="tenant-form-grid">
                  <div className="tenant-field">
                    <label>
                      Tenant Name <span>*</span>
                    </label>
                    <input
                      value={form.tenant_name}
                      onChange={event =>
                        updateField('tenant_name', event.target.value)
                      }
                      placeholder="Enter tenant name"
                      required
                    />
                  </div>

                  <div className="tenant-field">
                    <label>
                      Subdomain <span>*</span>
                    </label>
                    <input
                      value={form.subdomain}
                      onChange={event =>
                        updateField('subdomain', event.target.value)
                      }
                      placeholder="example"
                      required
                    />
                  </div>

                  <div className="tenant-field">
                    <label>Customer / Organisation</label>
                    <input
                      value={form.customer || ''}
                      onChange={event =>
                        updateField('customer', event.target.value)
                      }
                      placeholder="Enter customer name"
                    />
                  </div>

                  <div className="tenant-field">
                    <label>Administrator Name</label>
                    <input
                      value={form.admin_name || ''}
                      onChange={event =>
                        updateField('admin_name', event.target.value)
                      }
                      placeholder="Enter administrator name"
                    />
                  </div>

                  <div className="tenant-field full-width">
                    <label>
                      Administrator Email <span>*</span>
                    </label>
                    <input
                      type="email"
                      value={form.admin_email}
                      onChange={event =>
                        updateField('admin_email', event.target.value)
                      }
                      placeholder="admin@example.com"
                      required
                    />
                  </div>

                  {!isEdit && (
                    <div className="tenant-field full-width">
                      <label>
                        Administrator Password <span>*</span>
                      </label>
                      <input
                        type="password"
                        value={form.admin_password}
                        onChange={event =>
                          updateField('admin_password', event.target.value)
                        }
                        placeholder="Minimum 8 characters"
                        minLength={8}
                        autoComplete="new-password"
                        required
                      />
                      <small>
                        This password is sent only during tenant creation.
                      </small>
                    </div>
                  )}
                </div>
              </section>

              <section className="tenant-form-section">
                <h3>Plan & Subscription</h3>

                <div className="tenant-form-grid">
                  <div className="tenant-field">
                    <label>
                      Plan <span>*</span>
                    </label>
                    <select
                      value={form.plan}
                      onChange={event =>
                        updateField('plan', event.target.value)
                      }
                      required
                    >
                      <option value="">Select a plan</option>
                      {plans.map(plan => {
                        const planName =
                          typeof plan === 'string'
                            ? plan
                            : plan.plan_name || plan.name || plan.title

                        return (
                          <option key={planName} value={planName}>
                            {planName}
                          </option>
                        )
                      })}
                    </select>
                  </div>

                  <div className="tenant-field">
                    <label>Subscription</label>
                    <select
                      value={form.subscription || 'Monthly'}
                      onChange={event =>
                        updateField('subscription', event.target.value)
                      }
                    >
                      <option value="Monthly">Monthly</option>
                      <option value="Quarterly">Quarterly</option>
                      <option value="Half-Yearly">Half-Yearly</option>
                      <option value="Yearly">Yearly</option>
                    </select>
                  </div>

                  <div className="tenant-field">
                    <label>User Limit</label>
                    <input
                      type="number"
                      min="0"
                      value={form.user_limit}
                      onChange={event =>
                        updateField('user_limit', event.target.value)
                      }
                    />
                  </div>

                  <div className="tenant-field">
                    <label>Storage Limit (GB)</label>
                    <input
                      type="number"
                      min="0"
                      value={form.storage_limit_gb}
                      onChange={event =>
                        updateField('storage_limit_gb', event.target.value)
                      }
                    />
                  </div>

                  <div className="tenant-field">
                    <label>
                      Start Date <span>*</span>
                    </label>
                    <input
                      type="date"
                      value={form.start_date || ''}
                      onChange={event =>
                        updateField('start_date', event.target.value)
                      }
                      required
                    />
                  </div>

                  <div className="tenant-field">
                    <label>
                      Expiry Date
                    </label>
                    <input
                      type="date"
                      value={calculateExpiryDate(
                        form.start_date,
                        form.subscription
                      )}
                      readOnly
                      aria-readonly="true"
                    />
                    <small>
                      Automatically calculated from the start date and subscription.
                    </small>
                  </div>

                  <div className="tenant-field">
                    <label>
                      Tenant Status <span>*</span>
                    </label>
                    <select
                      value={normaliseStatus(form.status)}
                      onChange={event =>
                        updateField('status', event.target.value)
                      }
                      required
                    >
                      {STATUSES.map(status => (
                        <option key={status} value={status}>
                          {status}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              </section>

              <section className="tenant-form-section">
                <h3>Tenant Sectors</h3>
                <p className="tenant-section-description">
                  Select the sectors this tenant will use.
                </p>

                <div className="tenant-sector-grid">
                  {SECTORS.map(sector => (
                    <label
                      className="tenant-sector-option"
                      key={sector}
                    >
                      <input
                        type="checkbox"
                        checked={(form.sectors || []).includes(sector)}
                        onChange={() => toggleSector(sector)}
                      />
                      <span>{sector}</span>
                    </label>
                  ))}
                </div>
              </section>

              <section className="tenant-form-section">
                <h3>Branding</h3>

                <div className="tenant-form-grid">
                  <div className="tenant-field">
                    <label>Company Logo</label>
                    <input
                      type="file"
                      accept=".png,.jpg,.jpeg"
                      onChange={event =>
                        handleFile('company_logo', event.target.files?.[0])
                      }
                    />
                    {logoName && (
                      <small>{logoName}</small>
                    )}
                  </div>

                  <div className="tenant-field">
                    <label>Favicon</label>
                    <input
                      type="file"
                      accept=".png,.jpg,.jpeg,.ico"
                      onChange={event =>
                        handleFile('favicon', event.target.files?.[0])
                      }
                    />
                    {faviconName && (
                      <small>{faviconName}</small>
                    )}
                  </div>
                </div>
              </section>
            </div>

            <div className="tenant-modal-footer">
              {isEdit && (
                <button
                  type="button"
                  className="tenant-btn tenant-btn-danger"
                  onClick={() => onDelete?.(tenant)}
                  disabled={saving}
                >
                  Delete Tenant
                </button>
              )}

              <button
                type="button"
                className="tenant-btn tenant-btn-secondary"
                onClick={onClose}
                disabled={saving}
              >
                Cancel
              </button>

              <button
                type="submit"
                className="tenant-btn tenant-btn-primary"
                disabled={saving}
              >
                {saving
                  ? 'Saving...'
                  : isEdit
                    ? 'Save Changes'
                    : 'Create Tenant'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}

export default function Tenants() {
  const [tenants, setTenants] = useState([])
  const [plans, setPlans] = useState([])
  const [loading, setLoading] = useState(true)
  const [pageError, setPageError] = useState('')
  const [search, setSearch] = useState('')
  const [sortBy, setSortBy] = useState('newest')
  const [modalOpen, setModalOpen] = useState(false)
  const [selectedTenant, setSelectedTenant] = useState(null)
  const [deleting, setDeleting] = useState(null)
  const [selectedStatus, setSelectedStatus] = useState(null)

  const loadData = useCallback(async () => {
    setLoading(true)
    setPageError('')

    try {
      const [tenantResponse, planResponse] = await Promise.all([
        apiGet('list_tenants'),
        apiGet('list_plans'),
      ])

      const tenantData = getData(tenantResponse)
      const planData = getData(planResponse)

      setTenants(
        Array.isArray(tenantData)
          ? tenantData
          : tenantData?.tenants || []
      )

      setPlans(
        Array.isArray(planData)
          ? planData
          : planData?.plans || []
      )
    } catch (err) {
      setPageError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadData()
  }, [loadData])

  const counts = useMemo(() => {
    const result = {
      total: tenants.length,
      Active: 0,
      Inactive: 0,
      Pending: 0,
      Suspended: 0,
    }

    tenants.forEach(tenant => {
      const status = normaliseStatus(tenant.status)
      result[status] += 1
    })

    return result
  }, [tenants])

  const filteredTenants = useMemo(() => {
    const query = search.trim().toLowerCase()

    const filtered = tenants.filter(tenant => {
      if (
        selectedStatus &&
        normaliseStatus(tenant.status) !== selectedStatus
      ) {
        return false
      }

      if (!query) return true

      const sectors = getSectorNames(tenant.sectors).join(' ')

      const searchable = [
        tenant.tenant_name,
        tenant.name,
        tenant.subdomain,
        tenant.customer,
        tenant.admin_name,
        tenant.admin_email,
        tenant.plan,
        tenant.subscription,
        tenant.status,
        sectors,
      ]
        .filter(Boolean)
        .join(' ')
        .toLowerCase()

      return searchable.includes(query)
    })

    return [...filtered].sort((a, b) => {
      const nameA = String(a.tenant_name || a.name || '').toLowerCase()
      const nameB = String(b.tenant_name || b.name || '').toLowerCase()

      const dateA = new Date(a.creation || a.modified || 0).getTime()
      const dateB = new Date(b.creation || b.modified || 0).getTime()

      switch (sortBy) {
        case 'oldest':
          return dateA - dateB
        case 'az':
          return nameA.localeCompare(nameB)
        case 'za':
          return nameB.localeCompare(nameA)
        case 'newest':
        default:
          return dateB - dateA
      }
    })
  }, [tenants, search, sortBy, selectedStatus])

  const openCreate = () => {
    setSelectedTenant(null)
    setModalOpen(true)
  }

  const openEdit = tenant => {
    setSelectedTenant(tenant)
    setModalOpen(true)
  }

  const deleteTenant = async tenant => {
    const confirmed = window.confirm(
      `Delete tenant "${tenant.tenant_name || tenant.name}" from the central tenant records?\n\nThis action does not delete the tenant site or its users.`
    )

    if (!confirmed) return

    setDeleting(tenant.name)

    try {
      await apiPost('delete_tenant', {
        name: tenant.name,
      })

      setModalOpen(false)
      setSelectedTenant(null)
      await loadData()
    } catch (err) {
      window.alert(getErrorMessage(err))
    } finally {
      setDeleting(null)
    }
  }

  return (
    <div className="tenants-page">
      <style>{`
        .tenants-page {
          --tenant-bg: #f6f7f9;
          --tenant-surface: #ffffff;
          --tenant-text: #20242b;
          --tenant-muted: #737b87;
          --tenant-border: #e7e9ed;
          --tenant-input: #ffffff;
          --tenant-orange: #f47721;
          --tenant-shadow: 0 3px 14px rgba(20, 25, 35, .045);
          color: var(--tenant-text);
          background: var(--tenant-bg);
          min-height: 100%;
          padding: 22px;
          border-radius: 12px;
        }

        .tenants-page *,
        .tenant-modal-overlay * {
          box-sizing: border-box;
        }

        .tenants-page .tenant-page-header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 16px;
          margin-bottom: 18px;
        }

        .tenant-page-header h1 {
          font-size: 23px;
          font-weight: 750;
          margin: 0;
          letter-spacing: -.45px;
        }

        .tenant-page-header p {
          color: var(--tenant-muted);
          font-size: 13px;
          margin: 5px 0 0;
        }

        .tenant-btn {
          border: 0;
          border-radius: 8px;
          padding: 10px 16px;
          min-height: 39px;
          font-size: 13px;
          font-weight: 650;
          cursor: pointer;
          transition: .18s ease;
        }

        .tenant-btn:disabled {
          opacity: .6;
          cursor: not-allowed;
        }

        .tenant-btn-primary {
          background: var(--tenant-orange);
          color: #fff;
        }

        .tenant-btn-primary:hover:not(:disabled) {
          background: #df6414;
          transform: translateY(-1px);
        }

        .tenant-btn-secondary {
          background: var(--tenant-surface);
          border: 1px solid var(--tenant-border);
          color: var(--tenant-text);
        }

        .tenant-btn-secondary:hover:not(:disabled) {
          border-color: var(--tenant-orange);
        }

        .tenant-btn-danger {
          background: #dc4141;
          color: #fff;
          margin-right: auto;
        }

        .tenant-btn-danger:hover:not(:disabled) {
          background: #bd3030;
        }

        .tenant-stats-grid {
          display: grid;
          grid-template-columns: repeat(5, minmax(0, 1fr));
          gap: 12px;
          margin-bottom: 18px;
        }

        .tenant-stat-card {
          display: flex;
          align-items: center;
          justify-content: space-between;
          min-width: 0;
          padding: 14px 15px;
          border: 1px solid var(--tenant-border);
          background: var(--tenant-surface);
          border-radius: 10px;
          box-shadow: var(--tenant-shadow);
          gap: 8px;
        }

        .tenant-stat-info {
          min-width: 0;
        }

        .tenant-stat-label {
          display: block;
          color: var(--tenant-muted);
          font-size: 12px;
          font-weight: 550;
          white-space: nowrap;
        }

        .tenant-stat-value {
          display: block;
          font-size: 25px;
          line-height: 1.25;
          margin-top: 5px;
          font-weight: 750;
          color: var(--tenant-text);
        }

        .tenant-stat-icon {
          width: 36px;
          height: 36px;
          flex: 0 0 36px;
          display: grid;
          place-items: center;
          border-radius: 9px;
          background: rgba(244, 119, 33, .11);
          color: var(--tenant-orange);
          font-size: 17px;
          font-weight: 750;
        }

        .tenant-stat-card.active .tenant-stat-icon {
          background: rgba(22, 163, 74, .12);
          color: #16a34a;
        }

        .tenant-stat-card.inactive .tenant-stat-icon {
          background: rgba(120, 130, 145, .14);
          color: #89919d;
        }

        .tenant-stat-card.pending .tenant-stat-icon {
          background: rgba(217, 145, 24, .13);
          color: #d99118;
        }

        .tenant-stat-card.suspended .tenant-stat-icon {
          background: rgba(220, 65, 65, .12);
          color: #dc4141;
        }

        .tenant-table-card {
          border: 1px solid var(--tenant-border);
          background: var(--tenant-surface);
          border-radius: 11px;
          box-shadow: var(--tenant-shadow);
          overflow: hidden;
        }

        .tenant-table-toolbar {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 12px;
          padding: 15px 17px;
          border-bottom: 1px solid var(--tenant-border);
        }

        .tenant-table-toolbar h2 {
          margin: 0;
          font-size: 15px;
          font-weight: 700;
        }

        .tenant-table-toolbar p {
          color: var(--tenant-muted);
          font-size: 12px;
          margin: 4px 0 0;
        }

        .tenant-table-controls {
          display: flex;
          align-items: center;
          gap: 9px;
        }

        .tenant-search {
          width: 230px;
          max-width: 100%;
        }

        .tenant-search input,
        .tenant-sort select {
          width: 100%;
          min-height: 37px;
          padding: 8px 11px;
          border: 1px solid var(--tenant-border);
          background: var(--tenant-input);
          color: var(--tenant-text);
          border-radius: 7px;
          outline: none;
          font-size: 12px;
        }

        .tenant-search input:focus,
        .tenant-sort select:focus {
          border-color: var(--tenant-orange);
          box-shadow: 0 0 0 2px rgba(244, 119, 33, .1);
        }

        .tenant-sort select {
          min-width: 135px;
        }

        .tenant-table-wrap {
          width: 100%;
          max-width: 100%;
          overflow-x: hidden;
        }

        .tenant-table {
          width: 100%;
          max-width: 100%;
          min-width: 0;
          table-layout: fixed;
          border-collapse: collapse;
          font-size: 10px;
        }

        .tenant-table th {
          background: rgba(120, 130, 145, .065);
          color: var(--tenant-muted);
          font-weight: 700;
          text-align: left;
          white-space: normal;
          overflow-wrap: anywhere;
          padding: 9px 5px;
          border-bottom: 1px solid var(--tenant-border);
          line-height: 1.3;
        }

        .tenant-table td {
          padding: 9px 5px;
          border-bottom: 1px solid var(--tenant-border);
          vertical-align: middle;
          color: var(--tenant-text);
          white-space: normal;
          overflow-wrap: anywhere;
          word-break: break-word;
          line-height: 1.4;
        }

        .tenant-table th:nth-child(1),
        .tenant-table td:nth-child(1) { width: 13%; }

        .tenant-table th:nth-child(2),
        .tenant-table td:nth-child(2) { width: 13%; }

        .tenant-table th:nth-child(3),
        .tenant-table td:nth-child(3) { width: 8%; }

        .tenant-table th:nth-child(4),
        .tenant-table td:nth-child(4) { width: 11%; }

        .tenant-table th:nth-child(5),
        .tenant-table td:nth-child(5) { width: 7%; }

        .tenant-table th:nth-child(6),
        .tenant-table td:nth-child(6) { width: 7%; }

        .tenant-table th:nth-child(7),
        .tenant-table td:nth-child(7) { width: 7%; }

        .tenant-table th:nth-child(8),
        .tenant-table td:nth-child(8) { width: 8%; }

        .tenant-table th:nth-child(9),
        .tenant-table td:nth-child(9) { width: 10%; }

        .tenant-table th:nth-child(10),
        .tenant-table td:nth-child(10) { width: 16%; }

        .tenant-table tbody tr:last-child td {
          border-bottom: 0;
        }

        .tenant-table tbody tr:hover {
          background: rgba(244, 119, 33, .035);
        }

        .tenant-name-cell {
          font-weight: 700;
          min-width: 145px;
        }

        .tenant-subdomain {
          display: block;
          color: var(--tenant-muted);
          font-size: 11px;
          font-weight: 400;
          margin-top: 3px;
        }

        .tenant-secondary {
          color: var(--tenant-muted);
          display: block;
          margin-top: 3px;
          font-size: 11px;
        }

        .tenant-status {
          display: inline-flex;
          align-items: center;
          border-radius: 20px;
          padding: 5px 9px;
          font-size: 11px;
          font-weight: 650;
          white-space: nowrap;
        }

        .tenant-status.active {
          background: rgba(22, 163, 74, .12);
          color: #16a34a;
        }

        .tenant-status.inactive {
          background: rgba(120, 130, 145, .15);
          color: #858e9b;
        }

        .tenant-status.pending {
          background: rgba(217, 145, 24, .13);
          color: #d99118;
        }

        .tenant-status.suspended {
          background: rgba(220, 65, 65, .12);
          color: #dc4141;
        }

        .tenant-actions {
          display: flex;
          align-items: center;
          flex-wrap: wrap;
          gap: 4px;
        }

        .tenant-action-btn {
          border: 1px solid var(--tenant-border);
          background: var(--tenant-surface);
          color: var(--tenant-text);
          border-radius: 6px;
          padding: 6px 9px;
          font-size: 11px;
          cursor: pointer;
        }

        .tenant-action-btn:hover {
          border-color: var(--tenant-orange);
          color: var(--tenant-orange);
        }

        .tenant-action-btn[aria-label="Edit tenant"] {
          width: 29px;
          height: 28px;
          display: inline-grid;
          place-items: center;
          padding: 0;
          font-size: 17px;
          line-height: 1;
        }

        .tenant-sr-only {
          position: absolute;
          width: 1px;
          height: 1px;
          padding: 0;
          margin: -1px;
          overflow: hidden;
          clip: rect(0, 0, 0, 0);
          white-space: nowrap;
          border: 0;
        }

        .tenant-action-btn.delete:hover {
          border-color: #dc4141;
          color: #dc4141;
        }

        .tenant-empty,
        .tenant-loading {
          text-align: center;
          color: var(--tenant-muted);
          padding: 36px 15px;
          font-size: 13px;
        }

        .tenant-page-error,
        .tenant-error {
          padding: 11px 13px;
          background: rgba(220, 65, 65, .09);
          color: #dc4141;
          border: 1px solid rgba(220, 65, 65, .2);
          border-radius: 7px;
          font-size: 12px;
          margin-bottom: 13px;
        }

        .tenant-modal-overlay {
          position: fixed;
          inset: 0;
          z-index: 10000;
          display: flex;
          align-items: center;
          justify-content: center;
          padding: 20px;
          background: rgba(0, 0, 0, .58);
        }

        .tenant-modal {
          width: min(760px, 100%);
          max-height: 92vh;
          display: flex;
          flex-direction: column;
          overflow: hidden;
          background: var(--tenant-surface, #fff);
          color: var(--tenant-text, #20242b);
          border: 1px solid var(--tenant-border, #e7e9ed);
          border-radius: 13px;
          box-shadow: 0 20px 65px rgba(0, 0, 0, .25);
        }

        .tenant-modal-header {
          display: flex;
          align-items: flex-start;
          justify-content: space-between;
          gap: 15px;
          padding: 19px 22px;
          border-bottom: 1px solid var(--tenant-border, #e7e9ed);
        }

        .tenant-modal-header h2 {
          margin: 0;
          font-size: 18px;
          font-weight: 750;
        }

        .tenant-modal-header p {
          color: var(--tenant-muted, #737b87);
          margin: 5px 0 0;
          font-size: 12px;
        }

        .tenant-modal-close {
          border: 0;
          background: transparent;
          color: var(--tenant-muted, #737b87);
          font-size: 26px;
          line-height: 1;
          cursor: pointer;
        }

        .tenant-modal-body {
          overflow-y: auto;
          padding: 18px 22px;
        }

        .tenant-form-section {
          margin-bottom: 22px;
        }

        .tenant-form-section:last-child {
          margin-bottom: 0;
        }

        .tenant-form-section h3 {
          font-size: 13px;
          font-weight: 750;
          margin: 0 0 13px;
          padding-bottom: 9px;
          border-bottom: 1px solid var(--tenant-border, #e7e9ed);
        }

        .tenant-section-description {
          color: var(--tenant-muted, #737b87);
          font-size: 12px;
          margin: -5px 0 12px;
        }

        .tenant-form-grid {
          display: grid;
          grid-template-columns: repeat(2, minmax(0, 1fr));
          gap: 13px 15px;
        }

        .tenant-field {
          min-width: 0;
          display: flex;
          flex-direction: column;
          gap: 6px;
        }

        .tenant-field.full-width {
          grid-column: 1 / -1;
        }

        .tenant-field label {
          color: var(--tenant-text, #20242b);
          font-size: 12px;
          font-weight: 650;
        }

        .tenant-field label span {
          color: #e24b4b;
        }

        .tenant-field input,
        .tenant-field select {
          width: 100%;
          min-height: 38px;
          border: 1px solid var(--tenant-border, #e7e9ed);
          border-radius: 7px;
          padding: 8px 10px;
          background: var(--tenant-input, #fff);
          color: var(--tenant-text, #20242b);
          font-size: 12px;
          outline: none;
        }

        .tenant-field input:focus,
        .tenant-field select:focus {
          border-color: var(--tenant-orange);
          box-shadow: 0 0 0 2px rgba(244, 119, 33, .1);
        }

        .tenant-field small {
          color: var(--tenant-muted, #737b87);
          font-size: 11px;
        }

        .tenant-sector-grid {
          display: grid;
          grid-template-columns: repeat(3, minmax(0, 1fr));
          gap: 9px;
        }

        .tenant-sector-option {
          display: flex;
          align-items: center;
          gap: 7px;
          min-width: 0;
          color: var(--tenant-text, #20242b);
          font-size: 11px;
          cursor: pointer;
        }

        .tenant-sector-option input {
          accent-color: var(--tenant-orange);
          flex: 0 0 auto;
        }

        .tenant-modal-footer {
          display: flex;
          justify-content: flex-end;
          gap: 9px;
          padding: 14px 22px;
          border-top: 1px solid var(--tenant-border, #e7e9ed);
        }

        html[data-theme="dark"] .tenants-page,
        body[data-theme="dark"] .tenants-page,
        .dark .tenants-page,
        [data-bs-theme="dark"] .tenants-page {
          --tenant-bg: #15191f;
          --tenant-surface: #20252d;
          --tenant-text: #edf0f4;
          --tenant-muted: #a1a9b5;
          --tenant-border: #343b46;
          --tenant-input: #191e25;
          --tenant-shadow: 0 3px 14px rgba(0, 0, 0, .14);
        }

        html[data-theme="dark"] .tenant-modal,
        body[data-theme="dark"] .tenant-modal,
        .dark .tenant-modal,
        [data-bs-theme="dark"] .tenant-modal {
          --tenant-surface: #20252d;
          --tenant-text: #edf0f4;
          --tenant-muted: #a1a9b5;
          --tenant-border: #343b46;
          --tenant-input: #191e25;
        }

        @media (max-width: 1050px) {
          .tenant-stats-grid {
            grid-template-columns: repeat(3, minmax(0, 1fr));
          }
        }

        @media (max-width: 700px) {
          .tenants-page {
            padding: 13px;
          }

          .tenants-page .tenant-page-header {
            align-items: flex-start;
          }

          .tenant-page-header h1 {
            font-size: 20px;
          }

          .tenant-stats-grid {
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 9px;
          }

          .tenant-stat-card {
            padding: 12px;
          }

          .tenant-stat-value {
            font-size: 22px;
          }

          .tenant-table-toolbar {
            align-items: flex-start;
            flex-direction: column;
          }

          .tenant-table-controls {
            width: 100%;
          }

          .tenant-search {
            flex: 1;
            width: auto;
          }

          .tenant-sort select {
            min-width: 115px;
          }

          .tenant-form-grid {
            grid-template-columns: 1fr;
          }

          .tenant-field.full-width {
            grid-column: auto;
          }

          .tenant-sector-grid {
            grid-template-columns: repeat(2, minmax(0, 1fr));
          }

          .tenant-modal-overlay {
            padding: 8px;
          }

          .tenant-modal {
            max-height: 96vh;
          }

          .tenant-modal-header,
          .tenant-modal-body,
          .tenant-modal-footer {
            padding-left: 15px;
            padding-right: 15px;
          }
        }

        @media (max-width: 390px) {
          .tenant-stats-grid {
            grid-template-columns: 1fr 1fr;
          }

          .tenant-stat-icon {
            display: none;
          }

          .tenant-sector-grid {
            grid-template-columns: 1fr;
          }

          .tenant-table-controls {
            flex-direction: column;
            align-items: stretch;
          }

          .tenant-sort select {
            width: 100%;
          }
        }

        .tenant-stat-card {
          width: 100%;
          text-align: left;
          font: inherit;
          cursor: pointer;
          transition: border-color .18s ease, box-shadow .18s ease,
            transform .18s ease;
        }

        .tenant-stat-card:hover {
          border-color: var(--tenant-orange);
          transform: translateY(-1px);
        }

        .tenant-stat-card.selected {
          border: 2px solid var(--tenant-orange);
          box-shadow: 0 0 0 2px rgba(244, 119, 33, .10);
        }

        .tenant-stat-card:focus-visible {
          outline: 2px solid var(--tenant-orange);
          outline-offset: 2px;
        }

        .tenant-modal {
          height: 92vh;
          max-height: 92vh;
          min-height: 0;
        }

        .tenant-modal-form {
          display: flex;
          flex: 1;
          flex-direction: column;
          min-height: 0;
          overflow: hidden;
        }

        .tenant-modal-body {
          flex: 1;
          min-height: 0;
          overflow-y: auto;
          overflow-x: hidden;
          overscroll-behavior: contain;
        }

        .tenant-modal-footer {
          flex-shrink: 0;
          position: relative;
          z-index: 2;
          background: var(--tenant-surface, #fff);
        }

        .tenant-modal-overlay,
        .tenant-modal,
        .tenant-modal-form,
        .tenant-field select {
          pointer-events: auto;
        }

        .tenant-field select {
          position: relative;
          z-index: 1;
          cursor: pointer;
          appearance: auto;
        }

        .tenant-field input,
        .tenant-sort select {
          cursor: pointer;
        }
      `}</style>

      <div className="tenant-page-header">
        <div>
          <h1>Tenant Management</h1>
          <p>Manage tenants, subscriptions, plans and status.</p>
        </div>

        <button
          type="button"
          className="tenant-btn tenant-btn-primary"
          onClick={openCreate}
        >
          + Add Tenant
        </button>
      </div>

      {pageError && (
        <div className="tenant-page-error">
          {pageError}
        </div>
      )}

      <div className="tenant-stats-grid">
        <StatCard
          label="Total Tenants"
          value={counts.total}
          icon="T"
          tone="total"
          selected={!selectedStatus}
          onClick={() => setSelectedStatus(null)}
        />

        <StatCard
          label="Active"
          value={counts.Active}
          icon="✓"
          tone="active"
          selected={selectedStatus === 'Active'}
          onClick={() => setSelectedStatus(
            selectedStatus === 'Active' ? null : 'Active'
          )}
        />

        <StatCard
          label="Inactive"
          value={counts.Inactive}
          icon="○"
          tone="inactive"
          selected={selectedStatus === 'Inactive'}
          onClick={() => setSelectedStatus(
            selectedStatus === 'Inactive' ? null : 'Inactive'
          )}
        />

        <StatCard
          label="Pending"
          value={counts.Pending}
          icon="◷"
          tone="pending"
          selected={selectedStatus === 'Pending'}
          onClick={() => setSelectedStatus(
            selectedStatus === 'Pending' ? null : 'Pending'
          )}
        />

        <StatCard
          label="Suspended"
          value={counts.Suspended}
          icon="!"
          tone="suspended"
          selected={selectedStatus === 'Suspended'}
          onClick={() => setSelectedStatus(
            selectedStatus === 'Suspended' ? null : 'Suspended'
          )}
        />
      </div>

      <div className="tenant-table-card">
        <div className="tenant-table-toolbar">
          <div>
            <h2>
              Tenant Overview
              {selectedStatus ? ` — ${selectedStatus}` : ''}
            </h2>
            <p>
              {filteredTenants.length} tenant
              {filteredTenants.length === 1 ? '' : 's'} displayed
            </p>
          </div>

          <div className="tenant-table-controls">
            <div className="tenant-search">
              <input
                type="search"
                value={search}
                onChange={event => setSearch(event.target.value)}
                placeholder="Search tenants..."
                aria-label="Search tenants"
              />
            </div>

            <div className="tenant-sort">
              <select
                value={sortBy}
                onChange={event => setSortBy(event.target.value)}
                aria-label="Sort tenants"
              >
                <option value="newest">Newest First</option>
                <option value="oldest">Oldest First</option>
                <option value="az">Name A–Z</option>
                <option value="za">Name Z–A</option>
              </select>
            </div>
          </div>
        </div>

        {loading ? (
          <div className="tenant-loading">
            Loading tenants...
          </div>
        ) : filteredTenants.length === 0 ? (
          <div className="tenant-empty">
            {search
              ? 'No tenants match your search.'
              : 'No tenants found. Add your first tenant to get started.'}
          </div>
        ) : (
          <div className="tenant-table-wrap">
            <table className="tenant-table">
              <thead>
                <tr>
                  <th>Tenant</th>
                  <th>Administrator</th>
                  <th>Plan</th>
                  <th>Sectors</th>
                  <th>Users</th>
                  <th>Storage</th>
                  <th>Status</th>
                  <th>Expiry Date</th>
                  <th>Actions</th>
                </tr>
              </thead>

              <tbody>
                {filteredTenants.map(tenant => {
                  const status = normaliseStatus(tenant.status)
                  const sectors = getSectorNames(tenant.sectors)

                  return (
                    <tr key={tenant.name}>
                      <td className="tenant-name-cell">
                        {tenant.tenant_name || tenant.name}
                        {tenant.subdomain && (
                          <span className="tenant-subdomain">
                            {tenant.subdomain}
                          </span>
                        )}
                      </td>

                      <td>
                        {tenant.admin_name || '—'}
                        {tenant.admin_email && (
                          <span className="tenant-secondary">
                            {tenant.admin_email}
                          </span>
                        )}
                      </td>

                      <td>{tenant.plan || '—'}</td>

                      <td>
                        {sectors.length
                          ? sectors.length > 2
                            ? `${sectors.slice(0, 2).join(', ')} +${sectors.length - 2}`
                            : sectors.join(', ')
                          : '—'}
                      </td>

                      <td>
                        {tenant.active_users ?? 0}
                        {' / '}
                        {tenant.user_limit ?? 0}
                      </td>

                      <td>
                        {tenant.used_storage_gb ?? 0}
                        {' / '}
                        {tenant.storage_limit_gb ?? 0} GB
                      </td>

                      <td>
                        <span className={`tenant-status ${status.toLowerCase()}`}>
                          {status}
                        </span>
                      </td>

                      <td>{formatDate(tenant.expiry_date)}</td>

                      <td>
                        <div className="tenant-actions">
                          <button
                            type="button"
                            className="tenant-action-btn"
                            aria-label="Edit tenant"
                            title="Edit tenant"
                            onClick={() => openEdit(tenant)}
                          >
                            <span aria-hidden="true">✎</span>
                            <span className="tenant-sr-only">Edit tenant</span>
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <TenantModal
        open={modalOpen}
        tenant={selectedTenant}
        plans={plans}
        onClose={() => {
          setModalOpen(false)
          setSelectedTenant(null)
        }}
        onSaved={loadData}
        onDelete={deleteTenant}
      />
    </div>
  )
}
