import { useState } from 'react'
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

export function InventoryPage({ notify }) {
  const [tab, setTab] = useState('balances')
  const [search, setSearch] = useState('')
  const [warehouseFilter, setWarehouseFilter] = useState('')
  const [itemFilter, setItemFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [page, setPage] = useState(1)
  const [refreshKey, setRefreshKey] = useState(0)

  const [txModal, setTxModal] = useState(null) // 'transfer' | 'adjustment' | null
  const [saving, setSaving] = useState(false)
  const [confirmCancel, setConfirmCancel] = useState(null) // { type, name }

  const [transferForm, setTransferForm] = useState({
    from_warehouse: '', to_warehouse: '', item: '', qty: 1, remarks: '', submit: 1,
  })
  const [adjForm, setAdjForm] = useState({
    warehouse: '', adjustment_type: 'Opening', direction: 'Increase', item: '', qty: 1, valuation_rate: 0, reason: '', submit: 1,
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
            warehouse: warehouseFilter, item: itemFilter, limit: PAGE_LENGTH, offset: (page - 1) * PAGE_LENGTH,
          })
        : Promise.resolve(null),
    [tab, warehouseFilter, itemFilter, page, refreshKey],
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
            status: statusFilter, warehouse: warehouseFilter, limit: PAGE_LENGTH, offset: (page - 1) * PAGE_LENGTH,
          })
        : Promise.resolve(null),
    [tab, statusFilter, warehouseFilter, page, refreshKey],
  )

  const warehouses = optionsQuery.data?.warehouses || []
  const stockItems = (optionsQuery.data?.items || []).filter((i) => Number(i.is_stock_item))
  const canEdit = Boolean(balancesQuery.data?.can_edit)

  const openTransfer = () => {
    setTransferForm({
      from_warehouse: warehouses[0]?.name || '',
      to_warehouse: warehouses[1]?.name || '',
      item: stockItems[0]?.name || '',
      qty: 1,
      remarks: '',
      submit: 1,
    })
    setTxModal('transfer')
  }

  const openAdjustment = () => {
    setAdjForm({
      warehouse: warehouses[0]?.name || '',
      adjustment_type: 'Opening',
      direction: 'Increase',
      item: stockItems[0]?.name || '',
      qty: 1,
      valuation_rate: stockItems[0]?.standard_buy_rate || 0,
      reason: '',
      submit: 1,
    })
    setTxModal('adjustment')
  }

  const submitTransfer = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      const res = await apiPost('netryx.tenant_api.inventory.create_stock_transfer', {
        from_warehouse: transferForm.from_warehouse,
        to_warehouse: transferForm.to_warehouse,
        remarks: transferForm.remarks,
        submit: transferForm.submit,
        items: [{ item: transferForm.item, qty: Number(transferForm.qty) }],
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
        warehouse: adjForm.warehouse,
        adjustment_type: adjForm.adjustment_type,
        direction: adjForm.direction,
        reason: adjForm.reason,
        submit: adjForm.submit,
        items: [{ item: adjForm.item, qty: Number(adjForm.qty), valuation_rate: Number(adjForm.valuation_rate || 0) }],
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

      <div className="nx-kpi-grid">
        <StatCard label="Stocked SKUs" value={balancesQuery.data?.total_skus ?? 0} sub="Active in stock ledger" />
        <StatCard label="Total Stock Value" value={Number(balancesQuery.data?.total_value || 0).toFixed(2)} sub="Ledger valuation sum" />
        <StatCard label="Low Stock Alerts" value={balancesQuery.data?.low_stock_count ?? 0} sub="At or below reorder level" accent={Boolean(balancesQuery.data?.low_stock_count)} />
        <StatCard label="Active Warehouses" value={warehouses.length} sub="Available locations" />
      </div>

      <div className="nx-tabs" style={{ marginBottom: 16 }}>
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`nx-tab${tab === t.id ? ' is-active' : ''}`}
            onClick={() => { setTab(t.id); setPage(1); setStatusFilter('') }}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="nx-card">
        <div className="nx-toolbar">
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
        </div>

        {tab === 'balances' ? (
          balancesQuery.loading ? <div className="nx-loading-box">Loading stock balances...</div> :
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
                      <td>{Number(r.stock_value || 0).toFixed(2)}</td>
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
          ledgerRows.length === 0 ? <EmptyState title="Stock ledger is empty" description="All inventory movements appear here immutably." /> : (
            <>
              <div className="nx-table-wrap">
                <table className="nx-table">
                  <thead>
                    <tr><th>Timestamp</th><th>Item</th><th>Warehouse</th><th>Voucher</th><th>Qty Δ</th><th>Balance After</th><th>Remarks</th></tr>
                  </thead>
                  <tbody>
                    {ledgerRows.map((r) => (
                      <tr key={r.name}>
                        <td>{r.posting_datetime.slice(0, 19)}</td>
                        <td>{r.item_code}</td>
                        <td>{r.warehouse_code}</td>
                        <td><div className="nx-cell-main">{r.voucher_name}</div><div className="nx-cell-sub">{r.voucher_doctype}{r.is_reversal ? ' • Reversal' : ''}</div></td>
                        <td style={{ color: Number(r.qty_delta) >= 0 ? 'var(--nx-success, #15803d)' : 'var(--nx-danger, #b91c1c)', fontWeight: 600 }}>
                          {Number(r.qty_delta) > 0 ? `+${r.qty_delta}` : r.qty_delta}
                        </td>
                        <td>{r.balance_qty_after}</td>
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
                        <td>{r.from_warehouse} → {r.to_warehouse}</td>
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
                        <td>{r.warehouse}</td>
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

      <Modal open={txModal === 'transfer'} onClose={() => setTxModal(null)} title="New Stock Transfer">
        <form onSubmit={submitTransfer} className="nx-form">
          <div className="nx-form-grid">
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
              <span>Item *</span>
              <select required value={transferForm.item} onChange={(e) => setTransferForm({ ...transferForm, item: e.target.value })}>
                <option value="">Select item...</option>
                {stockItems.map((i) => <option key={i.name} value={i.name}>{i.item_code} — {i.item_name}</option>)}
              </select>
            </label>
            <label className="nx-field">
              <span>Quantity *</span>
              <input type="number" min="0.001" step="0.01" required value={transferForm.qty} onChange={(e) => setTransferForm({ ...transferForm, qty: e.target.value })} />
            </label>
          </div>
          <label className="nx-field">
            <span>Remarks</span>
            <input type="text" value={transferForm.remarks} onChange={(e) => setTransferForm({ ...transferForm, remarks: e.target.value })} />
          </label>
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

      <Modal open={txModal === 'adjustment'} onClose={() => setTxModal(null)} title="New Stock Adjustment">
        <form onSubmit={submitAdjustment} className="nx-form">
          <div className="nx-form-grid">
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
            <label className="nx-field">
              <span>Item *</span>
              <select required value={adjForm.item} onChange={(e) => setAdjForm({ ...adjForm, item: e.target.value })}>
                <option value="">Select item...</option>
                {stockItems.map((i) => <option key={i.name} value={i.name}>{i.item_code} — {i.item_name}</option>)}
              </select>
            </label>
            <label className="nx-field">
              <span>Quantity *</span>
              <input type="number" min="0.001" step="0.01" required value={adjForm.qty} onChange={(e) => setAdjForm({ ...adjForm, qty: e.target.value })} />
            </label>
            <label className="nx-field">
              <span>Valuation Rate</span>
              <input type="number" min="0" step="0.01" value={adjForm.valuation_rate} onChange={(e) => setAdjForm({ ...adjForm, valuation_rate: e.target.value })} />
            </label>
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
