import { useEffect, useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet } from '../../services/api'

const PAGE_LENGTH = 25

function formatAmount(value, currency) {
  const amount = Number(value)
  if (!Number.isFinite(amount)) return '—'
  if (!currency) return amount.toLocaleString()
  try {
    return new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(amount)
  } catch {
    return `${currency} ${amount.toLocaleString()}`
  }
}

function orderRoute(orderType) {
  return orderType === 'purchase' ? 'purchase-order' : 'sales-order'
}

export function OrdersPage({ onNavigate }) {
  const [orderType, setOrderType] = useState('purchase')
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [page, setPage] = useState(0)

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search.trim())
      setPage(0)
    }, 250)
    return () => clearTimeout(timer)
  }, [search])

  const query = useAsyncData(
    () =>
      apiGet('netryx.tenant_api.order_register.get_order_register', {
        order_type: orderType,
        search: debouncedSearch,
        limit: PAGE_LENGTH,
        offset: page * PAGE_LENGTH,
      }),
    [orderType, debouncedSearch, page],
  )

  const result = query.data || { available: false, rows: [], has_more: false }
  const label = orderType === 'purchase' ? 'Purchase Orders' : 'Sales Orders'

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">Tenant Admin / Purchasing &amp; Sales</div>
          <h1>Purchasing &amp; Sales</h1>
          <p className="nx-muted">
            Review existing purchase and sales orders. Approval actions remain in the Workflow Center.
          </p>
        </div>
        <div className="nx-head-actions">
          <div className="nx-tabs" role="tablist" aria-label="Order register">
            <button
              type="button"
              role="tab"
              aria-selected={orderType === 'purchase'}
              className={`nx-tab${orderType === 'purchase' ? ' is-active' : ''}`}
              onClick={() => {
                setOrderType('purchase')
                setPage(0)
              }}
            >
              Purchase Orders
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={orderType === 'sales'}
              className={`nx-tab${orderType === 'sales' ? ' is-active' : ''}`}
              onClick={() => {
                setOrderType('sales')
                setPage(0)
              }}
            >
              Sales Orders
            </button>
          </div>
        </div>
      </div>

      <div className="nx-card">
        <div className="nx-card-head">
          <label className="nx-field" style={{ flex: 1, maxWidth: 440 }}>
            <span>Search order or party</span>
            <input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              maxLength={120}
              placeholder="Order number, customer, or supplier"
              aria-label="Search orders"
            />
          </label>
          <div className="nx-row-actions">
            <button type="button" className="nx-btn nx-btn-sm" onClick={query.reload}>
              Refresh
            </button>
            <button
              type="button"
              className="nx-btn nx-btn-sm"
              onClick={() => onNavigate?.('workflows')}
            >
              Open Workflow Center
            </button>
          </div>
        </div>

        {query.loading ? (
          <div className="nx-loading-box">Loading {label.toLowerCase()}...</div>
        ) : query.error ? (
          <div className="nx-error-banner">
            <span>{query.error}</span>
            <button type="button" className="nx-btn nx-btn-sm" onClick={query.reload}>
              Retry
            </button>
          </div>
        ) : !result.available ? (
          <EmptyState
            title={`${result.doctype || (orderType === 'purchase' ? 'Purchase Order' : 'Sales Order')} is unavailable`}
            description="This register appears when the corresponding ERP DocType is installed on this tenant site."
          />
        ) : result.rows.length === 0 ? (
          <EmptyState title={`No ${label.toLowerCase()} found`} description="Try another search or refresh the register." />
        ) : (
          <>
            <div className="nx-table-wrap">
              <table className="nx-table">
                <thead>
                  <tr>
                    <th>Order</th>
                    <th>{orderType === 'purchase' ? 'Supplier' : 'Customer'}</th>
                    <th>Date</th>
                    <th>Status</th>
                    <th>Total</th>
                    <th>Open</th>
                  </tr>
                </thead>
                <tbody>
                  {result.rows.map((row) => (
                    <tr key={row.name}>
                      <td>
                        <strong>{row.name}</strong>
                        {row.docstatus === 0 ? <div className="nx-muted">Draft</div> : null}
                      </td>
                      <td>{row.party || '—'}</td>
                      <td>{row.transaction_date || '—'}</td>
                      <td><StatusBadge status={row.status} /></td>
                      <td>{formatAmount(row.grand_total, row.currency)}</td>
                      <td>
                        <a href={`/app/${orderRoute(orderType)}/${encodeURIComponent(row.name)}`}>
                          Open in Desk
                        </a>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="nx-pagination">
              <span className="nx-muted">
                Showing {page * PAGE_LENGTH + 1}–{page * PAGE_LENGTH + result.rows.length}
              </span>
              <div className="nx-row-actions">
                <button
                  type="button"
                  className="nx-btn nx-btn-sm"
                  disabled={page === 0}
                  onClick={() => setPage((current) => Math.max(0, current - 1))}
                >
                  Previous
                </button>
                <span className="nx-pagination-page">Page {page + 1}</span>
                <button
                  type="button"
                  className="nx-btn nx-btn-sm"
                  disabled={!result.has_more}
                  onClick={() => setPage((current) => current + 1)}
                >
                  Next
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
