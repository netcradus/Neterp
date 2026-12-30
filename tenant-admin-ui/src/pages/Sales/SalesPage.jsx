import { useEffect, useState } from 'react'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { Modal } from '../../components/Modal'
import { StatCard } from '../../components/StatCard'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet, apiPost } from '../../services/api'

const INITIAL_CUSTOMER = {
  customer_code: '',
  customer_name: '',
  status: 'Active',
  email: '',
  phone: '',
  credit_limit: '0',
  payment_terms_days: '30',
  tax_id: '',
  billing_address: '',
  shipping_address: '',
  notes: '',
}

const PERM_LABELS = [
  ['read', 'Read'],
  ['write', 'Write'],
  ['create', 'Create'],
  ['delete', 'Delete'],
  ['export', 'Export'],
  ['print', 'Print'],
  ['report', 'Report'],
]

export function SalesPage({ notify }) {
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [modalOpen, setModalOpen] = useState(false)
  const [editingCustomer, setEditingCustomer] = useState(null)
  const [form, setForm] = useState(INITIAL_CUSTOMER)
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [exporting, setExporting] = useState(false)

  useEffect(() => {
    const t = setTimeout(() => setDebouncedSearch(search.trim()), 250)
    return () => clearTimeout(t)
  }, [search])

  const query = useAsyncData(
    () => apiGet('netryx.tenant_api.workspace.get_sales_overview', { search: debouncedSearch }),
    [debouncedSearch],
  )

  const perms = query.data?.permissions || {
    read: 0,
    write: 0,
    create: 0,
    delete: 0,
    export: 0,
    print: 0,
    report: 0,
  }
  const canRead = Boolean(perms.read)
  const canWrite = Boolean(perms.write)
  const canCreate = Boolean(perms.create)
  const canDelete = Boolean(perms.delete)
  const canExport = Boolean(perms.export)
  const canPrint = Boolean(perms.print)
  const canReport = Boolean(perms.report)

  const kpis = query.data?.kpis || {}
  const customers = query.data?.customers || { available: false, rows: [] }
  const quotations = query.data?.quotations || { available: false, rows: [] }
  const salesOrders = query.data?.sales_orders || { available: false, rows: [] }

  const openCreate = () => {
    setEditingCustomer(null)
    setForm(INITIAL_CUSTOMER)
    setFormError('')
    setModalOpen(true)
  }

  const openEdit = (row) => {
    setEditingCustomer(row)
    setForm({
      customer_code: row.customer_code || '',
      customer_name: row.customer_name || '',
      status: row.status || 'Active',
      email: row.email || '',
      phone: row.phone || '',
      credit_limit: String(row.credit_limit ?? 0),
      payment_terms_days: String(row.payment_terms_days ?? 30),
      tax_id: row.tax_id || '',
      billing_address: row.billing_address || '',
      shipping_address: row.shipping_address || '',
      notes: row.notes || '',
    })
    setFormError('')
    setModalOpen(true)
  }

  const handleSave = async (e) => {
    e.preventDefault()
    setFormError('')
    setSaving(true)
    try {
      await apiPost('netryx.tenant_api.masters.save_master', {
        master_type: 'customer',
        name: editingCustomer?.name || null,
        data: {
          customer_code: form.customer_code.trim(),
          customer_name: form.customer_name.trim(),
          status: form.status,
          email: form.email.trim(),
          phone: form.phone.trim(),
          credit_limit: Number(form.credit_limit || 0),
          payment_terms_days: Number(form.payment_terms_days || 0),
          tax_id: form.tax_id.trim(),
          billing_address: form.billing_address.trim(),
          shipping_address: form.shipping_address.trim(),
          notes: form.notes.trim(),
        },
      })
      notify?.(editingCustomer ? 'Customer updated.' : 'Customer created.', 'success')
      setModalOpen(false)
      query.reload()
    } catch (err) {
      setFormError(err?.message || 'Unable to save customer.')
    } finally {
      setSaving(false)
    }
  }

  const handleToggleStatus = async (row) => {
    const nextStatus = row.status === 'Active' ? 'Inactive' : 'Active'
    try {
      await apiPost('netryx.tenant_api.masters.set_master_status', {
        master_type: 'customer',
        name: row.name,
        status: nextStatus,
      })
      notify?.(`Customer marked ${nextStatus}.`, 'success')
      query.reload()
    } catch (err) {
      notify?.(err?.message || 'Unable to update customer status.', 'error')
    }
  }

  const handleDelete = async () => {
    if (!deleteTarget) return
    try {
      await apiPost('netryx.tenant_api.masters.delete_master', {
        master_type: 'customer',
        name: deleteTarget.name,
      })
      notify?.(`Customer ${deleteTarget.customer_code || deleteTarget.name} deleted.`, 'success')
      setDeleteTarget(null)
      query.reload()
    } catch (err) {
      notify?.(err?.message || 'Unable to delete customer.', 'error')
    }
  }

  const handleExportCsv = async () => {
    setExporting(true)
    try {
      const res = await apiGet('netryx.tenant_api.workspace.export_sales_customers_csv', {
        search: debouncedSearch,
      })
      const blob = new Blob([res.csv || ''], { type: 'text/csv;charset=utf-8;' })
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.setAttribute('download', res.filename || 'sales-customers.csv')
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
      URL.revokeObjectURL(url)
      notify?.(`Exported ${res.count ?? 0} customer(s).`, 'success')
    } catch (err) {
      notify?.(err?.message || 'Unable to export customers.', 'error')
    } finally {
      setExporting(false)
    }
  }

  const isPermissionDenied = Boolean(query.error && (
    query.error.toLowerCase().includes('permission') ||
    query.error.toLowerCase().includes('do not have')
  ))

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">Sales Department / Overview</div>
          <h1>Sales Panel</h1>
          <p className="nx-muted">
            Customer operations governed live by your role permissions and module access.
          </p>
        </div>
        <div className="nx-row-actions">
          <button type="button" className="nx-btn" onClick={query.reload}>Refresh</button>
          {canPrint && canRead ? (
            <button type="button" className="nx-btn" onClick={() => window.print()}>Print</button>
          ) : null}
          {canExport && canRead ? (
            <button type="button" className="nx-btn" onClick={handleExportCsv} disabled={exporting}>
              {exporting ? 'Exporting...' : 'Export CSV'}
            </button>
          ) : null}
          {canCreate ? (
            <button type="button" className="nx-btn nx-btn-primary" onClick={openCreate}>
              <Icon name="plus" size={16} />
              New Customer
            </button>
          ) : null}
        </div>
      </div>

      {query.loading ? (
        <div className="nx-card"><div className="nx-loading-box">Loading Sales permissions and records...</div></div>
      ) : query.error ? (
        <div className="nx-card">
          <div className="nx-error-banner">
            <span>
              {isPermissionDenied
                ? `${query.error} Ask your Tenant Admin to enable Read on Netryx Customer under Roles & Permissions.`
                : query.error}
            </span>
            <button type="button" className="nx-btn nx-btn-sm" onClick={query.reload}>Retry</button>
          </div>
        </div>
      ) : (
        <>
          <div className="nx-card" style={{ padding: '10px 14px' }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
              <strong style={{ fontSize: 12.5, marginRight: 4 }}>Effective Permissions (Netryx Customer):</strong>
              {PERM_LABELS.map(([key, label]) => (
                <span key={key} className={`nx-badge ${perms[key] ? 'nx-badge-success' : 'nx-badge-neutral'}`}>
                  {label}: {perms[key] ? 'On' : 'Off'}
                </span>
              ))}
            </div>
          </div>

          {canReport ? (
            <div className="nx-kpi-grid">
              <StatCard label="Total Customers" value={kpis.total_customers ?? 0} subtext="From Netryx Customer master" />
              <StatCard label="Active Customers" value={kpis.active_customers ?? 0} subtext="Currently active accounts" accent />
              {quotations.installed ? (
                <StatCard label="Quotations" value={kpis.quotations_count ?? 0} subtext="From Quotation DocType" />
              ) : null}
              {salesOrders.installed ? (
                <StatCard label="Sales Orders" value={kpis.sales_orders_count ?? 0} subtext="From Sales Order DocType" />
              ) : null}
            </div>
          ) : null}

          <div className="nx-card">
            <div className="nx-card-head">
              <div>
                <h2>Customers</h2>
                <p className="nx-muted">
                  {canWrite || canCreate || canDelete
                    ? 'Manage customer records according to your assigned Sales role permissions.'
                    : 'Read-only customer directory.'}
                </p>
              </div>
              <div className="nx-search-box" style={{ minWidth: 240 }}>
                <Icon name="search" size={16} />
                <input
                  type="search"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search customer code, name, email..."
                />
              </div>
            </div>

            {!customers.available ? (
              <EmptyState title="Customer master unavailable" description="Netryx Customer DocType is not installed on this site." />
            ) : customers.rows.length === 0 ? (
              <EmptyState title="No customers found" description="Try adjusting your search query or create a new customer if permitted." />
            ) : (
              <div className="nx-table-wrap">
                <table className="nx-table">
                  <thead>
                    <tr>
                      <th>Code</th>
                      <th>Customer Name</th>
                      <th>Email</th>
                      <th>Phone</th>
                      <th>Credit Limit</th>
                      <th>Terms (Days)</th>
                      <th>Status</th>
                      {(canWrite || canDelete) ? <th className="nx-align-right">Actions</th> : null}
                    </tr>
                  </thead>
                  <tbody>
                    {customers.rows.map((c) => (
                      <tr key={c.name}>
                        <td><strong>{c.customer_code || c.name}</strong></td>
                        <td>{c.customer_name || c.name}</td>
                        <td>{c.email || '—'}</td>
                        <td>{c.phone || '—'}</td>
                        <td>{Number(c.credit_limit || 0).toLocaleString()}</td>
                        <td>{c.payment_terms_days ?? 0}</td>
                        <td><StatusBadge status={c.status || 'Active'} /></td>
                        {(canWrite || canDelete) ? (
                          <td className="nx-align-right">
                            <div className="nx-row-actions">
                              {canWrite ? (
                                <>
                                  <button type="button" className="nx-btn nx-btn-sm" onClick={() => openEdit(c)}>Edit</button>
                                  <button type="button" className="nx-btn nx-btn-sm" onClick={() => handleToggleStatus(c)}>
                                    {c.status === 'Active' ? 'Deactivate' : 'Activate'}
                                  </button>
                                </>
                              ) : null}
                              {canDelete ? (
                                <button type="button" className="nx-btn nx-btn-sm nx-btn-danger" onClick={() => setDeleteTarget(c)}>
                                  Delete
                                </button>
                              ) : null}
                            </div>
                          </td>
                        ) : null}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {(quotations.installed || salesOrders.installed) ? (
            <div className="nx-two-col">
              {quotations.installed ? (
                <div className="nx-card">
                  <div className="nx-card-head">
                    <div>
                      <h2>Quotations</h2>
                      <p className="nx-muted">Live records from ERPNext Quotation.</p>
                    </div>
                  </div>
                  {!quotations.available ? (
                    <EmptyState title="Permission required" description={quotations.message} />
                  ) : quotations.rows.length === 0 ? (
                    <EmptyState title="No quotations yet" description="No Quotation documents were found." />
                  ) : (
                    <div className="nx-table-wrap">
                      <table className="nx-table">
                        <thead><tr><th>ID</th><th>Party</th><th>Date</th><th>Total</th><th>Status</th></tr></thead>
                        <tbody>
                          {quotations.rows.map((q) => (
                            <tr key={q.name}>
                              <td><strong>{q.name}</strong></td>
                              <td>{q.party_name || '—'}</td>
                              <td>{q.transaction_date || '—'}</td>
                              <td>{q.currency ? `${q.currency} ` : ''}{Number(q.grand_total || 0).toLocaleString()}</td>
                              <td><StatusBadge status={q.status || 'Draft'} /></td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              ) : null}

              {salesOrders.installed ? (
                <div className="nx-card">
                  <div className="nx-card-head">
                    <div>
                      <h2>Sales Orders</h2>
                      <p className="nx-muted">Live records from ERPNext Sales Order.</p>
                    </div>
                  </div>
                  {!salesOrders.available ? (
                    <EmptyState title="Permission required" description={salesOrders.message} />
                  ) : salesOrders.rows.length === 0 ? (
                    <EmptyState title="No sales orders yet" description="No Sales Order documents were found." />
                  ) : (
                    <div className="nx-table-wrap">
                      <table className="nx-table">
                        <thead><tr><th>ID</th><th>Customer</th><th>Date</th><th>Total</th><th>Status</th></tr></thead>
                        <tbody>
                          {salesOrders.rows.map((s) => (
                            <tr key={s.name}>
                              <td><strong>{s.name}</strong></td>
                              <td>{s.customer_name || s.customer || '—'}</td>
                              <td>{s.transaction_date || '—'}</td>
                              <td>{s.currency ? `${s.currency} ` : ''}{Number(s.grand_total || 0).toLocaleString()}</td>
                              <td><StatusBadge status={s.status || 'Draft'} /></td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              ) : null}
            </div>
          ) : null}
        </>
      )}

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingCustomer ? `Edit ${editingCustomer.customer_name || editingCustomer.customer_code}` : 'New Customer'}
        wide
      >
        <form onSubmit={handleSave} className="nx-form">
          {formError ? <div className="nx-error-banner">{formError}</div> : null}
          <div className="nx-form-grid">
            <label className="nx-field">
              <span>Customer Code *</span>
              <input type="text" required value={form.customer_code} onChange={(e) => setForm({ ...form, customer_code: e.target.value })} />
            </label>
            <label className="nx-field">
              <span>Customer Name *</span>
              <input type="text" required value={form.customer_name} onChange={(e) => setForm({ ...form, customer_name: e.target.value })} />
            </label>
            <label className="nx-field">
              <span>Email</span>
              <input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
            </label>
            <label className="nx-field">
              <span>Phone</span>
              <input type="text" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
            </label>
            <label className="nx-field">
              <span>Credit Limit</span>
              <input type="number" min="0" step="0.01" value={form.credit_limit} onChange={(e) => setForm({ ...form, credit_limit: e.target.value })} />
            </label>
            <label className="nx-field">
              <span>Payment Terms (Days)</span>
              <input type="number" min="0" step="1" value={form.payment_terms_days} onChange={(e) => setForm({ ...form, payment_terms_days: e.target.value })} />
            </label>
            <label className="nx-field">
              <span>Tax ID</span>
              <input type="text" value={form.tax_id} onChange={(e) => setForm({ ...form, tax_id: e.target.value })} />
            </label>
            <label className="nx-field">
              <span>Status</span>
              <select value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
                <option value="Active">Active</option>
                <option value="On Hold">On Hold</option>
                <option value="Inactive">Inactive</option>
              </select>
            </label>
            <label className="nx-field" style={{ gridColumn: '1 / -1' }}>
              <span>Billing Address</span>
              <textarea rows={2} value={form.billing_address} onChange={(e) => setForm({ ...form, billing_address: e.target.value })} />
            </label>
            <label className="nx-field" style={{ gridColumn: '1 / -1' }}>
              <span>Notes</span>
              <textarea rows={2} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
            </label>
          </div>
          <div className="nx-modal-foot">
            <button type="button" className="nx-btn" onClick={() => setModalOpen(false)}>Cancel</button>
            <button type="submit" className="nx-btn nx-btn-primary" disabled={saving}>
              {saving ? 'Saving...' : editingCustomer ? 'Save Changes' : 'Create Customer'}
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete customer"
        message={`Permanently delete ${deleteTarget?.customer_name || deleteTarget?.customer_code || ''}?`}
        confirmLabel="Delete"
        danger
        onConfirm={handleDelete}
        onClose={() => setDeleteTarget(null)}
      />
    </div>
  )
}
