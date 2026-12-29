import { forwardRef, useEffect, useImperativeHandle, useState } from 'react'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { Modal } from '../../components/Modal'
import { Pagination } from '../../components/Pagination'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet, apiPost } from '../../services/api'
import { PRICING_TAB_META, validatePricingMasterForm } from './pricingMasterValidation'

const PAGE_LENGTH = 15

function emptyPricingForm(tab, options) {
  const defaultCurrency = options?.currencies?.[0] || 'USD'
  if (tab === 'uom') {
    return { uom_name: '', abbreviation: '', must_be_whole_number: 0, quantity_precision: '3', description: '', is_active: 1 }
  }
  if (tab === 'item_group') {
    return { group_name: '', group_code: '', parent_group: '', description: '', is_active: 1 }
  }
  if (tab === 'tax_rule') {
    return {
      tax_name: '', tax_code: '', tax_type: 'VAT', tax_rate: '0',
      jurisdiction: '', effective_from: '', effective_to: '', description: '', is_active: 1,
    }
  }
  if (tab === 'price_list') {
    return { price_list_name: '', price_list_code: '', currency: defaultCurrency, classification: 'Selling', description: '', is_active: 1 }
  }
  return {
    item: '', price_list: '', price: '0', currency: defaultCurrency,
    valid_from: '', valid_to: '', is_active: 1,
  }
}

export const PricingMastersSection = forwardRef(function PricingMastersSection(
  { tab, notify, onCanEditChange },
  ref,
) {
  const meta = PRICING_TAB_META[tab] || PRICING_TAB_META.uom
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [activeFilter, setActiveFilter] = useState('')
  const [classificationFilter, setClassificationFilter] = useState('')
  const [taxTypeFilter, setTaxTypeFilter] = useState('')
  const [effectiveOnly, setEffectiveOnly] = useState(0)
  const [priceListFilter, setPriceListFilter] = useState('')
  const [page, setPage] = useState(1)
  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(() => emptyPricingForm(tab, null))
  const [formError, setFormError] = useState('')
  const [saving, setSaving] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(null)

  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedSearch(search.trim())
      setPage(1)
    }, 250)
    return () => clearTimeout(t)
  }, [search])

  const optionsQuery = useAsyncData(
    () => apiGet('netryx.tenant_api.pricing.get_pricing_master_options'),
    [tab],
  )
  const listQuery = useAsyncData(
    () =>
      apiGet('netryx.tenant_api.pricing.list_pricing_masters', {
        master_type: tab,
        search: debouncedSearch,
        is_active: activeFilter,
        classification: tab === 'price_list' ? classificationFilter : '',
        tax_type: tab === 'tax_rule' ? taxTypeFilter : '',
        effective_only: tab === 'tax_rule' ? effectiveOnly : 0,
        price_list: tab === 'item_price' ? priceListFilter : '',
        limit: PAGE_LENGTH,
        offset: (page - 1) * PAGE_LENGTH,
      }),
    [tab, debouncedSearch, activeFilter, classificationFilter, taxTypeFilter, effectiveOnly, priceListFilter, page],
  )

  const options = optionsQuery.data || {}
  const rows = listQuery.data?.rows || []
  const available = listQuery.data?.available !== false
  const canEdit = Boolean(listQuery.data?.can_edit)

  useEffect(() => {
    if (onCanEditChange) onCanEditChange(canEdit && available)
  }, [canEdit, available, onCanEditChange])

  const openCreate = () => {
    setEditing(null)
    setForm(emptyPricingForm(tab, options))
    setFormError('')
    setModalOpen(true)
  }

  useImperativeHandle(ref, () => ({
    openCreate,
  }))

  const openEdit = (row) => {
    setEditing(row)
    setFormError('')
    setForm({
      ...emptyPricingForm(tab, options),
      ...row,
      quantity_precision: row.must_be_whole_number ? '0' : String(row.quantity_precision ?? '3'),
      tax_rate: row.tax_rate !== undefined && row.tax_rate !== null ? String(row.tax_rate) : '0',
      price: row.price !== undefined && row.price !== null ? String(row.price) : '0',
      effective_from: row.effective_from || '',
      effective_to: row.effective_to || '',
      valid_from: row.valid_from || '',
      valid_to: row.valid_to || '',
      parent_group: row.parent_group || '',
      description: row.description || '',
      is_active: row.is_active ? 1 : 0,
      must_be_whole_number: row.must_be_whole_number ? 1 : 0,
    })
    setModalOpen(true)
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    const check = validatePricingMasterForm(tab, form)
    if (!check.valid) {
      setFormError(check.error)
      return
    }
    setFormError('')
    setSaving(true)
    try {
      await apiPost('netryx.tenant_api.pricing.save_pricing_master', {
        master_type: tab,
        name: editing?.name || null,
        data: check.payload,
      })
      notify(`${meta.singular} ${editing ? 'updated' : 'created'} successfully.`, 'success')
      setModalOpen(false)
      listQuery.reload()
      optionsQuery.reload()
    } catch (err) {
      setFormError(err.message || `Unable to save ${meta.singular}.`)
    } finally {
      setSaving(false)
    }
  }

  const handleToggleActive = async (row) => {
    const next = row.is_active ? 0 : 1
    try {
      await apiPost('netryx.tenant_api.pricing.set_pricing_master_status', {
        master_type: tab,
        name: row.name,
        is_active: next,
      })
      notify(`${row.name} marked ${next ? 'Active' : 'Inactive'}.`, 'success')
      listQuery.reload()
      optionsQuery.reload()
    } catch (err) {
      notify(err.message || 'Unable to update status.', 'error')
    }
  }

  const handleDelete = async () => {
    if (!confirmDelete) return
    await apiPost('netryx.tenant_api.pricing.delete_pricing_master', {
      master_type: tab,
      name: confirmDelete.name,
    })
    notify(`${confirmDelete.name} deleted.`, 'success')
    listQuery.reload()
    optionsQuery.reload()
  }

  const handlePriceListSelect = (plName) => {
    const pl = (options.price_lists || []).find((p) => p.name === plName)
    setForm((prev) => ({
      ...prev,
      price_list: plName,
      currency: pl?.currency || prev.currency,
    }))
  }

  const formatMoney = (value, precision = 2) => {
    const num = Number(value ?? 0)
    return Number.isFinite(num) ? num.toFixed(precision) : '0.00'
  }

  const currencies = options.currencies || ['USD', 'EUR', 'GBP', 'INR', 'AUD', 'CAD', 'SGD', 'AED', 'SAR', 'JPY']
  const taxTypes = options.tax_types || ['VAT', 'GST', 'Sales Tax', 'Excise', 'Withholding', 'Service Tax', 'Other']
  const classifications = options.classifications || ['Selling', 'Buying']

  return (
    <>
      <div className="nx-card">
        <div className="nx-toolbar" style={{ flexWrap: 'wrap' }}>
          <div className="nx-search-box nx-flex-1">
            <Icon name="search" size={16} />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={meta.placeholder}
            />
          </div>
          <select
            className="nx-select"
            value={activeFilter}
            onChange={(e) => { setActiveFilter(e.target.value); setPage(1) }}
            aria-label="Filter active status"
          >
            <option value="">All statuses</option>
            <option value="1">Active</option>
            <option value="0">Inactive</option>
          </select>
          {tab === 'price_list' ? (
            <select
              className="nx-select"
              value={classificationFilter}
              onChange={(e) => { setClassificationFilter(e.target.value); setPage(1) }}
              aria-label="Filter classification"
            >
              <option value="">All classifications</option>
              {classifications.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          ) : null}
          {tab === 'tax_rule' ? (
            <>
              <select
                className="nx-select"
                value={taxTypeFilter}
                onChange={(e) => { setTaxTypeFilter(e.target.value); setPage(1) }}
                aria-label="Filter tax type"
              >
                <option value="">All tax types</option>
                {taxTypes.map((tt) => <option key={tt} value={tt}>{tt}</option>)}
              </select>
              <label className="nx-checkbox" style={{ margin: 0 }}>
                <input
                  type="checkbox"
                  checked={Boolean(effectiveOnly)}
                  onChange={(e) => { setEffectiveOnly(e.target.checked ? 1 : 0); setPage(1) }}
                />
                <span>Effective today</span>
              </label>
            </>
          ) : null}
          {tab === 'item_price' ? (
            <select
              className="nx-select"
              value={priceListFilter}
              onChange={(e) => { setPriceListFilter(e.target.value); setPage(1) }}
              aria-label="Filter price list"
            >
              <option value="">All price lists</option>
              {(options.price_lists || []).map((pl) => (
                <option key={pl.name} value={pl.name}>{pl.price_list_name} ({pl.currency})</option>
              ))}
            </select>
          ) : null}
        </div>

        {listQuery.loading ? (
          <div className="nx-loading-box">Loading {meta.label.toLowerCase()}...</div>
        ) : listQuery.error ? (
          <div className="nx-error-banner">
            <span>{listQuery.error}</span>
            <button type="button" className="nx-btn" onClick={listQuery.reload}>Retry</button>
          </div>
        ) : !available ? (
          <EmptyState
            title={`${meta.singular} DocType is not installed on this site`}
            description={`Run the targeted Phase 4B master data migration to enable ${meta.label} management on this tenant site.`}
          />
        ) : rows.length === 0 ? (
          <EmptyState
            title={`No ${meta.label.toLowerCase()} yet`}
            description={`Create your first ${meta.singular} record to standardize tenant master data.`}
            action={canEdit ? (
              <button type="button" className="nx-btn nx-btn-primary" onClick={openCreate}>
                Add {meta.singular}
              </button>
            ) : null}
          />
        ) : (
          <>
            <div className="nx-table-wrap">
              <table className="nx-table">
                <thead>
                  <tr>
                    {tab === 'uom' ? <><th>Abbreviation</th><th>UOM Name</th><th>Type</th><th>Precision</th></> : null}
                    {tab === 'item_group' ? <><th>Code</th><th>Group Name</th><th>Parent Group</th></> : null}
                    {tab === 'tax_rule' ? <><th>Code</th><th>Tax Name</th><th>Type / Rate</th><th>Jurisdiction</th><th>Effective Window</th></> : null}
                    {tab === 'price_list' ? <><th>Code</th><th>Price List</th><th>Classification</th><th>Currency</th></> : null}
                    {tab === 'item_price' ? <><th>Item</th><th>Price List</th><th>Price</th><th>Validity</th></> : null}
                    <th>Status</th>
                    {canEdit ? <th className="nx-align-right">Actions</th> : null}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.name}>
                      {tab === 'uom' ? (
                        <>
                          <td><div className="nx-cell-main">{r.abbreviation}</div><div className="nx-cell-sub">{r.name}</div></td>
                          <td>{r.uom_name}</td>
                          <td>{r.must_be_whole_number ? 'Whole number' : 'Fractional'}</td>
                          <td>{r.must_be_whole_number ? 0 : r.quantity_precision}</td>
                        </>
                      ) : null}
                      {tab === 'item_group' ? (
                        <>
                          <td><div className="nx-cell-main">{r.group_code}</div><div className="nx-cell-sub">{r.name}</div></td>
                          <td>{r.group_name}</td>
                          <td>{r.parent_group ? (r.parent_group_name || r.parent_group) : 'Root'}</td>
                        </>
                      ) : null}
                      {tab === 'tax_rule' ? (
                        <>
                          <td><div className="nx-cell-main">{r.tax_code}</div><div className="nx-cell-sub">{r.name}</div></td>
                          <td>{r.tax_name}</td>
                          <td>{r.tax_type} • {r.tax_rate}%</td>
                          <td>{r.jurisdiction || '—'}</td>
                          <td>{r.effective_from || 'Open'} → {r.effective_to || 'Open'}</td>
                        </>
                      ) : null}
                      {tab === 'price_list' ? (
                        <>
                          <td><div className="nx-cell-main">{r.price_list_code}</div><div className="nx-cell-sub">{r.name}</div></td>
                          <td>{r.price_list_name}</td>
                          <td>{r.classification}</td>
                          <td>{r.currency}</td>
                        </>
                      ) : null}
                      {tab === 'item_price' ? (
                        <>
                          <td><div className="nx-cell-main">{r.item_code || r.item}</div><div className="nx-cell-sub">{r.item_name || ''}</div></td>
                          <td><div className="nx-cell-main">{r.price_list_name || r.price_list}</div><div className="nx-cell-sub">{r.classification || ''}</div></td>
                          <td><strong>{r.currency} {formatMoney(r.price, r.currency_precision ?? 2)}</strong></td>
                          <td>{r.valid_from || 'Open'} → {r.valid_to || 'Open'}</td>
                        </>
                      ) : null}
                      <td>
                        <StatusBadge status={r.is_active ? 'Active' : 'Inactive'} />
                        {tab === 'tax_rule' && r.is_active && !r.is_effective ? (
                          <div className="nx-cell-sub">Out of window</div>
                        ) : null}
                      </td>
                      {canEdit ? (
                        <td className="nx-align-right">
                          <div className="nx-row-actions">
                            <button type="button" className="nx-btn nx-btn-sm" onClick={() => openEdit(r)}>Edit</button>
                            <button
                              type="button"
                              className={`nx-btn nx-btn-sm${r.is_active ? ' nx-btn-danger' : ''}`}
                              onClick={() => handleToggleActive(r)}
                            >
                              {r.is_active ? 'Deactivate' : 'Activate'}
                            </button>
                            <button
                              type="button"
                              className="nx-btn nx-btn-sm nx-btn-danger"
                              onClick={() => setConfirmDelete(r)}
                            >
                              Delete
                            </button>
                          </div>
                        </td>
                      ) : null}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={page} pageLength={PAGE_LENGTH} total={listQuery.data?.total || rows.length} onChange={setPage} />
          </>
        )}
      </div>

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? `Edit ${meta.singular}: ${editing.name}` : `New ${meta.singular}`}
        wide
      >
        <form onSubmit={handleSubmit} className="nx-form">
          {formError ? <div className="nx-form-error">{formError}</div> : null}
          <div className="nx-form-grid">
            {tab === 'uom' ? (
              <>
                <label className="nx-field">
                  <span>UOM Name *</span>
                  <input type="text" maxLength={30} required value={form.uom_name || ''} onChange={(e) => setForm({ ...form, uom_name: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>UOM Abbreviation *</span>
                  <input type="text" maxLength={16} required value={form.abbreviation || ''} onChange={(e) => setForm({ ...form, abbreviation: e.target.value })} />
                </label>
                <label className="nx-checkbox">
                  <input
                    type="checkbox"
                    checked={Boolean(form.must_be_whole_number)}
                    onChange={(e) => setForm({ ...form, must_be_whole_number: e.target.checked ? 1 : 0, quantity_precision: e.target.checked ? '0' : '3' })}
                  />
                  <span>Whole number only</span>
                </label>
                <label className="nx-field">
                  <span>Quantity Precision (0–6) *</span>
                  <input
                    type="number"
                    min={0}
                    max={6}
                    step={1}
                    disabled={Boolean(form.must_be_whole_number)}
                    value={form.must_be_whole_number ? '0' : form.quantity_precision}
                    onChange={(e) => setForm({ ...form, quantity_precision: e.target.value })}
                  />
                </label>
              </>
            ) : null}

            {tab === 'item_group' ? (
              <>
                <label className="nx-field">
                  <span>Group Name *</span>
                  <input type="text" maxLength={100} required value={form.group_name || ''} onChange={(e) => setForm({ ...form, group_name: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>Group Code *</span>
                  <input type="text" maxLength={40} required value={form.group_code || ''} onChange={(e) => setForm({ ...form, group_code: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>Parent Group</span>
                  <select value={form.parent_group || ''} onChange={(e) => setForm({ ...form, parent_group: e.target.value })}>
                    <option value="">None (Root Group)</option>
                    {(options.item_groups || [])
                      .filter((g) => !editing || g.name !== editing.name)
                      .map((g) => (
                        <option key={g.name} value={g.name}>{g.group_name} ({g.group_code})</option>
                      ))}
                  </select>
                </label>
              </>
            ) : null}

            {tab === 'tax_rule' ? (
              <>
                <label className="nx-field">
                  <span>Tax Name *</span>
                  <input type="text" maxLength={120} required value={form.tax_name || ''} onChange={(e) => setForm({ ...form, tax_name: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>Tax Code *</span>
                  <input type="text" maxLength={40} required value={form.tax_code || ''} onChange={(e) => setForm({ ...form, tax_code: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>Tax Type *</span>
                  <select value={form.tax_type || 'VAT'} onChange={(e) => setForm({ ...form, tax_type: e.target.value })}>
                    {taxTypes.map((tt) => <option key={tt} value={tt}>{tt}</option>)}
                  </select>
                </label>
                <label className="nx-field">
                  <span>Tax Rate (%) *</span>
                  <input type="number" min="0" max="100" step="0.0001" required value={form.tax_rate} onChange={(e) => setForm({ ...form, tax_rate: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>Jurisdiction / Country</span>
                  <input type="text" maxLength={80} value={form.jurisdiction || ''} onChange={(e) => setForm({ ...form, jurisdiction: e.target.value })} placeholder="e.g. Germany, United States, UAE" />
                </label>
                <label className="nx-field">
                  <span>Effective From</span>
                  <input type="date" value={form.effective_from || ''} onChange={(e) => setForm({ ...form, effective_from: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>Effective To</span>
                  <input type="date" value={form.effective_to || ''} onChange={(e) => setForm({ ...form, effective_to: e.target.value })} />
                </label>
              </>
            ) : null}

            {tab === 'price_list' ? (
              <>
                <label className="nx-field">
                  <span>Price List Name *</span>
                  <input type="text" maxLength={120} required value={form.price_list_name || ''} onChange={(e) => setForm({ ...form, price_list_name: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>Price List Code *</span>
                  <input type="text" maxLength={40} required value={form.price_list_code || ''} onChange={(e) => setForm({ ...form, price_list_code: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>Classification *</span>
                  <select value={form.classification || 'Selling'} onChange={(e) => setForm({ ...form, classification: e.target.value })}>
                    {classifications.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                </label>
                <label className="nx-field">
                  <span>Currency *</span>
                  <select value={form.currency || 'USD'} onChange={(e) => setForm({ ...form, currency: e.target.value })}>
                    {currencies.map((cur) => <option key={cur} value={cur}>{cur}</option>)}
                  </select>
                </label>
              </>
            ) : null}

            {tab === 'item_price' ? (
              <>
                <label className="nx-field">
                  <span>Item *</span>
                  <select required value={form.item || ''} onChange={(e) => setForm({ ...form, item: e.target.value })}>
                    <option value="">Select item...</option>
                    {(options.items || []).map((it) => (
                      <option key={it.name} value={it.name}>{it.item_code} — {it.item_name}</option>
                    ))}
                  </select>
                </label>
                <label className="nx-field">
                  <span>Price List *</span>
                  <select required value={form.price_list || ''} onChange={(e) => handlePriceListSelect(e.target.value)}>
                    <option value="">Select price list...</option>
                    {(options.price_lists || []).map((pl) => (
                      <option key={pl.name} value={pl.name}>{pl.price_list_name} ({pl.classification}, {pl.currency})</option>
                    ))}
                  </select>
                </label>
                <label className="nx-field">
                  <span>Price *</span>
                  <input type="number" min="0" step="0.0001" required value={form.price} onChange={(e) => setForm({ ...form, price: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>Currency *</span>
                  <input type="text" maxLength={3} required value={form.currency || ''} onChange={(e) => setForm({ ...form, currency: e.target.value.toUpperCase() })} />
                </label>
                <label className="nx-field">
                  <span>Valid From</span>
                  <input type="date" value={form.valid_from || ''} onChange={(e) => setForm({ ...form, valid_from: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>Valid To</span>
                  <input type="date" value={form.valid_to || ''} onChange={(e) => setForm({ ...form, valid_to: e.target.value })} />
                </label>
              </>
            ) : null}

            <label className="nx-checkbox">
              <input
                type="checkbox"
                checked={Boolean(form.is_active)}
                onChange={(e) => setForm({ ...form, is_active: e.target.checked ? 1 : 0 })}
              />
              <span>Active</span>
            </label>
          </div>

          {tab !== 'item_price' ? (
            <label className="nx-field">
              <span>Description</span>
              <textarea rows={2} value={form.description || ''} onChange={(e) => setForm({ ...form, description: e.target.value })} />
            </label>
          ) : null}

          <div className="nx-modal-foot">
            <button type="button" className="nx-btn" onClick={() => setModalOpen(false)}>Cancel</button>
            <button type="submit" className="nx-btn nx-btn-primary" disabled={saving}>
              {saving ? 'Saving...' : editing ? 'Save Changes' : `Create ${meta.singular}`}
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(confirmDelete)}
        title={`Delete ${meta.singular} ${confirmDelete?.name || ''}?`}
        message="Deletion is blocked automatically if dependent records reference this master."
        confirmLabel="Delete"
        danger
        onConfirm={handleDelete}
        onClose={() => setConfirmDelete(null)}
      />
    </>
  )
})
