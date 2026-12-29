import React, { useMemo, useState } from "react";
import "./ECommerceDashboard.css";
import "./RetailPassbook.css";

const money = value =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0
  }).format(Number(value || 0));

const monthBounds = month => {
  const [year, monthNumber] = month.split("-").map(Number);
  const lastDay = new Date(year, monthNumber, 0).getDate();

  return {
    start: `${month}-01`,
    end: `${month}-${String(lastDay).padStart(2, "0")}`
  };
};

const today = new Date();
const initialMonth =
  `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}`;

const initialBounds = monthBounds(initialMonth);

const SAMPLE_RECORDS = [
  {
    id: "order-1",
    date: "2026-12-21",
    type: "Order",
    reference: "SAL-1001",
    customer: "Aarav Sharma",
    amount: 3600,
    status: "Processing",
    details: "Order payment status: Paid"
  },
  {
    id: "order-2",
    date: "2026-12-21",
    type: "Order",
    reference: "SAL-1002",
    customer: "Meera Kapoor",
    amount: 2400,
    status: "Pending",
    details: "Order payment status: Paid"
  },
  {
    id: "order-3",
    date: "2026-12-20",
    type: "Order",
    reference: "SAL-1003",
    customer: "Rohan Verma",
    amount: 1200,
    status: "Pending",
    details: "Order payment status: Pending"
  },
  {
    id: "payment-1",
    date: "2026-12-21",
    type: "Payment",
    reference: "PAY-5001",
    customer: "Aarav Sharma",
    amount: 3600,
    status: "Successful",
    details: "UPI · Order SAL-1001"
  },
  {
    id: "payment-2",
    date: "2026-12-21",
    type: "Payment",
    reference: "PAY-5002",
    customer: "Meera Kapoor",
    amount: 2400,
    status: "Successful",
    details: "Card · Order SAL-1002"
  },
  {
    id: "payment-3",
    date: "2026-12-20",
    type: "Payment",
    reference: "PAY-5003",
    customer: "Rohan Verma",
    amount: 1200,
    status: "Pending",
    details: "UPI · Order SAL-1003"
  },
  {
    id: "return-1",
    date: "2026-12-20",
    type: "Return",
    reference: "RET-2001",
    customer: "Meera Kapoor",
    amount: 1200,
    status: "Requested",
    details: "Size issue · Order SAL-0991"
  },
  {
    id: "return-2",
    date: "2026-12-19",
    type: "Return",
    reference: "RET-2002",
    customer: "Aarav Sharma",
    amount: 2400,
    status: "Approved",
    details: "Damaged item · Order SAL-0984"
  }
];

function exportCSV(records, month, gstAmounts = {}) {
  const rows = [
    ["Date", "Transaction Type", "Reference", "Customer", "Amount", "Status", "Details", "GST Amount"],
    ...records.map(row => [
      row.date,
      row.type,
      row.reference,
      row.customer,
      row.amount,
      row.status,
      row.details,
      gstAmounts[row.id] ?? 0
    ])
  ];

  const csv = rows.map(row =>
    row.map(value =>
      `"${String(value ?? "").replace(/"/g, '""')}"`
    ).join(",")
  ).join("\r\n");

  const blob = new Blob(["\uFEFF" + csv], {
    type: "text/csv;charset=utf-8;"
  });

  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");

  link.href = url;
  link.download = `netryx-retail-passbook-${month}.csv`;

  document.body.appendChild(link);
  link.click();
  link.remove();

  URL.revokeObjectURL(url);
}

export default function RetailPassbook({ onNavigate }) {
  const [month, setMonth] = useState(initialMonth);
  const [fromDate, setFromDate] = useState(initialBounds.start);
  const [toDate, setToDate] = useState(initialBounds.end);
  const [type, setType] = useState("All");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState(null);
  const [activeKpi, setActiveKpi] = useState("");
  const [gstAmounts, setGstAmounts] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem("netryx-retail-passbook-gst") || "{}");
    } catch {
      return {};
    }
  });

  const saveGst = (id, value) => {
    const next = { ...gstAmounts, [id]: Math.max(0, Number(value) || 0) };
    setGstAmounts(next);
    localStorage.setItem("netryx-retail-passbook-gst", JSON.stringify(next));
  };

  const selectKpi = key => {
    setActiveKpi(activeKpi === key ? "" : key);
    setType("All");
    setSearch("");
    setSelected(null);
  };

  const bounds = monthBounds(month);

  const records = useMemo(() => {
    return SAMPLE_RECORDS
      .filter(row =>
        row.date >= fromDate &&
        row.date <= toDate &&
        row.date.startsWith(month)
      )
      .sort((a, b) => b.date.localeCompare(a.date));
  }, [month, fromDate, toDate]);

  const visibleRecords = useMemo(() => {
    const query = search.trim().toLowerCase();

    return records.filter(row => {
      const matchesType = type === "All" || row.type === type;

      const matchesSearch = !query || [
        row.reference,
        row.customer,
        row.details,
        row.status,
        row.type
      ].some(value =>
        String(value || "").toLowerCase().includes(query)
      );

      const matchesKpi = !activeKpi ||
        (activeKpi === "revenue" && row.type === "Payment" && row.status === "Successful") ||
        (activeKpi === "orders" && row.type === "Order") ||
        (activeKpi === "returns" && row.type === "Return") ||
        (activeKpi === "payments" && row.type === "Payment" && row.status === "Successful");

      return matchesType && matchesSearch && matchesKpi;
    });
  }, [records, type, search, activeKpi]);

  const summary = useMemo(() => ({
    revenue: records
      .filter(row => row.type === "Payment" && row.status === "Successful")
      .reduce((sum, row) => sum + Number(row.amount || 0), 0),

    successfulPayments: records.filter(
      row => row.type === "Payment" && row.status === "Successful"
    ).length,

    orders: records.filter(row => row.type === "Order").length,

    returns: records.filter(row => row.type === "Return").length,

    returnValue: records
      .filter(row => row.type === "Return")
      .reduce((sum, row) => sum + Number(row.amount || 0), 0)
  }), [records]);

  const changeMonth = value => {
    if (!value) return;

    const next = monthBounds(value);
    setMonth(value);
    setFromDate(next.start);
    setToDate(next.end);
    setSelected(null);
  };

  const changeFrom = value => {
    setFromDate(value);
    if (value > toDate) setToDate(value);
    setSelected(null);
  };

  const changeTo = value => {
    setToDate(value);
    if (value < fromDate) setFromDate(value);
    setSelected(null);
  };

  return (
    <main className="ec-page ec-passbook-page">
      <header className="ec-page-heading">
        <div>
          <div className="ec-breadcrumb">
            <button
              type="button"
              className="ec-passbook-back"
              onClick={() => onNavigate?.("sec:Retail:Dashboard")}
            >
              Retail dashboard
            </button>
            <span>/</span>
            Store Passbook
          </div>

          <h1>Store passbook<span>.</span></h1>
          <p>
            Your monthly record of orders, payments and customer returns.
          </p>
        </div>

        <div className="ec-header-actions">
          <span className="ec-preview-pill"><i /> Sample data</span>

          <button
            type="button"
            className="ec-button ec-button-primary"
            onClick={() => exportCSV(visibleRecords, month, gstAmounts)}
          >
            ↓ Download CSV
          </button>
        </div>
      </header>

      <section className="ec-section ec-passbook-section">
        <div className="ec-section-heading">
          <div>
            <span className="ec-eyebrow">PASSBOOK FILTERS</span>
            <h2>Transaction overview</h2>
            <p>Select a month and date range to review your store activity.</p>
          </div>
        </div>

        <article className="ec-card ec-passbook">
          <div className="ec-passbook-controls">
            <label>
              <span>Month and year</span>
              <input
                type="month"
                value={month}
                onChange={event => changeMonth(event.target.value)}
              />
            </label>

            <label>
              <span>From date</span>
              <input
                type="date"
                min={bounds.start}
                max={bounds.end}
                value={fromDate}
                onChange={event => changeFrom(event.target.value)}
              />
            </label>

            <label>
              <span>To date</span>
              <input
                type="date"
                min={bounds.start}
                max={bounds.end}
                value={toDate}
                onChange={event => changeTo(event.target.value)}
              />
            </label>
          </div>

          <div className="ec-passbook-summary">
            <button type="button"
              className={`ec-passbook-kpi ${activeKpi === "revenue" ? "active" : ""}`}
              aria-pressed={activeKpi === "revenue"}
              onClick={() => selectKpi("revenue")}>
              <span>Revenue received</span>
              <strong>{money(summary.revenue)}</strong>
              <small>Successful payments only</small>
            </button>

            <button type="button"
              className={`ec-passbook-kpi ${activeKpi === "orders" ? "active" : ""}`}
              aria-pressed={activeKpi === "orders"}
              onClick={() => selectKpi("orders")}>
              <span>Total orders</span>
              <strong>{summary.orders}</strong>
              <small>Orders in selected date range</small>
            </button>

            <button type="button"
              className={`ec-passbook-kpi ${activeKpi === "returns" ? "active" : ""}`}
              aria-pressed={activeKpi === "returns"}
              onClick={() => selectKpi("returns")}>
              <span>Returns</span>
              <strong>{summary.returns}</strong>
              <small>{money(summary.returnValue)} requested value</small>
            </button>

            <button type="button"
              className={`ec-passbook-kpi ${activeKpi === "payments" ? "active" : ""}`}
              aria-pressed={activeKpi === "payments"}
              onClick={() => selectKpi("payments")}>
              <span>Successful payments</span>
              <strong>{summary.successfulPayments}</strong>
              <small>Confirmed payment transactions</small>
            </button>
          </div>

          <div className="ec-passbook-toolbar">
            <label className="ec-passbook-search">
              <span aria-hidden="true">⌕</span>
              <input
                type="search"
                placeholder="Search reference, customer or status..."
                value={search}
                onChange={event => setSearch(event.target.value)}
              />
            </label>

            <select
              aria-label="Filter transaction type"
              value={type}
              onChange={event => { setType(event.target.value); setActiveKpi(""); setSelected(null); }}
            >
              <option value="All">All transactions</option>
              <option value="Order">Orders</option>
              <option value="Payment">Payments</option>
              <option value="Return">Returns</option>
            </select>
          </div>

          <div className="ec-passbook-results">
            <span>{visibleRecords.length} transactions shown</span>
            <button
              type="button"
              className="ec-passbook-download"
              onClick={() => exportCSV(visibleRecords, month, gstAmounts)}
              disabled={!visibleRecords.length}
            >
              ↓ Download filtered records
            </button>
          </div>

          {visibleRecords.length ? (
            <div className="ec-passbook-table-wrap">
              <table className="ec-passbook-table">
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Type</th>
                    <th>Reference</th>
                    <th>Customer</th>
                    <th>Amount</th>
                    <th>Status</th>
                    <th />
                  </tr>
                </thead>

                <tbody>
                  {visibleRecords.map(row => (
                    <React.Fragment key={row.id}>
                      <tr
                        className={selected === row.id ? "selected" : ""}
                        onClick={() =>
                          setSelected(selected === row.id ? null : row.id)
                        }
                      >
                        <td>{row.date}</td>
                        <td>
                          <span className={`ec-passbook-type ${row.type.toLowerCase()}`}>
                            {row.type}
                          </span>
                        </td>
                        <td><strong>{row.reference}</strong></td>
                        <td>{row.customer}</td>
                        <td><strong>{money(row.amount)}</strong></td>
                        <td>{row.status}</td>
                        <td>
                          <span className="ec-passbook-expand">
                            {selected === row.id ? "−" : "+"}
                          </span>
                        </td>
                      </tr>

                      {selected === row.id && (
                        <tr className="ec-passbook-detail">
                          <td colSpan="7">
                            <strong>{row.type} details</strong>
                            <span>Reference: {row.reference}</span>
                            <span>Customer: {row.customer}</span>
                            <span>{row.details}</span>
                            <span>Status: {row.status}</span>
                            {row.type === "Payment" && (
                              <label className="ec-passbook-gst" onClick={e => e.stopPropagation()}>
                                GST amount (₹)
                                <input type="number" min="0" step="0.01"
                                  value={gstAmounts[row.id] ?? ""}
                                  placeholder="Enter GST amount"
                                  onChange={e => saveGst(row.id, e.target.value)} />
                              </label>
                            )}
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="ec-passbook-empty">
              No sample transactions match the selected filters.
            </div>
          )}

          <div className="ec-passbook-footnote">
            Revenue includes successful payments only. Orders and payments are
            displayed as separate ledger entries and are not added together.
            Return amounts represent requested return values, not confirmed refunds.
            This page currently uses sample preview data.
          </div>
        </article>
      </section>
    </main>
  );
}
