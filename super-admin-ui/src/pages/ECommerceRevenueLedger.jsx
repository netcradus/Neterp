import React, { useMemo, useState } from "react";
import "./ECommerceDashboard.css";
import "./ECommerceRevenueLedger.css";

const money = value =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0
  }).format(Number(value || 0));

const SAMPLE_TRANSACTIONS = [
  {
    id: "TXN-5001",
    order: "ORD-1001",
    date: "2026-12-23",
    customer: "Aarav Sharma",
    method: "UPI",
    gross: 3600,
    refund: 0,
    status: "Successful"
  },
  {
    id: "TXN-5002",
    order: "ORD-1002",
    date: "2026-12-23",
    customer: "Meera Kapoor",
    method: "Card",
    gross: 2400,
    refund: 0,
    status: "Successful"
  },
  {
    id: "TXN-5003",
    order: "ORD-1003",
    date: "2026-12-22",
    customer: "Rohan Verma",
    method: "UPI",
    gross: 1800,
    refund: 0,
    status: "Successful"
  },
  {
    id: "TXN-5004",
    order: "ORD-1004",
    date: "2026-12-22",
    customer: "Ananya Singh",
    method: "Net Banking",
    gross: 3200,
    refund: 800,
    status: "Partially Refunded"
  },
  {
    id: "TXN-5005",
    order: "ORD-1005",
    date: "2026-12-21",
    customer: "Kabir Mehta",
    method: "Card",
    gross: 1450,
    refund: 0,
    status: "Successful"
  },
  {
    id: "TXN-5006",
    order: "ORD-1006",
    date: "2026-12-21",
    customer: "Diya Patel",
    method: "UPI",
    gross: 2000,
    refund: 2000,
    status: "Refunded"
  },
  {
    id: "TXN-5007",
    order: "ORD-1007",
    date: "2026-12-20",
    customer: "Ishaan Rao",
    method: "Wallet",
    gross: 950,
    refund: 0,
    status: "Pending"
  }
];

function exportCSV(rows) {
  const data = [
    ["Transaction ID", "Order ID", "Date", "Customer", "Payment Method", "Gross Revenue", "Refund", "Net Revenue", "Status"],
    ...rows.map(row => [
      row.id,
      row.order,
      row.date,
      row.customer,
      row.method,
      row.gross,
      row.refund,
      row.gross - row.refund,
      row.status
    ])
  ];

  const csv = data.map(row =>
    row.map(value => `"${String(value ?? "").replace(/"/g, '""')}"`).join(",")
  ).join("\r\n");

  const blob = new Blob(["\uFEFF" + csv], {
    type: "text/csv;charset=utf-8;"
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "netryx-ecommerce-revenue-ledger.csv";
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export default function ECommerceRevenueLedger({ onNavigate }) {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("All");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");

  const filtered = useMemo(() => {
    const query = search.trim().toLowerCase();

    return SAMPLE_TRANSACTIONS.filter(row => {
      const matchesSearch = !query || [
        row.id,
        row.order,
        row.customer,
        row.method
      ].some(value => value.toLowerCase().includes(query));

      const matchesStatus = status === "All" || row.status === status;
      const matchesFrom = !fromDate || row.date >= fromDate;
      const matchesTo = !toDate || row.date <= toDate;

      return matchesSearch && matchesStatus && matchesFrom && matchesTo;
    });
  }, [search, status, fromDate, toDate]);

  const summary = useMemo(() => {
    const successful = filtered.filter(row =>
      row.status === "Successful" || row.status === "Partially Refunded"
    );

    const gross = successful.reduce((sum, row) => sum + row.gross, 0);
    const refunds = successful.reduce((sum, row) => sum + row.refund, 0);
    const net = gross - refunds;

    return {
      gross,
      refunds,
      net,
      transactions: filtered.length,
      successful: successful.length,
      average: successful.length ? net / successful.length : 0
    };
  }, [filtered]);

  return (
    <main className="ec-page ec-revenue-page">
      <header className="ec-page-heading">
        <div>
          <div className="ec-breadcrumb">
            <button
              type="button"
              className="ec-revenue-back"
              onClick={() => onNavigate?.("sec:E-Commerce:Dashboard")}
            >
              E-Commerce dashboard
            </button>
            <span>/</span>
            <span>Revenue Ledger</span>
          </div>
          <span className="ec-eyebrow">SALES & FINANCE</span>
          <h1>Revenue Ledger</h1>
          <p>Track store collections, refunds and net revenue.</p>
        </div>

        <button
          type="button"
          className="ec-revenue-export"
          onClick={() => exportCSV(filtered)}
        >
          Export CSV
        </button>
      </header>

      <div className="ec-revenue-demo-note">
        Sample preview data · Backend integration pending
      </div>

      <section className="ec-revenue-summary">
        <article className="ec-revenue-stat ec-revenue-stat-primary">
          <span>Net revenue</span>
          <strong>{money(summary.net)}</strong>
          <small>Gross revenue minus refunds</small>
        </article>
        <article className="ec-revenue-stat">
          <span>Gross revenue</span>
          <strong>{money(summary.gross)}</strong>
          <small>Successful collections</small>
        </article>
        <article className="ec-revenue-stat">
          <span>Refunds</span>
          <strong>{money(summary.refunds)}</strong>
          <small>Refunded amount</small>
        </article>
        <article className="ec-revenue-stat">
          <span>Transactions</span>
          <strong>{summary.transactions}</strong>
          <small>{summary.successful} successful or partially refunded</small>
        </article>
        <article className="ec-revenue-stat">
          <span>Average collection</span>
          <strong>{money(summary.average)}</strong>
          <small>Net revenue per qualifying transaction</small>
        </article>
      </section>

      <section className="ec-revenue-table-panel">
        <div className="ec-revenue-table-heading">
          <div>
            <h2>Transaction history</h2>
            <p>Revenue collected through store orders.</p>
          </div>
          <span>{filtered.length} records</span>
        </div>

        <div className="ec-revenue-filters">
          <input
            type="search"
            placeholder="Search transaction, order or customer"
            value={search}
            onChange={event => setSearch(event.target.value)}
          />

          <select value={status} onChange={event => setStatus(event.target.value)}>
            <option value="All">All statuses</option>
            <option value="Successful">Successful</option>
            <option value="Partially Refunded">Partially refunded</option>
            <option value="Refunded">Refunded</option>
            <option value="Pending">Pending</option>
          </select>

          <label>
            From
            <input
              type="date"
              value={fromDate}
              onChange={event => setFromDate(event.target.value)}
            />
          </label>

          <label>
            To
            <input
              type="date"
              value={toDate}
              onChange={event => setToDate(event.target.value)}
            />
          </label>

          <button
            type="button"
            onClick={() => {
              setSearch("");
              setStatus("All");
              setFromDate("");
              setToDate("");
            }}
          >
            Clear
          </button>
        </div>

        <div className="ec-revenue-table-wrap">
          <table className="ec-revenue-table">
            <thead>
              <tr>
                <th>Transaction</th>
                <th>Order</th>
                <th>Date</th>
                <th>Customer</th>
                <th>Payment method</th>
                <th>Gross</th>
                <th>Refund</th>
                <th>Net revenue</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map(row => (
                <tr key={row.id}>
                  <td>{row.id}</td>
                  <td>{row.order}</td>
                  <td>{row.date}</td>
                  <td>{row.customer}</td>
                  <td>{row.method}</td>
                  <td>{money(row.gross)}</td>
                  <td>{money(row.refund)}</td>
                  <td className="ec-revenue-net">
                    {money(row.gross - row.refund)}
                  </td>
                  <td>
                    <span className={`ec-revenue-status ec-status-${row.status.toLowerCase().replaceAll(" ", "-")}`}>
                      {row.status}
                    </span>
                  </td>
                </tr>
              ))}
              {!filtered.length && (
                <tr>
                  <td colSpan="9" className="ec-revenue-empty">
                    No transactions match these filters.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}
