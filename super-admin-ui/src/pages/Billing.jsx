import { useCallback, useEffect, useMemo, useState } from 'react'

const money = (value) =>
  Number(value || 0).toLocaleString('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })

const date = (value) => {
  if (!value) return '—'
  const parsed = new Date(`${value}T00:00:00`)
  return Number.isNaN(parsed.getTime())
    ? value
    : parsed.toLocaleDateString('en-IN')
}

const today = () => {
  const now = new Date()
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000)
  return local.toISOString().slice(0, 10)
}

function Status({ value }) {
  const status = String(value || 'Unknown').toLowerCase().replaceAll(' ', '-')
  return <span className={`billing-status status-${status}`}>{value || 'Unknown'}</span>
}

function Table({ columns, rows, empty, minWidth = 760 }) {
  if (!rows.length) return <div className="billing-empty">{empty}</div>

  return (
    <div className="billing-table-wrap">
      <table className="billing-table" style={{ minWidth }}>
        <thead>
          <tr>{columns.map((column) => <th key={column}>{column}</th>)}</tr>
        </thead>
        <tbody>{rows}</tbody>
      </table>
    </div>
  )
}

function SummaryCard({ label, value, detail, icon, tone = '' }) {
  return (
    <article className={`billing-stat ${tone}`}>
      <div className="billing-stat-top">
        <span>{label}</span>
        <span className="billing-stat-icon">{icon}</span>
      </div>
      <strong>{value}</strong>
      <small>{detail}</small>
    </article>
  )
}

export default function Billing() {
  const [data, setData] = useState({
    invoices: [],
    subscriptions: [],
    payments: [],
  })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [invoiceStatus, setInvoiceStatus] = useState('All')
  const [expandedInvoice, setExpandedInvoice] = useState('')
  const [lastUpdated, setLastUpdated] = useState(null)

  const loadBilling = useCallback(async () => {
    setLoading(true)
    setError('')

    try {
      const response = await fetch(
        '/api/method/netryx.billing_api.get_billing_overview',
        {
          method: 'GET',
          credentials: 'same-origin',
          cache: 'no-store',
          headers: { Accept: 'application/json' },
        }
      )

      const payload = await response.json().catch(() => null)

      if (response.status === 401) {
        window.location.href =
          `/login?redirect-to=${encodeURIComponent(window.location.pathname)}`
        throw new Error('Session expired. Redirecting to login.')
      }

      if (!response.ok) {
        throw new Error(
          payload?._server_messages
            ? 'You are not authorized to access Billing, or the request failed.'
            : `Unable to load Billing (${response.status}).`
        )
      }

      const result = payload?.message || {}
      setData({
        invoices: Array.isArray(result.invoices) ? result.invoices : [],
        subscriptions: Array.isArray(result.subscriptions) ? result.subscriptions : [],
        payments: Array.isArray(result.payments) ? result.payments : [],
      })
      setLastUpdated(new Date())
    } catch (err) {
      setError(err.message || 'Unable to load Billing data.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadBilling()
  }, [loadBilling])

  const currentDate = today()

  const overdueInvoices = useMemo(
    () => data.invoices.filter((invoice) =>
      invoice.due_date &&
      invoice.due_date < currentDate &&
      Number(invoice.outstanding_amount || 0) > 0
    ),
    [data.invoices, currentDate]
  )

  const collected = useMemo(
    () => data.payments
      .filter((payment) => payment.payment_type === 'Receive')
      .reduce((total, payment) => total + Number(payment.received_amount || 0), 0),
    [data.payments]
  )

  const outstanding = useMemo(
    () => data.invoices.reduce(
      (total, invoice) => total + Number(invoice.outstanding_amount || 0), 0
    ),
    [data.invoices]
  )

  const overdueAmount = useMemo(
    () => overdueInvoices.reduce(
      (total, invoice) => total + Number(invoice.outstanding_amount || 0), 0
    ),
    [overdueInvoices]
  )

  const filteredInvoices = useMemo(() => {
    const query = search.trim().toLowerCase()

    return data.invoices.filter((invoice) => {
      const matchesSearch = !query || [
        invoice.name,
        invoice.customer,
        invoice.customer_name,
        invoice.status,
      ].some((value) => String(value ?? '').toLowerCase().includes(query))

      const matchesStatus =
        invoiceStatus === 'All' ||
        String(invoice.status || '').toLowerCase() === invoiceStatus.toLowerCase()

      return matchesSearch && matchesStatus
    })
  }, [data.invoices, search, invoiceStatus])

  const filteredSubscriptions = useMemo(() => {
    const query = search.trim().toLowerCase()
    return data.subscriptions.filter((item) =>
      !query || [
        item.name,
        item.party,
        item.company,
        item.status,
        item.plan,
      ].some((value) => String(value ?? '').toLowerCase().includes(query))
    )
  }, [data.subscriptions, search])

  const filteredPayments = useMemo(() => {
    const query = search.trim().toLowerCase()
    return data.payments.filter((item) =>
      !query || [
        item.name,
        item.party,
        item.party_name,
        item.payment_type,
        item.mode_of_payment,
        item.status,
      ].some((value) => String(value ?? '').toLowerCase().includes(query))
    )
  }, [data.payments, search])

  const invoiceStatuses = useMemo(() => {
    const statuses = [...new Set(
      data.invoices.map((item) => item.status).filter(Boolean)
    )]
    return statuses.sort()
  }, [data.invoices])

  const getSubscriptionPlan = (item) => {
    if (item.plan) return item.plan
    if (Array.isArray(item.plans) && item.plans.length) {
      return item.plans
        .map((plan) => plan.plan || plan.plan_name || plan.item || plan.name)
        .filter(Boolean)
        .join(', ') || '—'
    }
    return '—'
  }

  const getBillingCycle = (item) => {
    if (item.billing_interval) {
      const count = Number(item.billing_interval_count || 1)
      return `${count > 1 ? `${count} ` : ''}${item.billing_interval}`
    }
    return item.billing_frequency || item.billing_cycle || '—'
  }

  return (
    <div className="billing-page">
      <div className="billing-heading">
        <div>
          <div className="billing-breadcrumb">Super Admin <span>/</span> Platform</div>
          <h1>Billing & Invoices</h1>
          <p>Track collections, outstanding balances, invoices and subscriptions.</p>
        </div>
        <button
          type="button"
          className="billing-refresh"
          onClick={loadBilling}
          disabled={loading}
        >
          <span className={loading ? 'billing-refresh-spin' : ''}>↻</span>
          {loading ? 'Refreshing…' : 'Refresh data'}
        </button>
      </div>

      <div className="billing-stats">
        <SummaryCard
          label="Total Collected"
          value={loading ? '—' : money(collected)}
          detail="From recent received payments"
          icon="₹"
        />
        <SummaryCard
          label="Outstanding"
          value={loading ? '—' : money(outstanding)}
          detail="Amount remaining on invoices"
          icon="◷"
        />
        <SummaryCard
          label="Overdue Invoices"
          value={loading ? '—' : overdueInvoices.length}
          detail={loading ? 'Loading overdue amount…' : `${money(overdueAmount)} overdue`}
          icon="!"
          tone="billing-stat-warning"
        />
        <SummaryCard
          label="Total Invoices"
          value={loading ? '—' : data.invoices.length}
          detail="Recent invoice records"
          icon="▤"
        />
      </div>

      {error && (
        <div className="billing-message billing-error">
          <span>{error}</span>
          <button type="button" onClick={loadBilling}>Try again</button>
        </div>
      )}

      {!error && !loading && (
        <div className="billing-message billing-info">
          <span className="billing-info-dot" />
          Showing up to 100 recent records per section.
          {lastUpdated && (
            <span className="billing-updated">
              Updated {lastUpdated.toLocaleTimeString('en-IN', {
                hour: '2-digit',
                minute: '2-digit',
              })}
            </span>
          )}
        </div>
      )}

      <div className="billing-toolbar">
        <div className="billing-search-box">
          <span aria-hidden="true">⌕</span>
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search invoices, customers, subscriptions or payments…"
            aria-label="Search billing records"
          />
          {search && (
            <button type="button" onClick={() => setSearch('')} aria-label="Clear search">
              ×
            </button>
          )}
        </div>
        <label className="billing-filter">
          <span>Status</span>
          <select
            value={invoiceStatus}
            onChange={(event) => setInvoiceStatus(event.target.value)}
            aria-label="Filter invoices by status"
          >
            <option value="All">All statuses</option>
            {invoiceStatuses.map((status) => (
              <option key={status} value={status}>{status}</option>
            ))}
          </select>
        </label>
      </div>

      <section className="billing-section">
        <div className="billing-section-heading">
          <div>
            <h2>Invoices</h2>
            <p>Review invoice amounts, due dates and outstanding balances.</p>
          </div>
          <span>{filteredInvoices.length} of {data.invoices.length} records</span>
        </div>

        <Table
          columns={['Invoice', 'Tenant / Customer', 'Invoice Amount', 'Outstanding', 'Due Date', 'Status', 'Action']}
          minWidth={920}
          empty="No matching invoices found."
          rows={filteredInvoices.map((item) => {
            const expanded = expandedInvoice === item.name
            const isOverdue = item.due_date &&
              item.due_date < currentDate &&
              Number(item.outstanding_amount || 0) > 0

            return (
              <>
                <tr key={item.name}>
                  <td className="billing-reference">{item.name}</td>
                  <td>{item.customer_name || item.customer || '—'}</td>
                  <td>{item.currency ? `${item.currency} ` : ''}{money(item.grand_total)}</td>
                  <td>{item.currency ? `${item.currency} ` : ''}{money(item.outstanding_amount)}</td>
                  <td>
                    <span className={isOverdue ? 'billing-overdue-date' : ''}>
                      {date(item.due_date)}
                    </span>
                  </td>
                  <td><Status value={isOverdue ? 'Overdue' : item.status} /></td>
                  <td>
                    <button
                      type="button"
                      className="billing-detail-button"
                      onClick={() => setExpandedInvoice(expanded ? '' : item.name)}
                      aria-expanded={expanded}
                    >
                      {expanded ? 'Hide details' : 'View details'}
                      <span>{expanded ? '⌃' : '⌄'}</span>
                    </button>
                  </td>
                </tr>
                {expanded && (
                  <tr key={`${item.name}-details`} className="billing-expanded-row">
                    <td colSpan={7}>
                      <div className="billing-invoice-details">
                        <div><span>Invoice number</span><strong>{item.name}</strong></div>
                        <div><span>Customer</span><strong>{item.customer_name || item.customer || '—'}</strong></div>
                        <div><span>Posting date</span><strong>{date(item.posting_date)}</strong></div>
                        <div><span>Due date</span><strong>{date(item.due_date)}</strong></div>
                        <div><span>Grand total</span><strong>{item.currency ? `${item.currency} ` : ''}{money(item.grand_total)}</strong></div>
                        <div><span>Outstanding amount</span><strong>{item.currency ? `${item.currency} ` : ''}{money(item.outstanding_amount)}</strong></div>
                      </div>
                      <p className="billing-readonly-note">
                        Invoice details are view-only. Editing and payment actions are not enabled.
                      </p>
                    </td>
                  </tr>
                )}
              </>
            )
          })}
        />
      </section>

      <section className="billing-section">
        <div className="billing-section-heading">
          <div>
            <h2>Subscriptions</h2>
            <p>Monitor customer plans and subscription periods.</p>
          </div>
          <span>{filteredSubscriptions.length} records</span>
        </div>
        <Table
          columns={['Subscription', 'Tenant / Customer', 'Plan', 'Billing Cycle', 'Start Date', 'Renewal / End Date', 'Status']}
          minWidth={950}
          empty="No matching subscription records found."
          rows={filteredSubscriptions.map((item) => (
            <tr key={item.name}>
              <td className="billing-reference">{item.name}</td>
              <td>{item.party || item.company || '—'}</td>
              <td>{getSubscriptionPlan(item)}</td>
              <td>{getBillingCycle(item)}</td>
              <td>{date(item.start_date)}</td>
              <td>{date(item.next_billing_period_start || item.end_date)}</td>
              <td><Status value={item.status} /></td>
            </tr>
          ))}
        />
      </section>

      <section className="billing-section">
        <div className="billing-section-heading">
          <div>
            <h2>Payment History</h2>
            <p>Review payment entries associated with billing activity.</p>
          </div>
          <span>{filteredPayments.length} records</span>
        </div>
        <Table
          columns={['Payment Entry', 'Tenant / Party', 'Payment Date', 'Type', 'Payment Mode', 'Paid Amount', 'Received Amount', 'Status']}
          minWidth={1050}
          empty="No matching payment entries found."
          rows={filteredPayments.map((item) => (
            <tr key={item.name}>
              <td className="billing-reference">{item.name}</td>
              <td>{item.party_name || item.party || '—'}</td>
              <td>{date(item.posting_date)}</td>
              <td>{item.payment_type || '—'}</td>
              <td>{item.mode_of_payment || '—'}</td>
              <td>{money(item.paid_amount)}</td>
              <td>{money(item.received_amount)}</td>
              <td><Status value={item.status} /></td>
            </tr>
          ))}
        />
      </section>
    </div>
  )
}
