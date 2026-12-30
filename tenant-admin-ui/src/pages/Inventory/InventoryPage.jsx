import { useMemo, useState } from 'react'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { Modal } from '../../components/Modal'
import { Pagination } from '../../components/Pagination'
import { StatCard } from '../../components/StatCard'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet, apiPost } from '../../services/api'

const PAGE_LENGTH = 20
const TABS = [
  { id: 'balances', label: 'Stock Balance' },
  { id: 'ledger', label: 'Stock Ledger' },
  { id: 'transfers', label: 'Stock Transfers' },
  { id: 'adjustments', label: 'Stock Adjustments' },
]
const VOUCHER_TYPES = ['Netryx Stock Transfer', 'Netryx Stock Adjustment']

function todayIso() {
  return new Date().toISOString().slice(0, 10)
}

function emptyLine(defaultItem = null) {
  return {
    item: defaultItem?.name || '',
    qty: '1',
    valuation_rate: String(defaultItem?.standard_buy_rate ?? 0),
    line_note: '',
  }
}

export function InventoryPage({ notify }) {
  const [tab, setTab] = useState('balances')
  const [search, setSearch] = useState('')
  const [warehouseFilter, setWarehouseFilter] = useState('')
  const [itemFilter, setItemFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [directionFilter, setDirectionFilter] = useState('')
  const [voucherDoctypeFilter, setVoucherDoctypeFilter] = useState('')
  const [voucherNameFilter, setVoucherNameFilter] = useState('')
  const [page, setPage] = useState(1)
  const [refreshKey, setRefreshKey] = useState(0)

  const [txModal, setTxModal] = useState(null) // 'transfer' | 'adjustment' | null
  const [saving, setSaving] = useState(false)
  const [confirmCancel, setConfirmCancel] = useState(null) // { type, name }

  const [transferForm, setTransferForm] = useState({
    posting_date: todayIso(),
    from_warehouse: '',
    to_warehouse: '',
    remarks: '',
    submit: 1,
    items: [emptyLine()],
  })
  const [adjForm, setAdjForm] = useState({
    posting_date: todayIso(),
    warehouse: '',
    adjustment_type: 'Opening',
    direction: 'Increase',
    reason: '',
    submit: 1,
    items: [emptyLine()],
  })

  const bump = () => setRefreshKey((k) => k + 1)

  const optionsQuery = useAsyncData(() => apiGet('netryx.tenant_api.masters.get_master_options'), [refreshKey])
  const balancesQuery = useAsyncData(
    () => apiGet('netryx.tenant_api.inventory.get_stock_balances', { search, warehouse: warehouseFilter, item: itemFilter }),
    [search, warehouseFilter, itemFilter, refreshKey],
  )
  const ledgerQuery = useAsyncData(
    () =>
      tab === 'ledger'
        ? apiGet('netryx.tenant_api.inventory.get_stock_ledger', {
            warehouse: warehouseFilter,
            item: itemFilter,
            voucher_doctype: voucherDoctypeFilter,
            voucher_name: voucherNameFilter.trim(),
            limit: PAGE_LENGTH,
            offset: (page - 1) * PAGE_LENGTH,
          })
        : Promise.resolve(null),
    [tab, warehouseFilter, itemFilter, voucherDoctypeFilter, voucherNameFilter, page, refreshKey],
  )
  const transfersQuery = useAsyncData(
    () =>
      tab === 'transfers'
        ? apiGet('netryx.tenant_api.inventory.list_stock_transfers', {
            status: statusFilter, warehouse: warehouseFilter, limit: PAGE_LENGTH, offset: (page - 1) * PAGE_LENGTH,
          })
        : Promise.resolve(null),
    [tab, statusFilter, warehouseFilter, page, refreshKey],
  )
  const adjustmentsQuery = useAsyncData(
    () =>
      tab === 'adjustments'
        ? apiGet('netryx.tenant_api.inventory.list_stock_adjustments', {
            status: statusFilter,
            warehouse: warehouseFilter,
            direction: directionFilter,
            limit: PAGE_LENGTH,
            offset: (page - 1) * PAGE_LENGTH,
          })
        : Promise.resolve(null),
    [tab, statusFilter, warehouseFilter, directionFilter, page, refreshKey],
  )

  const warehouses = useMemo(() => optionsQuery.data?.warehouses || [], [optionsQuery.data])
  const stockItems = useMemo(
    () => (optionsQuery.data?.items || []).filter((i) => Number(i.is_stock_item)),
    [optionsQuery.data],
  )
  const canEdit = Boolean(balancesQuery.data?.can_edit)

  const warehouseLabelByName = useMemo(
    () =>
      Object.fromEntries(
        warehouses.map((w) => [w.name, `${w.warehouse_code} — ${w.warehouse_name}`]),
      ),
    [warehouses],
  )
  const itemByName = useMemo(
    () => Object.fromEntries(stockItems.map((i) => [i.name, i])),
    [stockItems],
  )

  const openTransfer = () => {
    const firstItem = stockItems[0] || null
    const defaultFrom = firstItem?.default_warehouse || warehouses[0]?.name || ''
    const defaultTo = warehouses.find((w) => w.name !== defaultFrom)?.name || ''
    setTransferForm({
      posting_date: todayIso(),
      from_warehouse: defaultFrom,
      to_warehouse: defaultTo,
      remarks: '',
      submit: 1,
      items: [emptyLine(firstItem)],
    })
    setTxModal('transfer')
  }

  const openAdjustment = () => {
    const firstItem = stockItems[0] || null
    setAdjForm({
      posting_date: todayIso(),
      warehouse: firstItem?.default_warehouse || warehouses[0]?.name || '',
      adjustment_type: 'Opening',
      direction: 'Increase',
      reason: '',
      submit: 1,
      items: [emptyLine(firstItem)],
    })
    setTxModal('adjustment')
  }

  const updateFormLine = (setter, index, patch) => {
    setter((prev) => ({
      ...prev,
      items: prev.items.map((line, i) => (i === index ? { ...line, ...patch } : line)),
    }))
  }

  const addFormLine = (setter) => {
    setter((prev) => ({ ...prev, items: [...prev.items, emptyLine(stockItems[0] || null)] }))
  }

  const removeFormLine = (setter, index) => {
    setter((prev) => ({
      ...prev,
      items: prev.items.length > 1 ? prev.items.filter((_, i) => i !== index) : prev.items,
    }))
  }

  const handleSelectItemInLine = (setter, formType, index, itemName) => {
    const item = itemByName[itemName]
    setter((prev) => {
      const next = {
        ...prev,
        items: prev.items.map((line, i) =>
          i === index
            ? {
                ...line,
                item: itemName,
                valuation_rate: String(item?.standard_buy_rate ?? line.valuation_rate ?? 0),
              }
            : line,
        ),
      }
      if (index === 0 && item?.default_warehouse) {
        if (formType === 'adjustment' && !prev.warehouse) {
          next.warehouse = item.default_warehouse
        } else if (formType === 'transfer' && !prev.from_warehouse) {
          next.from_warehouse = item.default_warehouse
        }
      }
      return next
    })
  }

  const submitTransfer = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      const res = await apiPost('netryx.tenant_api.inventory.create_stock_transfer', {
        posting_date: transferForm.posting_date,
        from_warehouse: transferForm.from_warehouse,
        to_warehouse: transferForm.to_warehouse,
        remarks: transferForm.remarks,
        submit: transferForm.submit,
        items: transferForm.items.map((l) => ({
          item: l.item,
          qty: Number(l.qty),
          valuation_rate: Number(l.valuation_rate || 0),
          line_note: l.line_note,
        })),
      })
      notify(`Transfer ${res.name} (${res.status}) saved.`, 'success')
      setTxModal(null)
      bump()
    } catch (err) {
      notify(err.message || 'Unable to save transfer.', 'error')
    } finally {
      setSaving(false)
    }
  }

  const submitAdjustment = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      const res = await apiPost('netryx.tenant_api.inventory.create_stock_adjustment', {
        posting_date: adjForm.posting_date,
        warehouse: adjForm.warehouse,
        adjustment_type: adjForm.adjustment_type,
        direction: adjForm.direction,
        reason: adjForm.reason,
        submit: adjForm.submit,
        items: adjForm.items.map((l) => ({
          item: l.item,
          qty: Number(l.qty),
          valuation_rate: Number(l.valuation_rate || 0),
          line_note: l.line_note,
        })),
      })
      notify(`Adjustment ${res.name} (${res.status}) saved.`, 'success')
      setTxModal(null)
      bump()
    } catch (err) {
      notify(err.message || 'Unable to save adjustment.', 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleSubmitDraft = async (type, name) => {
    const endpoint = type === 'transfer' ? 'submit_stock_transfer' : 'submit_stock_adjustment'
    try {
      await apiPost(`netryx.tenant_api.inventory.${endpoint}`, { name })
      notify(`${name} submitted and posted to ledger.`, 'success')
      bump()
    } catch (err) {
      notify(err.message || 'Unable to submit voucher.', 'error')
    }
  }

  const handleCancelVoucher = async () => {
    if (!confirmCancel) return
    const endpoint = confirmCancel.type === 'transfer' ? 'cancel_stock_transfer' : 'cancel_stock_adjustment'
    try {
      await apiPost(`netryx.tenant_api.inventory.${endpoint}`, { name: confirmCancel.name })
      notify(`${confirmCancel.name} cancelled with reversal ledger entries.`, 'success')
      setConfirmCancel(null)
      bump()
    } catch (err) {
      notify(err.message || 'Unable to cancel voucher.', 'error')
    }
  }

  const renderError = (message, onRetry) => (
    <div className="nx-error-banner">
      <span>{message}</span>
      <button type="button" className="nx-btn nx-btn-sm" onClick={onRetry}>Retry</button>
    </div>
  )

  const balances = balancesQuery.data?.rows || []
  const ledgerRows = ledgerQuery.data?.rows || []
  const transferRows = transfersQuery.data?.rows || []
  const adjustmentRows = adjustmentsQuery.data?.rows || []

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">Tenant Admin / Inventory Core</div>
          <h1>Inventory &amp; Stock Ledger</h1>
          <p className="nx-muted">Immutable append-only stock ledger, live balances, transfers, and adjustments.</p>
        </div>
        {canEdit ? (
          <div className="nx-row-actions">
            <button type="button" className="nx-btn" onClick={openTransfer}>New Transfer</button>
            <button type="button" className="nx-btn nx-btn-primary" onClick={openAdjustment}>
              <Icon name="plus" size={16} />
              New Adjustment
            </button>
          </div>
        ) : null}
      </div>

      {optionsQuery.error ? renderError(optionsQuery.error, optionsQuery.reload) : null}

      <div className="nx-kpi-grid">
        <StatCard label="Stocked SKUs" value={balancesQuery.data?.total_skus ?? 0} sub="Active in stock ledger" />
        <StatCard label="Total Stock Value" value={Number(balancesQuery.data?.total_value || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })} sub="Ledger valuation sum" />
        <StatCard label="Low Stock Alerts" value={balancesQuery.data?.low_stock_count ?? 0} sub="At or below reorder level" accent={Boolean(balancesQuery.data?.low_stock_count)} />
        <StatCard label="Active Warehouses" value={warehouses.length} sub="Available locations" />
      </div>

      <div className="nx-tabs" style={{ marginBottom: 16 }}>
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`nx-tab${tab === t.id ? ' is-active' : ''}`}
            onClick={() => { setTab(t.id); setPage(1); setStatusFilter(''); setDirectionFilter('') }}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="nx-card">
        <div className="nx-toolbar" style={{ flexWrap: 'wrap' }}>
          {tab === 'balances' ? (
            <div className="nx-search-box nx-flex-1">
              <Icon name="search" size={16} />
              <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search item or warehouse..." />
            </div>
          ) : null}
          <select className="nx-select" value={warehouseFilter} onChange={(e) => { setWarehouseFilter(e.target.value); setPage(1) }}>
            <option value="">All warehouses</option>
            {warehouses.map((w) => <option key={w.name} value={w.name}>{w.warehouse_code} — {w.warehouse_name}</option>)}
          </select>
          {(tab === 'balances' || tab === 'ledger') ? (
            <select className="nx-select" value={itemFilter} onChange={(e) => { setItemFilter(e.target.value); setPage(1) }}>
              <option value="">All items</option>
              {stockItems.map((i) => <option key={i.name} value={i.name}>{i.item_code} — {i.item_name}</option>)}
            </select>
          ) : (
            <select className="nx-select" value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1) }}>
              <option value="">All statuses</option>
              {['Draft', 'Submitted', 'Cancelled'].map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          )}
          {tab === 'adjustments' ? (
            <select className="nx-select" value={directionFilter} onChange={(e) => { setDirectionFilter(e.target.value); setPage(1) }}>
              <option value="">All directions</option>
              <option value="Increase">Increase</option>
              <option value="Decrease">Decrease</option>
            </select>
          ) : null}
          {tab === 'ledger' ? (
            <>
              <select className="nx-select" value={voucherDoctypeFilter} onChange={(e) => { setVoucherDoctypeFilter(e.target.value); setPage(1) }}>
                <option value="">All voucher types</option>
                {VOUCHER_TYPES.map((vt) => <option key={vt} value={vt}>{vt}</option>)}
              </select>
              <div className="nx-search-box" style={{ minWidth: 180 }}>
                <Icon name="search" size={16} />
                <input
                  type="search"
                  value={voucherNameFilter}
                  onChange={(e) => { setVoucherNameFilter(e.target.value); setPage(1) }}
                  placeholder="Voucher # (exact)"
                />
              </div>
            </>
          ) : null}
        </div>

        {tab === 'balances' ? (
          balancesQuery.loading ? <div className="nx-loading-box">Loading stock balances...</div> :
          balancesQuery.error ? renderError(balancesQuery.error, balancesQuery.reload) :
          balances.length === 0 ? <EmptyState title="No stock movements yet" description="Post an Opening Stock Adjustment to initialize balances in the ledger." /> : (
            <div className="nx-table-wrap">
              <table className="nx-table">
                <thead>
                  <tr><th>Item</th><th>Warehouse</th><th>On Hand</th><th>Reorder</th><th>Value</th><th>Last Movement</th></tr>
                </thead>
                <tbody>
                  {balances.map((r) => (
                    <tr key={`${r.item}-${r.warehouse}`}>
                      <td><div className="nx-cell-main">{r.item_code}</div><div className="nx-cell-sub">{r.item_name}</div></td>
                      <td>{r.warehouse_code} — {r.warehouse_name}</td>
                      <td><strong>{r.qty_on_hand}</strong> {r.uom} {r.low_stock ? <StatusBadge status="Low" /> : null}</td>
                      <td>{r.reorder_level || 0}</td>
                      <td>{Number(r.stock_value || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</td>
                      <td>{r.last_movement ? r.last_movement.slice(0, 19) : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        ) : null}

        {tab === 'ledger' ? (
          ledgerQuery.loading ? <div className="nx-loading-box">Loading stock ledger...</div> :
          ledgerQuery.error ? renderError(ledgerQuery.error, ledgerQuery.reload) :
          ledgerRows.length === 0 ? <EmptyState title="Stock ledger is empty" description="All inventory movements appear here immutably." /> : (
            <>
              <div className="nx-table-wrap">
                <table className="nx-table">
                  <thead>
                    <tr><th>Timestamp</th><th>Item</th><th>Warehouse</th><th>Voucher</th><th>Qty Δ</th><th>Rate / Value Δ</th><th>Balance After</th><th>Posted By</th><th>Remarks</th></tr>
                  </thead>
                  <tbody>
                    {ledgerRows.map((r) => (
                      <tr key={r.name}>
                        <td>{r.posting_datetime.slice(0, 19)}</td>
                        <td>{r.item_code}</td>
                        <td>{r.warehouse_code}</td>
                        <td>
                          <div className="nx-cell-main">{r.voucher_name}</div>
                          <div className="nx-cell-sub">
                            {r.voucher_doctype}
                            {r.is_reversal ? ` • Reversal${r.reversal_of ? ` of ${r.reversal_of}` : ''}` : ''}
                          </div>
                        </td>
                        <td style={{ color: Number(r.qty_delta) >= 0 ? 'var(--nx-success, #15803d)' : 'var(--nx-danger, #b91c1c)', fontWeight: 600 }}>
                          {Number(r.qty_delta) > 0 ? `+${r.qty_delta}` : r.qty_delta} {r.uom || ''}
                        </td>
                        <td>
                          <div>{Number(r.valuation_rate || 0).toFixed(2)}</div>
                          <div className="nx-cell-sub">{Number(r.stock_value_delta || 0).toFixed(2)}</div>
                        </td>
                        <td>{r.balance_qty_after} {r.uom || ''}</td>
                        <td>{r.posted_by || '—'}</td>
                        <td>{r.remarks || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination page={page} pageLength={PAGE_LENGTH} total={ledgerQuery.data?.total || ledgerRows.length} onChange={setPage} />
            </>
          )
        ) : null}

        {tab === 'transfers' ? (
          transfersQuery.loading ? <div className="nx-loading-box">Loading transfers...</div> :
          transfersQuery.error ? renderError(transfersQuery.error, transfersQuery.reload) :
          transferRows.length === 0 ? <EmptyState title="No stock transfers yet" description="Transfer stock atomically between warehouses." /> : (
            <>
              <div className="nx-table-wrap">
                <table className="nx-table">
                  <thead>
                    <tr><th>Transfer</th><th>Date</th><th>From → To</th><th>Total Qty</th><th>Status</th>{canEdit ? <th className="nx-align-right">Actions</th> : null}</tr>
                  </thead>
                  <tbody>
                    {transferRows.map((r) => (
                      <tr key={r.name}>
                        <td><div className="nx-cell-main">{r.name}</div><div className="nx-cell-sub">{r.remarks || ''}</div></td>
                        <td>{r.posting_date}</td>
                        <td>
                          {warehouseLabelByName[r.from_warehouse] || r.from_warehouse} → {warehouseLabelByName[r.to_warehouse] || r.to_warehouse}
                        </td>
                        <td>{r.total_qty}</td>
                        <td><StatusBadge status={r.status} /></td>
                        {canEdit ? (
                          <td className="nx-align-right">
                            <div className="nx-row-actions">
                              {r.docstatus === 0 ? <button type="button" className="nx-btn nx-btn-sm nx-btn-primary" onClick={() => handleSubmitDraft('transfer', r.name)}>Submit</button> : null}
                              {r.docstatus === 1 ? <button type="button" className="nx-btn nx-btn-sm nx-btn-danger" onClick={() => setConfirmCancel({ type: 'transfer', name: r.name })}>Cancel</button> : null}
                            </div>
                          </td>
                        ) : null}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination page={page} pageLength={PAGE_LENGTH} total={transfersQuery.data?.total || transferRows.length} onChange={setPage} />
            </>
          )
        ) : null}

        {tab === 'adjustments' ? (
          adjustmentsQuery.loading ? <div className="nx-loading-box">Loading adjustments...</div> :
          adjustmentsQuery.error ? renderError(adjustmentsQuery.error, adjustmentsQuery.reload) :
          adjustmentRows.length === 0 ? <EmptyState title="No stock adjustments yet" description="Post opening balances, cycle count variances, or damage write-offs." /> : (
            <>
              <div className="nx-table-wrap">
                <table className="nx-table">
                  <thead>
                    <tr><th>Adjustment</th><th>Date</th><th>Warehouse</th><th>Type / Direction</th><th>Total Qty</th><th>Status</th>{canEdit ? <th className="nx-align-right">Actions</th> : null}</tr>
                  </thead>
                  <tbody>
                    {adjustmentRows.map((r) => (
                      <tr key={r.name}>
                        <td><div className="nx-cell-main">{r.name}</div><div className="nx-cell-sub">{r.reason}</div></td>
                        <td>{r.posting_date}</td>
                        <td>{warehouseLabelByName[r.warehouse] || r.warehouse}</td>
                        <td>{r.adjustment_type} ({r.direction})</td>
                        <td>{r.total_qty}</td>
                        <td><StatusBadge status={r.status} /></td>
                        {canEdit ? (
                          <td className="nx-align-right">
                            <div className="nx-row-actions">
                              {r.docstatus === 0 ? <button type="button" className="nx-btn nx-btn-sm nx-btn-primary" onClick={() => handleSubmitDraft('adjustment', r.name)}>Submit</button> : null}
                              {r.docstatus === 1 ? <button type="button" className="nx-btn nx-btn-sm nx-btn-danger" onClick={() => setConfirmCancel({ type: 'adjustment', name: r.name })}>Cancel</button> : null}
                            </div>
                          </td>
                        ) : null}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination page={page} pageLength={PAGE_LENGTH} total={adjustmentsQuery.data?.total || adjustmentRows.length} onChange={setPage} />
            </>
          )
        ) : null}
      </div>

      <Modal open={txModal === 'transfer'} onClose={() => setTxModal(null)} title="New Stock Transfer" wide>
        <form onSubmit={submitTransfer} className="nx-form">
          <div className="nx-form-grid">
            <label className="nx-field">
              <span>Posting Date *</span>
              <input type="date" required value={transferForm.posting_date} onChange={(e) => setTransferForm({ ...transferForm, posting_date: e.target.value })} />
            </label>
            <label className="nx-field">
              <span>Source Warehouse *</span>
              <select required value={transferForm.from_warehouse} onChange={(e) => setTransferForm({ ...transferForm, from_warehouse: e.target.value })}>
                <option value="">Select source...</option>
                {warehouses.map((w) => <option key={w.name} value={w.name}>{w.warehouse_code} — {w.warehouse_name}</option>)}
              </select>
            </label>
            <label className="nx-field">
              <span>Destination Warehouse *</span>
              <select required value={transferForm.to_warehouse} onChange={(e) => setTransferForm({ ...transferForm, to_warehouse: e.target.value })}>
                <option value="">Select destination...</option>
                {warehouses.map((w) => <option key={w.name} value={w.name}>{w.warehouse_code} — {w.warehouse_name}</option>)}
              </select>
            </label>
            <label className="nx-field">
              <span>Remarks</span>
              <input type="text" value={transferForm.remarks} onChange={(e) => setTransferForm({ ...transferForm, remarks: e.target.value })} />
            </label>
          </div>

          <div className="nx-stack" style={{ gap: 8 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <strong>Transfer Items</strong>
              <button type="button" className="nx-btn nx-btn-sm" onClick={() => addFormLine(setTransferForm)}>+ Add Line</button>
            </div>
            {transferForm.items.map((line, idx) => (
              <div key={idx} className="nx-form-grid" style={{ alignItems: 'end' }}>
                <label className="nx-field">
                  <span>Item *</span>
                  <select required value={line.item} onChange={(e) => handleSelectItemInLine(setTransferForm, 'transfer', idx, e.target.value)}>
                    <option value="">Select item...</option>
                    {stockItems.map((i) => <option key={i.name} value={i.name}>{i.item_code} — {i.item_name}</option>)}
                  </select>
                </label>
                <label className="nx-field">
                  <span>Quantity *</span>
                  <input type="number" min="0.001" step="0.01" required value={line.qty} onChange={(e) => updateFormLine(setTransferForm, idx, { qty: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>Valuation Rate</span>
                  <input type="number" min="0" step="0.01" value={line.valuation_rate} onChange={(e) => updateFormLine(setTransferForm, idx, { valuation_rate: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>Line Note</span>
                  <input type="text" maxLength={140} value={line.line_note} onChange={(e) => updateFormLine(setTransferForm, idx, { line_note: e.target.value })} />
                </label>
                {transferForm.items.length > 1 ? (
                  <button type="button" className="nx-btn nx-btn-sm nx-btn-danger" onClick={() => removeFormLine(setTransferForm, idx)}>Remove</button>
                ) : null}
              </div>
            ))}
          </div>

          <label className="nx-checkbox">
            <input type="checkbox" checked={Boolean(transferForm.submit)} onChange={(e) => setTransferForm({ ...transferForm, submit: e.target.checked ? 1 : 0 })} />
            <span>Submit immediately (post paired ledger entries)</span>
          </label>
          <div className="nx-modal-foot">
            <button type="button" className="nx-btn" onClick={() => setTxModal(null)}>Cancel</button>
            <button type="submit" className="nx-btn nx-btn-primary" disabled={saving}>{saving ? 'Saving...' : 'Save Transfer'}</button>
          </div>
        </form>
      </Modal>

      <Modal open={txModal === 'adjustment'} onClose={() => setTxModal(null)} title="New Stock Adjustment" wide>
        <form onSubmit={submitAdjustment} className="nx-form">
          <div className="nx-form-grid">
            <label className="nx-field">
              <span>Posting Date *</span>
              <input type="date" required value={adjForm.posting_date} onChange={(e) => setAdjForm({ ...adjForm, posting_date: e.target.value })} />
            </label>
            <label className="nx-field">
              <span>Warehouse *</span>
              <select required value={adjForm.warehouse} onChange={(e) => setAdjForm({ ...adjForm, warehouse: e.target.value })}>
                <option value="">Select warehouse...</option>
                {warehouses.map((w) => <option key={w.name} value={w.name}>{w.warehouse_code} — {w.warehouse_name}</option>)}
              </select>
            </label>
            <label className="nx-field">
              <span>Type</span>
              <select value={adjForm.adjustment_type} onChange={(e) => setAdjForm({ ...adjForm, adjustment_type: e.target.value })}>
                {['Opening', 'Count', 'Damage', 'Found'].map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </label>
            <label className="nx-field">
              <span>Direction</span>
              <select value={adjForm.direction} onChange={(e) => setAdjForm({ ...adjForm, direction: e.target.value })}>
                <option value="Increase">Increase (+)</option>
                <option value="Decrease">Decrease (−)</option>
              </select>
            </label>
          </div>

          <div className="nx-stack" style={{ gap: 8 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <strong>Adjustment Items</strong>
              <button type="button" className="nx-btn nx-btn-sm" onClick={() => addFormLine(setAdjForm)}>+ Add Line</button>
            </div>
            {adjForm.items.map((line, idx) => (
              <div key={idx} className="nx-form-grid" style={{ alignItems: 'end' }}>
                <label className="nx-field">
                  <span>Item *</span>
                  <select required value={line.item} onChange={(e) => handleSelectItemInLine(setAdjForm, 'adjustment', idx, e.target.value)}>
                    <option value="">Select item...</option>
                    {stockItems.map((i) => <option key={i.name} value={i.name}>{i.item_code} — {i.item_name}</option>)}
                  </select>
                </label>
                <label className="nx-field">
                  <span>Quantity *</span>
                  <input type="number" min="0.001" step="0.01" required value={line.qty} onChange={(e) => updateFormLine(setAdjForm, idx, { qty: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>Valuation Rate</span>
                  <input type="number" min="0" step="0.01" value={line.valuation_rate} onChange={(e) => updateFormLine(setAdjForm, idx, { valuation_rate: e.target.value })} />
                </label>
                <label className="nx-field">
                  <span>Line Note</span>
                  <input type="text" maxLength={140} value={line.line_note} onChange={(e) => updateFormLine(setAdjForm, idx, { line_note: e.target.value })} />
                </label>
                {adjForm.items.length > 1 ? (
                  <button type="button" className="nx-btn nx-btn-sm nx-btn-danger" onClick={() => removeFormLine(setAdjForm, idx)}>Remove</button>
                ) : null}
              </div>
            ))}
          </div>

          <label className="nx-field">
            <span>Reason *</span>
            <input type="text" required value={adjForm.reason} onChange={(e) => setAdjForm({ ...adjForm, reason: e.target.value })} placeholder="Opening balance, cycle count variance, etc." />
          </label>
          <label className="nx-checkbox">
            <input type="checkbox" checked={Boolean(adjForm.submit)} onChange={(e) => setAdjForm({ ...adjForm, submit: e.target.checked ? 1 : 0 })} />
            <span>Submit immediately (post to immutable ledger)</span>
          </label>
          <div className="nx-modal-foot">
            <button type="button" className="nx-btn" onClick={() => setTxModal(null)}>Cancel</button>
            <button type="submit" className="nx-btn nx-btn-primary" disabled={saving}>{saving ? 'Saving...' : 'Save Adjustment'}</button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(confirmCancel)}
        title={`Cancel ${confirmCancel?.name || ''}?`}
        message="This will append exact reversing entries to the immutable Stock Ledger. History is never deleted."
        confirmLabel="Cancel & Reverse"
        danger
        onConfirm={handleCancelVoucher}
        onClose={() => setConfirmCancel(null)}
      />
    </div>
  )
}
