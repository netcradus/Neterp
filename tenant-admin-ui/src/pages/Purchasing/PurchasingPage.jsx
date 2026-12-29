import { useEffect, useMemo, useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { Modal } from '../../components/Modal'
import { Pagination } from '../../components/Pagination'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet, apiPost } from '../../services/api'
import { formatMoney, previewLineTotals, validateGrnForm, validatePoForm } from './purchasingValidation'

const PAGE_LENGTH = 15

function todayIso() {
  return new Date().toISOString().slice(0, 10)
}

function emptyPoLine() {
  return { item: '', qty: '1', unit_rate: '0', tax_rule: '', line_note: '' }
}

function initialPoForm(options) {
  const defaultCompany = options?.companies?.[0]
  return {
    company: defaultCompany?.name || '',
    branch: '',
    supplier: options?.suppliers?.[0]?.name || '',
    warehouse: options?.warehouses?.[0]?.name || '',
    price_list: '',
    currency: defaultCompany?.default_currency || 'INR',
    order_date: todayIso(),
    expected_delivery_date: '',
    remarks: '',
    items: [emptyPoLine()],
  }
}

export function PurchasingPage({ notify }) {
  const [tab, setTab] = useState('po')
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [page, setPage] = useState(1)

  const [poModalOpen, setPoModalOpen] = useState(false)
  const [editingPoName, setEditingPoName] = useState(null)
  const [poForm, setPoForm] = useState(() => initialPoForm(null))
  const [poErrors, setPoErrors] = useState([])
  const [savingPo, setSavingPo] = useState(false)

  const [detailPo, setDetailPo] = useState(null)
  const [detailPr, setDetailPr] = useState(null)

  const [grnModalOpen, setGrnModalOpen] = useState(false)
  const [grnTargetPo, setGrnTargetPo] = useState(null)
  const [grnForm, setGrnForm] = useState({ purchase_order: '', warehouse: '', posting_date: todayIso(), remarks: '', items: [] })
  const [grnErrors, setGrnErrors] = useState([])
  const [savingGrn, setSavingGrn] = useState(false)

  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedSearch(search)
      setPage(1)
    }, 250)
    return () => clearTimeout(t)
  }, [search])

  const optionsQuery = useAsyncData(() => apiGet('netryx.tenant_api.purchasing.get_purchasing_options'), [])
  const options = optionsQuery.data || {}
  const canEdit = Boolean(options.can_edit)

  const listQuery = useAsyncData(
    () =>
      apiGet(
        tab === 'po'
          ? 'netryx.tenant_api.purchasing.list_purchase_orders'
          : 'netryx.tenant_api.purchasing.list_purchase_receipts',
        {
          search: debouncedSearch,
          status: statusFilter,
          limit: PAGE_LENGTH,
          offset: (page - 1) * PAGE_LENGTH,
        },
      ),
    [tab, debouncedSearch, statusFilter, page],
  )

  const itemsByName = useMemo(
    () => Object.fromEntries((options.items || []).map((i) => [i.name, i])),
    [options.items],
  )
  const taxByName = useMemo(
    () => Object.fromEntries((options.tax_rules || []).map((t) => [t.name, t])),
    [options.tax_rules],
  )
  const branchesForCompany = useMemo(
    () => (options.branches || []).filter((b) => !poForm.company || b.company === poForm.company),
    [options.branches, poForm.company],
  )

  const poPreviewTotals = useMemo(() => {
    let subtotal = 0
    let taxTotal = 0
    let grandTotal = 0
    for (const line of poForm.items || []) {
      const rate = taxByName[line.tax_rule]?.tax_rate || 0
      const p = previewLineTotals(line.qty, line.unit_rate, rate, 2)
      subtotal += p.subtotal
      taxTotal += p.taxAmount
      grandTotal += p.total
    }
    return { subtotal, taxTotal, grandTotal }
  }, [poForm.items, taxByName])

  const rows = listQuery.data?.rows || []
  const total = listQuery.data?.total || 0
  const statusOptions = tab === 'po' ? options.po_statuses || [] : options.grn_statuses || []

  const openCreatePo = () => {
    setEditingPoName(null)
    setPoForm(initialPoForm(options))
    setPoErrors([])
    setPoModalOpen(true)
  }

  const openEditPo = async (name) => {
    try {
      const po = await apiGet('netryx.tenant_api.purchasing.get_purchase_order', { name })
      setEditingPoName(po.name)
      setPoForm({
        company: po.company,
        branch: po.branch || '',
        supplier: po.supplier,
        warehouse: po.warehouse,
        price_list: po.price_list || '',
        currency: po.currency || 'INR',
        order_date: po.order_date || todayIso(),
        expected_delivery_date: po.expected_delivery_date || '',
        remarks: po.remarks || '',
        items: (po.items || []).map((r) => ({
          item: r.item,
          qty: String(r.qty),
          unit_rate: String(r.unit_rate),
          tax_rule: r.tax_rule || '',
          line_note: r.line_note || '',
        })),
      })
      setPoErrors([])
      setPoModalOpen(true)
    } catch (err) {
      notify(err.message || 'Could not load Purchase Order.', 'error')
    }
  }

  const openPoDetail = async (name) => {
    try {
      const po = await apiGet('netryx.tenant_api.purchasing.get_purchase_order', { name })
      setDetailPo(po)
    } catch (err) {
      notify(err.message || 'Could not load Purchase Order.', 'error')
    }
  }

  const openPrDetail = async (name) => {
    try {
      const pr = await apiGet('netryx.tenant_api.purchasing.get_purchase_receipt', { name })
      setDetailPr(pr)
    } catch (err) {
      notify(err.message || 'Could not load Purchase Receipt.', 'error')
    }
  }

  const handleSavePo = async (e) => {
    e.preventDefault()
    const check = validatePoForm(poForm, itemsByName, taxByName)
    if (!check.ok) {
      setPoErrors(check.errors)
      return
    }
    setPoErrors([])
    setSavingPo(true)
    try {
      await apiPost('netryx.tenant_api.purchasing.save_purchase_order', {
        data: JSON.stringify(check.payload),
        name: editingPoName || undefined,
      })
      notify(editingPoName ? 'Purchase Order updated.' : 'Purchase Order created.', 'success')
      setPoModalOpen(false)
      listQuery.reload()
    } catch (err) {
      setPoErrors([err.message || 'Failed to save Purchase Order.'])
    } finally {
      setSavingPo(false)
    }
  }

  const handleTransitionPo = async (poName, action, label) => {
    try {
      const updated = await apiPost('netryx.tenant_api.purchasing.transition_purchase_order', {
        name: poName,
        action,
      })
      notify(`Purchase Order ${label}.`, 'success')
      if (detailPo?.name === poName) setDetailPo({ ...detailPo, ...updated })
      listQuery.reload()
    } catch (err) {
      notify(err.message || `Failed to ${label.toLowerCase()} Purchase Order.`, 'error')
    }
  }

  const openCreateGrn = async (poName) => {
    try {
      const po = await apiGet('netryx.tenant_api.purchasing.get_purchase_order', { name: poName })
      const openLines = (po.items || []).filter((r) => Number(r.remaining_qty) > 0)
      if (openLines.length === 0) {
        notify('All lines on this Purchase Order are already received.', 'info')
        return
      }
      setGrnTargetPo(po)
      setGrnForm({
        purchase_order: po.name,
        warehouse: po.warehouse,
        posting_date: todayIso(),
        remarks: '',
        items: openLines.map((r) => ({
          source_line_ref: r.name,
          item_code: r.item_code,
          item_name: r.item_name,
          uom: r.uom,
          ordered_qty: r.qty,
          received_qty: r.received_qty,
          remaining_qty: r.remaining_qty,
          qty: String(r.remaining_qty),
          line_note: '',
        })),
      })
      setGrnErrors([])
      setGrnModalOpen(true)
    } catch (err) {
      notify(err.message || 'Failed to prepare Goods Received Note.', 'error')
    }
  }

  const handleCreateGrn = async (e) => {
    e.preventDefault()
    if (!grnTargetPo) return
    const poLinesByRef = Object.fromEntries((grnTargetPo.items || []).map((l) => [l.name, l]))
    const check = validateGrnForm(grnForm, poLinesByRef, itemsByName)
    if (!check.ok) {
      setGrnErrors(check.errors)
      return
    }
    setGrnErrors([])
    setSavingGrn(true)
    try {
      const created = await apiPost('netryx.tenant_api.purchasing.create_purchase_receipt', {
        data: JSON.stringify(check.payload),
        post_immediately: 1,
      })
      notify(`GRN ${created.name} posted to Stock Ledger.`, 'success')
      setGrnModalOpen(false)
      setDetailPo(null)
      listQuery.reload()
    } catch (err) {
      setGrnErrors([err.message || 'Failed to post Goods Received Note.'])
    } finally {
      setSavingGrn(false)
    }
  }

  const updatePoLine = (idx, patch) => {
    setPoForm((prev) => {
      const next = [...prev.items]
      const updated = { ...next[idx], ...patch }
      if (patch.item && itemsByName[patch.item] && (next[idx].unit_rate === '0' || !next[idx].unit_rate)) {
        updated.unit_rate = String(itemsByName[patch.item].standard_buy_rate || 0)
      }
      next[idx] = updated
      return { ...prev, items: next }
    })
  }

  return (
    <div className="nx-page">
      <div className="nx-page-header">
        <div>
          <div className="nx-crumb">Tenant Admin / Purchasing</div>
          <h1>Purchasing</h1>
          <p className="nx-muted">Manage Purchase Orders, approvals, partial Goods Received Notes (GRN), and stock receipts.</p>
        </div>
        {canEdit && tab === 'po' ? (
          <button type="button" className="nx-btn nx-btn-primary" onClick={openCreatePo}>
            <Icon name="plus" size={16} />
            New Purchase Order
          </button>
        ) : null}
      </div>

      <div className="nx-tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'po'}
          className={`nx-tab${tab === 'po' ? ' is-active' : ''}`}
          onClick={() => { setTab('po'); setStatusFilter(''); setPage(1) }}
        >
          Purchase Orders
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'grn'}
          className={`nx-tab${tab === 'grn' ? ' is-active' : ''}`}
          onClick={() => { setTab('grn'); setStatusFilter(''); setPage(1) }}
        >
          Goods Received Notes (GRN)
        </button>
      </div>

      <div className="nx-card">
        <div className="nx-toolbar">
          <div className="nx-search-box nx-flex-1">
            <Icon name="search" size={15} />
            <input
              type="text"
              placeholder={tab === 'po' ? 'Search PO number or supplier...' : 'Search GRN, PO number, or supplier...'}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <select
            className="nx-select"
            value={statusFilter}
            onChange={(e) => { setStatusFilter(e.target.value); setPage(1) }}
          >
            <option value="">All Statuses</option>
            {statusOptions.map((st) => (
              <option key={st} value={st}>{st}</option>
            ))}
          </select>
        </div>

        {listQuery.loading ? (
          <div className="nx-empty-inline">Loading purchasing records...</div>
        ) : listQuery.error ? (
          <div className="nx-error-banner">{listQuery.error}</div>
        ) : listQuery.data?.available === false ? (
          <EmptyState
            icon="inventory"
            title="Purchasing DocTypes not migrated"
            description="Run bench migrate to install Netryx Purchase Order and Netryx Purchase Receipt on this site."
          />
        ) : rows.length === 0 ? (
          <EmptyState
            icon="inventory"
            title={tab === 'po' ? 'No Purchase Orders yet' : 'No Goods Received Notes yet'}
            description={tab === 'po' ? 'Create a Purchase Order to start procurement.' : 'Post a GRN from an Approved Purchase Order.'}
          />
        ) : tab === 'po' ? (
          <div className="nx-table-wrap">
            <table className="nx-table">
              <thead>
                <tr>
                  <th>PO #</th>
                  <th>Supplier</th>
                  <th>Order Date</th>
                  <th>Qty (Rec / Ord)</th>
                  <th>Grand Total</th>
                  <th>Status</th>
                  <th className="nx-text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.name}>
                    <td><strong>{row.name}</strong></td>
                    <td>{row.supplier_name || row.supplier}</td>
                    <td>{row.order_date}</td>
                    <td>{row.received_qty_total} / {row.total_qty}</td>
                    <td>{formatMoney(row.grand_total, row.currency, row.currency_precision)}</td>
                    <td><StatusBadge status={row.status} /></td>
                    <td className="nx-text-right">
                      <div className="nx-btn-group">
                        <button type="button" className="nx-btn nx-btn-ghost nx-btn-sm" onClick={() => openPoDetail(row.name)}>View</button>
                        {canEdit && row.status === 'Draft' ? (
                          <button type="button" className="nx-btn nx-btn-ghost nx-btn-sm" onClick={() => openEditPo(row.name)}>Edit</button>
                        ) : null}
                        {canEdit && (row.status === 'Approved' || row.status === 'Partially Received') ? (
                          <button type="button" className="nx-btn nx-btn-primary nx-btn-sm" onClick={() => openCreateGrn(row.name)}>Receive GRN</button>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="nx-table-wrap">
            <table className="nx-table">
              <thead>
                <tr>
                  <th>GRN #</th>
                  <th>Purchase Order</th>
                  <th>Supplier</th>
                  <th>Warehouse</th>
                  <th>Posting Date</th>
                  <th>Total Qty</th>
                  <th>Status</th>
                  <th className="nx-text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.name}>
                    <td><strong>{row.name}</strong></td>
                    <td>{row.purchase_order}</td>
                    <td>{row.supplier_name || row.supplier}</td>
                    <td>{row.warehouse}</td>
                    <td>{row.posting_date}</td>
                    <td>{row.total_qty}</td>
                    <td><StatusBadge status={row.status} /></td>
                    <td className="nx-text-right">
                      <button type="button" className="nx-btn nx-btn-ghost nx-btn-sm" onClick={() => openPrDetail(row.name)}>View</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <Pagination page={page} pageLength={PAGE_LENGTH} total={total} onPageChange={setPage} />
      </div>

      <Modal open={poModalOpen} title={editingPoName ? `Edit ${editingPoName}` : 'New Purchase Order'} onClose={() => setPoModalOpen(false)} wide>
        <form onSubmit={handleSavePo} className="nx-form">
          {poErrors.length > 0 ? (
            <div className="nx-error-banner" role="alert">
              {poErrors.map((err, i) => <div key={i}>{err}</div>)}
            </div>
          ) : null}
          <div className="nx-form-grid">
            <label className="nx-field">
              <span>Company *</span>
              <select value={poForm.company} onChange={(e) => setPoForm({ ...poForm, company: e.target.value, branch: '' })} required>
                <option value="">Select company...</option>
                {(options.companies || []).map((c) => <option key={c.name} value={c.name}>{c.company_code} — {c.company_name}</option>)}
              </select>
            </label>
            <label className="nx-field">
              <span>Branch</span>
              <select value={poForm.branch} onChange={(e) => setPoForm({ ...poForm, branch: e.target.value })}>
                <option value="">None</option>
                {branchesForCompany.map((b) => <option key={b.name} value={b.name}>{b.branch_code} — {b.branch_name}</option>)}
              </select>
            </label>
            <label className="nx-field">
              <span>Supplier *</span>
              <select value={poForm.supplier} onChange={(e) => setPoForm({ ...poForm, supplier: e.target.value })} required>
                <option value="">Select supplier...</option>
                {(options.suppliers || []).map((s) => <option key={s.name} value={s.name}>{s.supplier_code} — {s.supplier_name}</option>)}
              </select>
            </label>
            <label className="nx-field">
              <span>Target Warehouse *</span>
              <select value={poForm.warehouse} onChange={(e) => setPoForm({ ...poForm, warehouse: e.target.value })} required>
                <option value="">Select warehouse...</option>
                {(options.warehouses || []).map((w) => <option key={w.name} value={w.name}>{w.warehouse_code} — {w.warehouse_name}</option>)}
              </select>
            </label>
            <label className="nx-field">
              <span>Order Date *</span>
              <input type="date" value={poForm.order_date} onChange={(e) => setPoForm({ ...poForm, order_date: e.target.value })} required />
            </label>
            <label className="nx-field">
              <span>Expected Delivery</span>
              <input type="date" value={poForm.expected_delivery_date} onChange={(e) => setPoForm({ ...poForm, expected_delivery_date: e.target.value })} />
            </label>
            <label className="nx-field">
              <span>Buying Price List</span>
              <select value={poForm.price_list} onChange={(e) => {
                const pl = (options.price_lists || []).find((p) => p.name === e.target.value)
                setPoForm({ ...poForm, price_list: e.target.value, currency: pl?.currency || poForm.currency })
              }}>
                <option value="">Manual Rates</option>
                {(options.price_lists || []).map((p) => <option key={p.name} value={p.name}>{p.price_list_name} ({p.currency})</option>)}
              </select>
            </label>
            <label className="nx-field">
              <span>Currency *</span>
              <input type="text" maxLength={3} value={poForm.currency} onChange={(e) => setPoForm({ ...poForm, currency: e.target.value.toUpperCase() })} required />
            </label>
          </div>

          <div className="nx-section-header">
            <h3>Order Lines</h3>
            <button type="button" className="nx-btn nx-btn-ghost nx-btn-sm" onClick={() => setPoForm({ ...poForm, items: [...poForm.items, emptyPoLine()] })}>
              <Icon name="plus" size={14} /> Add Line
            </button>
          </div>
          <div className="nx-table-wrap">
            <table className="nx-table">
              <thead>
                <tr>
                  <th>Item</th>
                  <th>Qty</th>
                  <th>Unit Rate</th>
                  <th>Tax Rule</th>
                  <th>Est. Total</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {poForm.items.map((line, idx) => {
                  const meta = itemsByName[line.item]
                  const taxRate = taxByName[line.tax_rule]?.tax_rate || 0
                  const prev = previewLineTotals(line.qty, line.unit_rate, taxRate, 2)
                  return (
                    <tr key={idx}>
                      <td>
                        <select value={line.item} onChange={(e) => updatePoLine(idx, { item: e.target.value })} required>
                          <option value="">Select item...</option>
                          {(options.items || []).map((it) => <option key={it.name} value={it.name}>{it.item_code} — {it.item_name} ({it.uom})</option>)}
                        </select>
                      </td>
                      <td>
                        <input
                          type="number"
                          step={meta?.must_be_whole_number ? '1' : 'any'}
                          min="0"
                          value={line.qty}
                          onChange={(e) => updatePoLine(idx, { qty: e.target.value })}
                          required
                        />
                      </td>
                      <td>
                        <input type="number" step="any" min="0" value={line.unit_rate} onChange={(e) => updatePoLine(idx, { unit_rate: e.target.value })} required />
                      </td>
                      <td>
                        <select value={line.tax_rule} onChange={(e) => updatePoLine(idx, { tax_rule: e.target.value })}>
                          <option value="">No Tax</option>
                          {(options.tax_rules || []).map((t) => <option key={t.name} value={t.name}>{t.tax_code} ({t.tax_rate}%)</option>)}
                        </select>
                      </td>
                      <td>{formatMoney(prev.total, poForm.currency, 2)}</td>
                      <td>
                        {poForm.items.length > 1 ? (
                          <button type="button" className="nx-btn nx-btn-ghost nx-btn-sm" onClick={() => setPoForm({ ...poForm, items: poForm.items.filter((_, i) => i !== idx) })}>Remove</button>
                        ) : null}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <div className="nx-muted" style={{ textAlign: 'right', marginTop: 8 }}>
            Preview — Subtotal: {formatMoney(poPreviewTotals.subtotal, poForm.currency)} | Tax: {formatMoney(poPreviewTotals.taxTotal, poForm.currency)} | <strong>Total: {formatMoney(poPreviewTotals.grandTotal, poForm.currency)}</strong> (recomputed server-side on save)
          </div>
          <label className="nx-field">
            <span>Remarks</span>
            <textarea rows={2} value={poForm.remarks} onChange={(e) => setPoForm({ ...poForm, remarks: e.target.value })} />
          </label>
          <div className="nx-modal-actions">
            <button type="button" className="nx-btn nx-btn-ghost" onClick={() => setPoModalOpen(false)}>Cancel</button>
            <button type="submit" className="nx-btn nx-btn-primary" disabled={savingPo}>{savingPo ? 'Saving...' : 'Save Draft PO'}</button>
          </div>
        </form>
      </Modal>

      <Modal open={Boolean(detailPo)} title={detailPo ? `Purchase Order ${detailPo.name}` : ''} onClose={() => setDetailPo(null)} wide>
        {detailPo ? (
          <div>
            <div className="nx-detail-grid">
              <div><strong>Supplier:</strong> {detailPo.supplier_name}</div>
              <div><strong>Status:</strong> <StatusBadge status={detailPo.status} /></div>
              <div><strong>Company:</strong> {detailPo.company}{detailPo.branch ? ` / ${detailPo.branch}` : ''}</div>
              <div><strong>Warehouse:</strong> {detailPo.warehouse}</div>
              <div><strong>Order Date:</strong> {detailPo.order_date}</div>
              <div><strong>Grand Total:</strong> {formatMoney(detailPo.grand_total, detailPo.currency, detailPo.currency_precision)}</div>
            </div>
            <div className="nx-table-wrap" style={{ marginTop: 12 }}>
              <table className="nx-table">
                <thead>
                  <tr><th>Item</th><th>UOM</th><th>Ordered</th><th>Received</th><th>Remaining</th><th>Rate</th><th>Tax</th><th>Total</th></tr>
                </thead>
                <tbody>
                  {(detailPo.items || []).map((r) => (
                    <tr key={r.name}>
                      <td>{r.item_code} — {r.item_name}</td>
                      <td>{r.uom}</td>
                      <td>{r.qty}</td>
                      <td>{r.received_qty}</td>
                      <td>{r.remaining_qty}</td>
                      <td>{r.unit_rate}</td>
                      <td>{r.tax_code ? `${r.tax_code} (${r.tax_rate}%)` : '—'}</td>
                      <td>{formatMoney(r.line_total, detailPo.currency, detailPo.currency_precision)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {canEdit ? (
              <div className="nx-modal-actions" style={{ marginTop: 16 }}>
                {detailPo.status === 'Draft' ? (
                  <>
                    <button type="button" className="nx-btn nx-btn-ghost" onClick={() => handleTransitionPo(detailPo.name, 'submit_for_approval', 'Submitted')}>Submit for Approval</button>
                    <button type="button" className="nx-btn nx-btn-primary" onClick={() => handleTransitionPo(detailPo.name, 'approve', 'Approved')}>Approve</button>
                    <button type="button" className="nx-btn nx-btn-ghost" onClick={() => handleTransitionPo(detailPo.name, 'cancel', 'Cancelled')}>Cancel</button>
                  </>
                ) : null}
                {detailPo.status === 'Pending Approval' ? (
                  <>
                    <button type="button" className="nx-btn nx-btn-ghost" onClick={() => handleTransitionPo(detailPo.name, 'reject_to_draft', 'Returned to Draft')}>Return to Draft</button>
                    <button type="button" className="nx-btn nx-btn-primary" onClick={() => handleTransitionPo(detailPo.name, 'approve', 'Approved')}>Approve</button>
                  </>
                ) : null}
                {(detailPo.status === 'Approved' || detailPo.status === 'Partially Received') ? (
                  <>
                    <button type="button" className="nx-btn nx-btn-primary" onClick={() => openCreateGrn(detailPo.name)}>Receive GRN</button>
                    <button type="button" className="nx-btn nx-btn-ghost" onClick={() => handleTransitionPo(detailPo.name, 'close', 'Closed')}>Close PO</button>
                    {detailPo.status === 'Approved' && Number(detailPo.received_qty_total) === 0 ? (
                      <button type="button" className="nx-btn nx-btn-ghost" onClick={() => handleTransitionPo(detailPo.name, 'cancel', 'Cancelled')}>Cancel</button>
                    ) : null}
                  </>
                ) : null}
              </div>
            ) : null}
          </div>
        ) : null}
      </Modal>

      <Modal open={grnModalOpen} title={grnTargetPo ? `Post GRN for ${grnTargetPo.name}` : 'Post GRN'} onClose={() => setGrnModalOpen(false)} wide>
        <form onSubmit={handleCreateGrn} className="nx-form">
          {grnErrors.length > 0 ? (
            <div className="nx-error-banner" role="alert">
              {grnErrors.map((err, i) => <div key={i}>{err}</div>)}
            </div>
          ) : null}
          <div className="nx-form-grid">
            <label className="nx-field">
              <span>Warehouse *</span>
              <select value={grnForm.warehouse} onChange={(e) => setGrnForm({ ...grnForm, warehouse: e.target.value })} required>
                {(options.warehouses || []).map((w) => <option key={w.name} value={w.name}>{w.warehouse_code} — {w.warehouse_name}</option>)}
              </select>
            </label>
            <label className="nx-field">
              <span>Posting Date *</span>
              <input type="date" value={grnForm.posting_date} onChange={(e) => setGrnForm({ ...grnForm, posting_date: e.target.value })} required />
            </label>
          </div>
          <div className="nx-table-wrap">
            <table className="nx-table">
              <thead>
                <tr><th>Item</th><th>UOM</th><th>Ordered</th><th>Already Received</th><th>Remaining</th><th>Receive Now</th></tr>
              </thead>
              <tbody>
                {grnForm.items.map((line, idx) => (
                  <tr key={line.source_line_ref}>
                    <td>{line.item_code} — {line.item_name}</td>
                    <td>{line.uom}</td>
                    <td>{line.ordered_qty}</td>
                    <td>{line.received_qty}</td>
                    <td>{line.remaining_qty}</td>
                    <td>
                      <input
                        type="number"
                        step="any"
                        min="0"
                        max={line.remaining_qty}
                        value={line.qty}
                        onChange={(e) => {
                          const next = [...grnForm.items]
                          next[idx] = { ...next[idx], qty: e.target.value }
                          setGrnForm({ ...grnForm, items: next })
                        }}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <label className="nx-field">
            <span>Remarks</span>
            <textarea rows={2} value={grnForm.remarks} onChange={(e) => setGrnForm({ ...grnForm, remarks: e.target.value })} />
          </label>
          <div className="nx-modal-actions">
            <button type="button" className="nx-btn nx-btn-ghost" onClick={() => setGrnModalOpen(false)}>Cancel</button>
            <button type="submit" className="nx-btn nx-btn-primary" disabled={savingGrn}>{savingGrn ? 'Posting...' : 'Post GRN to Stock Ledger'}</button>
          </div>
        </form>
      </Modal>

      <Modal open={Boolean(detailPr)} title={detailPr ? `GRN ${detailPr.name}` : ''} onClose={() => setDetailPr(null)} wide>
        {detailPr ? (
          <div>
            <div className="nx-detail-grid">
              <div><strong>Purchase Order:</strong> {detailPr.purchase_order}</div>
              <div><strong>Status:</strong> <StatusBadge status={detailPr.status} /></div>
              <div><strong>Supplier:</strong> {detailPr.supplier_name}</div>
              <div><strong>Warehouse:</strong> {detailPr.warehouse}</div>
              <div><strong>Posting Date:</strong> {detailPr.posting_date}</div>
              <div><strong>Posted By:</strong> {detailPr.posted_by || '—'}</div>
            </div>
            <div className="nx-table-wrap" style={{ marginTop: 12 }}>
              <table className="nx-table">
                <thead><tr><th>Item</th><th>UOM</th><th>Qty Received</th><th>Rate</th><th>Total</th></tr></thead>
                <tbody>
                  {(detailPr.items || []).map((r) => (
                    <tr key={r.name}>
                      <td>{r.item_code} — {r.item_name}</td>
                      <td>{r.uom}</td>
                      <td>{r.qty}</td>
                      <td>{r.unit_rate}</td>
                      <td>{formatMoney(r.line_total, detailPr.currency, detailPr.currency_precision)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {(detailPr.stock_ledger_entries || []).length > 0 ? (
              <div style={{ marginTop: 14 }}>
                <h4>Stock Ledger Entries</h4>
                <div className="nx-table-wrap">
                  <table className="nx-table">
                    <thead><tr><th>SLE #</th><th>Item</th><th>Warehouse</th><th>Qty Δ</th><th>Balance After</th><th>Valuation Rate</th></tr></thead>
                    <tbody>
                      {detailPr.stock_ledger_entries.map((s) => (
                        <tr key={s.name}>
                          <td>{s.name}</td>
                          <td>{s.item}</td>
                          <td>{s.warehouse}</td>
                          <td>+{s.qty_delta}</td>
                          <td>{s.balance_qty_after}</td>
                          <td>{s.valuation_rate}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : null}
          </div>
        ) : null}
      </Modal>
    </div>
  )
}
