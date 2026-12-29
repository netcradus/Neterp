import { useEffect, useRef, useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { Modal } from '../../components/Modal'
import { Pagination } from '../../components/Pagination'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet, apiPost } from '../../services/api'
import { CustomizedMasterForm, buildDefaultFormValues, buildEffectiveFormSchema } from './CustomizedMasterForm'
import { PricingMastersSection } from './PricingMastersSection'
import { OrganizationMastersSection } from './OrganizationMastersSection'
import { PRICING_TAB_META } from './pricingMasterValidation'

const PAGE_LENGTH = 15

const ORG_TAB_META = {
  company: { id: 'company', label: 'Companies', singular: 'Company', isOrgMaster: true },
  branch: { id: 'branch', label: 'Branches', singular: 'Branch', isOrgMaster: true },
}

const TABS = [
  { id: 'customer', label: 'Customers', codeLabel: 'Customer Code', nameLabel: 'Customer Name' },
  { id: 'supplier', label: 'Suppliers', codeLabel: 'Supplier Code', nameLabel: 'Supplier Name' },
  { id: 'item', label: 'Items', codeLabel: 'Item Code / SKU', nameLabel: 'Item Name' },
  { id: 'warehouse', label: 'Warehouses', codeLabel: 'Warehouse Code', nameLabel: 'Warehouse Name' },
  ...Object.values(ORG_TAB_META),
  ...Object.values(PRICING_TAB_META).map((m) => ({ id: m.id, label: m.label, singular: m.singular, isPricingMaster: true })),
]

// Explicit allowlist of master tabs integrated with dynamic Form Customization.
const CUSTOMIZABLE_DOCTYPES = {
  customer: 'Netryx Customer',
  supplier: 'Netryx Supplier',
  item: 'Netryx Item',
  warehouse: 'Netryx Warehouse',
}

function emptyForm(type) {
  if (type === 'customer') {
    return {
      customer_code: '', customer_name: '', status: 'Active', email: '', phone: '',
      credit_limit: 0, payment_terms_days: 30, tax_id: '', billing_address: '', shipping_address: '', notes: '',
    }
  }
  if (type === 'supplier') {
    return {
      supplier_code: '', supplier_name: '', status: 'Active', email: '', phone: '',
      lead_time_days: 0, payment_terms_days: 30, tax_id: '', address: '', notes: '',
    }
  }
  if (type === 'item') {
    return {
      item_code: '', item_name: '', item_group: 'General', uom: 'Nos', status: 'Active',
      is_stock_item: 1, standard_buy_rate: 0, standard_sell_rate: 0, reorder_level: 0,
      default_warehouse: '', description: '',
    }
  }
  return { warehouse_code: '', warehouse_name: '', status: 'Active', is_default: 0, address: '', notes: '' }
}

export function MastersPage({ notify }) {
  const [tab, setTab] = useState('customer')
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [page, setPage] = useState(1)
  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(() => emptyForm('customer'))
  const [saving, setSaving] = useState(false)
  const [activeSchema, setActiveSchema] = useState(null)
  const [schemaLoading, setSchemaLoading] = useState(false)
  const [pricingCanEdit, setPricingCanEdit] = useState(false)
  const [orgCanEdit, setOrgCanEdit] = useState(false)
  const pricingSectionRef = useRef(null)
  const orgSectionRef = useRef(null)
  const modalRequestId = useRef(0)

  const isPricingTab = Boolean(PRICING_TAB_META[tab])
  const isOrgTab = Boolean(ORG_TAB_META[tab])
  const isDelegatedTab = isPricingTab || isOrgTab

  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedSearch(search)
      setPage(1)
    }, 250)
    return () => clearTimeout(t)
  }, [search])

  const meta = TABS.find((t) => t.id === tab) || TABS[0]

  const { data, loading, error, reload } = useAsyncData(
    () =>
      isDelegatedTab
        ? Promise.resolve(null)
        : apiGet('netryx.tenant_api.masters.list_masters', {
            master_type: tab,
            search: debouncedSearch,
            status: statusFilter,
            limit: PAGE_LENGTH,
            offset: (page - 1) * PAGE_LENGTH,
          }),
    [tab, isDelegatedTab, debouncedSearch, statusFilter, page],
  )

  const optionsQuery = useAsyncData(
    () => (isDelegatedTab ? Promise.resolve(null) : apiGet('netryx.tenant_api.masters.get_master_options')),
    [tab === 'item', isDelegatedTab],
  )

  const rows = data?.rows || []
  const canEdit = Boolean(data?.can_edit)
  const warehouses = optionsQuery.data?.warehouses || []

  const switchTab = (next) => {
    setTab(next)
    setStatusFilter('')
    setPage(1)
  }

  const closeModal = () => {
    modalRequestId.current += 1
    setModalOpen(false)
    setSchemaLoading(false)
  }

  const openCreate = async () => {
    const reqId = ++modalRequestId.current
    const targetTab = tab
    const targetDoctype = CUSTOMIZABLE_DOCTYPES[targetTab]
    setEditing(null)
    setForm(emptyForm(targetTab))
    setActiveSchema(null)
    setModalOpen(true)

    if (!targetDoctype) {
      setSchemaLoading(false)
      return
    }

    setSchemaLoading(true)
    try {
      const customization = await apiGet('netryx.customization.api.get_form_customization', {
        doctype: targetDoctype,
      })
      if (reqId !== modalRequestId.current) return
      const schema = buildEffectiveFormSchema(customization)
      setActiveSchema(schema)
      setForm(buildDefaultFormValues(schema, emptyForm(targetTab)))
    } catch {
      if (reqId !== modalRequestId.current) return
      setActiveSchema(null)
      setForm(emptyForm(targetTab))
    } finally {
      if (reqId === modalRequestId.current) setSchemaLoading(false)
    }
  }

  const openEdit = async (row) => {
    const reqId = ++modalRequestId.current
    const targetTab = tab
    const targetDoctype = CUSTOMIZABLE_DOCTYPES[targetTab]
    setEditing(row)
    setForm({ ...emptyForm(targetTab), ...row })
    setActiveSchema(null)
    setModalOpen(true)

    if (!targetDoctype) {
      setSchemaLoading(false)
      return
    }

    setSchemaLoading(true)
    try {
      const [custRes, docRes] = await Promise.allSettled([
        apiGet('netryx.customization.api.get_form_customization', { doctype: targetDoctype }),
        apiGet('netryx.tenant_api.masters.get_master', { master_type: targetTab, name: row.name }),
      ])
      if (reqId !== modalRequestId.current) return
      const schema = custRes.status === 'fulfilled' ? buildEffectiveFormSchema(custRes.value) : null
      const freshDoc = docRes.status === 'fulfilled' && docRes.value ? docRes.value : row
      setActiveSchema(schema)
      setForm({ ...buildDefaultFormValues(schema, emptyForm(targetTab)), ...freshDoc })
    } catch {
      if (reqId !== modalRequestId.current) return
      setActiveSchema(null)
      setForm({ ...emptyForm(targetTab), ...row })
    } finally {
      if (reqId === modalRequestId.current) setSchemaLoading(false)
    }
  }

  const handleSubmit = async (e, overrideForm) => {
    e.preventDefault()
    setSaving(true)
    try {
      await apiPost('netryx.tenant_api.masters.save_master', {
        master_type: tab,
        name: editing?.name || null,
        data: overrideForm || form,
      })
      notify(`${meta.label.slice(0, -1)} ${editing ? 'updated' : 'created'} successfully.`, 'success')
      setModalOpen(false)
      reload()
      optionsQuery.reload()
    } catch (err) {
      notify(err.message || 'Unable to save record.', 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleToggleStatus = async (row) => {
    const next = row.status === 'Active' ? 'Inactive' : 'Active'
    try {
      await apiPost('netryx.tenant_api.masters.set_master_status', {
        master_type: tab,
        name: row.name,
        status: next,
      })
      notify(`${row.name} marked ${next}.`, 'success')
      reload()
    } catch (err) {
      notify(err.message || 'Unable to update status.', 'error')
    }
  }

  const statusOptions = tab === 'customer' || tab === 'supplier' ? ['Active', 'On Hold', 'Inactive'] : ['Active', 'Inactive']

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">Tenant Admin / ERP Masters</div>
          <h1>Master Data</h1>
          <p className="nx-muted">Manage customers, suppliers, items, warehouses, companies, branches, UOMs, item groups, tax rules, price lists, and item prices.</p>
        </div>
        {(isPricingTab ? pricingCanEdit : isOrgTab ? orgCanEdit : canEdit) ? (
          <button
            type="button"
            className="nx-btn nx-btn-primary"
            onClick={() =>
              isPricingTab
                ? pricingSectionRef.current?.openCreate()
                : isOrgTab
                  ? orgSectionRef.current?.openCreate()
                  : openCreate()
            }
          >
            <Icon name="plus" size={16} />
            Add {isDelegatedTab ? meta.singular : meta.label.slice(0, -1)}
          </button>
        ) : null}
      </div>

      <div className="nx-tabs" style={{ marginBottom: 16 }}>
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`nx-tab${tab === t.id ? ' is-active' : ''}`}
            onClick={() => switchTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {isOrgTab ? (
        <OrganizationMastersSection
          key={tab}
          ref={orgSectionRef}
          tab={tab}
          notify={notify}
          onCanEditChange={setOrgCanEdit}
        />
      ) : isPricingTab ? (
        <PricingMastersSection
          key={tab}
          ref={pricingSectionRef}
          tab={tab}
          notify={notify}
          onCanEditChange={setPricingCanEdit}
        />
      ) : (
      <>
      <div className="nx-card">
        <div className="nx-toolbar">
          <div className="nx-search-box nx-flex-1">
            <Icon name="search" size={16} />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={`Search ${meta.label.toLowerCase()} by code or name...`}
            />
          </div>
          <select
            className="nx-select"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value)
              setPage(1)
            }}
          >
            <option value="">All statuses</option>
            {statusOptions.map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </div>

        {loading ? (
          <div className="nx-loading-box">Loading {meta.label.toLowerCase()}...</div>
        ) : error ? (
          <div className="nx-error-banner">
            <span>{error}</span>
            <button type="button" className="nx-btn" onClick={reload}>Retry</button>
          </div>
        ) : rows.length === 0 ? (
          <EmptyState
            title={`No ${meta.label.toLowerCase()} yet`}
            description={`Create your first ${meta.label.slice(0, -1).toLowerCase()} record to start managing inventory and workflows.`}
            action={canEdit ? (
              <button type="button" className="nx-btn nx-btn-primary" onClick={openCreate}>
                Add {meta.label.slice(0, -1)}
              </button>
            ) : null}
          />
        ) : (
          <>
            <div className="nx-table-wrap">
              <table className="nx-table">
                <thead>
                  <tr>
                    <th>ID / Code</th>
                    <th>Name</th>
                    {tab === 'item' ? <th>UOM / Group</th> : null}
                    {tab === 'item' ? <th>Buy / Sell</th> : null}
                    {tab === 'item' ? <th>Reorder</th> : null}
                    {(tab === 'customer' || tab === 'supplier') ? <th>Contact</th> : null}
                    {tab === 'customer' ? <th>Credit Limit</th> : null}
                    {tab === 'supplier' ? <th>Lead Time</th> : null}
                    {tab === 'warehouse' ? <th>Default</th> : null}
                    <th>Status</th>
                    {canEdit ? <th className="nx-align-right">Actions</th> : null}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => {
                    const code = r[`${tab}_code`]
                    const title = r[`${tab}_name`]
                    return (
                      <tr key={r.name}>
                        <td>
                          <div className="nx-cell-main">{code}</div>
                          <div className="nx-cell-sub">{r.name}</div>
                        </td>
                        <td>
                          <div className="nx-cell-main">{title}</div>
                          {tab === 'item' && !r.is_stock_item ? <div className="nx-cell-sub">Non-stock</div> : null}
                        </td>
                        {tab === 'item' ? <td>{r.uom} • {r.item_group || 'General'}</td> : null}
                        {tab === 'item' ? <td>{Number(r.standard_buy_rate || 0).toFixed(2)} / {Number(r.standard_sell_rate || 0).toFixed(2)}</td> : null}
                        {tab === 'item' ? <td>{r.reorder_level || 0}</td> : null}
                        {(tab === 'customer' || tab === 'supplier') ? (
                          <td>
                            <div>{r.email || '—'}</div>
                            <div className="nx-cell-sub">{r.phone || ''}</div>
                          </td>
                        ) : null}
                        {tab === 'customer' ? <td>{Number(r.credit_limit || 0).toFixed(2)}</td> : null}
                        {tab === 'supplier' ? <td>{r.lead_time_days || 0}d</td> : null}
                        {tab === 'warehouse' ? <td>{r.is_default ? 'Yes' : 'No'}</td> : null}
                        <td><StatusBadge status={r.status} /></td>
                        {canEdit ? (
                          <td className="nx-align-right">
                            <div className="nx-row-actions">
                              <button type="button" className="nx-btn nx-btn-sm" onClick={() => openEdit(r)}>Edit</button>
                              <button
                                type="button"
                                className={`nx-btn nx-btn-sm${r.status === 'Active' ? ' nx-btn-danger' : ''}`}
                                onClick={() => handleToggleStatus(r)}
                              >
                                {r.status === 'Active' ? 'Deactivate' : 'Activate'}
                              </button>
                            </div>
                          </td>
                        ) : null}
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            <Pagination page={page} pageLength={PAGE_LENGTH} total={data?.total || rows.length} onChange={setPage} />
          </>
        )}
      </div>

      <Modal
        open={modalOpen}
        onClose={closeModal}
        title={editing ? `Edit ${meta.label.slice(0, -1)}: ${editing.name}` : `New ${meta.label.slice(0, -1)}`}
        wide
      >
        {CUSTOMIZABLE_DOCTYPES[tab] && schemaLoading ? (
          <div className="nx-loading-box">Loading form configuration...</div>
        ) : CUSTOMIZABLE_DOCTYPES[tab] && activeSchema ? (
          <CustomizedMasterForm
            schema={activeSchema}
            form={form}
            setForm={setForm}
            onSubmit={handleSubmit}
            onCancel={closeModal}
            saving={saving}
            submitLabel={editing ? 'Save Changes' : `Create ${meta.label.slice(0, -1)}`}
            notify={notify}
          />
        ) : (
        <form onSubmit={handleSubmit} className="nx-form">
          <div className="nx-form-grid">
            <label className="nx-field">
              <span>{meta.codeLabel} *</span>
              <input
                type="text"
                required
                value={form[`${tab}_code`] || ''}
                onChange={(e) => setForm({ ...form, [`${tab}_code`]: e.target.value })}
              />
            </label>
            <label className="nx-field">
              <span>{meta.nameLabel} *</span>
              <input
                type="text"
                required
                value={form[`${tab}_name`] || ''}
                onChange={(e) => setForm({ ...form, [`${tab}_name`]: e.target.value })}
              />
            </label>
            <label className="nx-field">
              <span>Status</span>
              <select value={form.status || 'Active'} onChange={(e) => setForm({ ...form, status: e.target.value })}>
                {statusOptions.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </label>

            {(tab === 'customer' || tab === 'supplier') ? (
              <>
                <label className="nx-field">
                  <span>Email</span>
                  <input type="email" value={form.email || ''} onChange={(e) => setForm({ ...form, email: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>Phone</span>
                  <input type="text" value={form.phone || ''} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>Payment Terms (Days)</span>
                  <input type="number" min="0" value={form.payment_terms_days ?? 30} onChange={(e) => setForm({ ...form, payment_terms_days: Number(e.target.value) })} />
                </label>
                <label className="nx-field">
                  <span>Tax ID / VAT</span>
                  <input type="text" value={form.tax_id || ''} onChange={(e) => setForm({ ...form, tax_id: e.target.value })} />
                </label>
              </>
            ) : null}

            {tab === 'customer' ? (
              <>
                <label className="nx-field">
                  <span>Credit Limit</span>
                  <input type="number" min="0" step="0.01" value={form.credit_limit ?? 0} onChange={(e) => setForm({ ...form, credit_limit: Number(e.target.value) })} />
                </label>
                <label className="nx-field">
                  <span>Billing Address</span>
                  <input type="text" value={form.billing_address || ''} onChange={(e) => setForm({ ...form, billing_address: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>Shipping Address</span>
                  <input type="text" value={form.shipping_address || ''} onChange={(e) => setForm({ ...form, shipping_address: e.target.value })} />
                </label>
              </>
            ) : null}

            {tab === 'supplier' ? (
              <>
                <label className="nx-field">
                  <span>Lead Time (Days)</span>
                  <input type="number" min="0" value={form.lead_time_days ?? 0} onChange={(e) => setForm({ ...form, lead_time_days: Number(e.target.value) })} />
                </label>
                <label className="nx-field">
                  <span>Address</span>
                  <input type="text" value={form.address || ''} onChange={(e) => setForm({ ...form, address: e.target.value })} />
                </label>
              </>
            ) : null}

            {tab === 'item' ? (
              <>
                <label className="nx-field">
                  <span>Item Group</span>
                  <input type="text" value={form.item_group || ''} onChange={(e) => setForm({ ...form, item_group: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>UOM *</span>
                  <input type="text" required value={form.uom || 'Nos'} onChange={(e) => setForm({ ...form, uom: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>Standard Buy Rate</span>
                  <input type="number" min="0" step="0.01" value={form.standard_buy_rate ?? 0} onChange={(e) => setForm({ ...form, standard_buy_rate: Number(e.target.value) })} />
                </label>
                <label className="nx-field">
                  <span>Standard Sell Rate</span>
                  <input type="number" min="0" step="0.01" value={form.standard_sell_rate ?? 0} onChange={(e) => setForm({ ...form, standard_sell_rate: Number(e.target.value) })} />
                </label>
                <label className="nx-field">
                  <span>Reorder Level</span>
                  <input type="number" min="0" step="0.01" value={form.reorder_level ?? 0} onChange={(e) => setForm({ ...form, reorder_level: Number(e.target.value) })} />
                </label>
                <label className="nx-field">
                  <span>Default Warehouse</span>
                  <select value={form.default_warehouse || ''} onChange={(e) => setForm({ ...form, default_warehouse: e.target.value })}>
                    <option value="">None</option>
                    {warehouses.map((w) => <option key={w.name} value={w.name}>{w.warehouse_code} — {w.warehouse_name}</option>)}
                  </select>
                </label>
                <label className="nx-checkbox">
                  <input
                    type="checkbox"
                    checked={Boolean(form.is_stock_item)}
                    onChange={(e) => setForm({ ...form, is_stock_item: e.target.checked ? 1 : 0 })}
                  />
                  <span>Maintain Stock in Ledger</span>
                </label>
              </>
            ) : null}

            {tab === 'warehouse' ? (
              <>
                <label className="nx-field">
                  <span>Address</span>
                  <input type="text" value={form.address || ''} onChange={(e) => setForm({ ...form, address: e.target.value })} />
                </label>
                <label className="nx-checkbox">
                  <input
                    type="checkbox"
                    checked={Boolean(form.is_default)}
                    onChange={(e) => setForm({ ...form, is_default: e.target.checked ? 1 : 0 })}
                  />
                  <span>Default Warehouse</span>
                </label>
              </>
            ) : null}
          </div>

          <div className="nx-modal-foot">
            <button type="button" className="nx-btn" onClick={closeModal}>Cancel</button>
            <button type="submit" className="nx-btn nx-btn-primary" disabled={saving}>
              {saving ? 'Saving...' : editing ? 'Save Changes' : `Create ${meta.label.slice(0, -1)}`}
            </button>
          </div>
        </form>
        )}
      </Modal>
      </>
      )}
    </div>
  )
}
