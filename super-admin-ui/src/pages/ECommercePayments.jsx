import React, { useState } from "react";
import "./ECommerceModules.css";

const money = n => `₹${Number(n || 0).toLocaleString("en-IN", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2
})}`;

const blank = {
  transaction: "", order: "", customer: "", method: "UPI",
  amount: "", date: "", status: "Pending",
  gst: false, rate: 18, taxType: "CGST + SGST",
  sellerGSTIN: "", customerGSTIN: ""
};

function taxBreakdown(p) {
  const total = Number(p.amount || 0);
  const rate = p.gst ? Number(p.rate || 0) : 0;
  const subtotal = Math.round(total / (1 + rate / 100) * 100) / 100;
  const tax = Math.round((total - subtotal) * 100) / 100;
  return { total, subtotal, tax, rate };
}

export default function ECommercePayments({ seed, onNavigate }) {
  const [payments, setPayments] = useState(() => {
    try {
      const saved = localStorage.getItem("netryx-ec-payments-v1");
      return saved ? JSON.parse(saved) : seed.map(p => ({ ...blank, ...p }));
    } catch {
      return seed.map(p => ({ ...blank, ...p }));
    }
  });
  const [tab, setTab] = useState("Payments");
  const [activeKpi, setActiveKpi] = useState("");
  const [search, setSearch] = useState("");
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(blank);
  const [view, setView] = useState(null);
  const [error, setError] = useState("");

  const update = next => {
    setPayments(next);
    localStorage.setItem("netryx-ec-payments-v1", JSON.stringify(next));
  };

  const invoices = payments.filter(p =>
    p.status === "Successful" || p.status === "Refunded"
  );

  const invoiceNo = p => `INV-${p.transaction.replace(/^PAY-/, "")}`;

  const add = () => {
    setForm({ ...blank, date: new Date().toISOString().slice(0, 10) });
    setError("");
    setEditing("new");
  };

  const edit = p => {
    setForm({ ...p });
    setError("");
    setEditing(p.id);
  };

  const save = e => {
    e.preventDefault();
    if (payments.some(p => p.id !== editing &&
        p.transaction.toLowerCase() === form.transaction.trim().toLowerCase())) {
      setError("Transaction ID already exists.");
      return;
    }
    const existing = payments.find(p => p.id === editing);
    if (existing && ["Successful", "Refunded"].includes(existing.status) &&
        !["Successful", "Refunded"].includes(form.status)) {
      setError("An invoiced payment cannot return to a pending or failed status.");
      return;
    }
    const p = {
      ...form,
      transaction: form.transaction.trim(),
      id: editing === "new" ? Date.now() : editing,
      amount: Number(form.amount)
    };
    update(editing === "new" ? [p, ...payments] :
      payments.map(item => item.id === editing ? p : item));
    setEditing(null);
  };

  const change = (key, value) => setForm(f => ({ ...f, [key]: value }));

  const download = p => {
    const t = taxBreakdown(p);
    const lines = [
      "NETRYX — INVOICE", invoiceNo(p),
      `Order: ${p.order}`, `Transaction: ${p.transaction}`,
      `Customer: ${p.customer}`, `Date: ${p.date}`,
      `Method: ${p.method}`, `Status: ${p.status}`,
      `Seller GSTIN: ${p.sellerGSTIN || "—"}`,
      `Customer GSTIN: ${p.customerGSTIN || "—"}`,
      `Subtotal: ${money(t.subtotal)}`,
      ...(p.gst ? p.taxType === "IGST"
        ? [`IGST (${t.rate}%): ${money(t.tax)}`]
        : [`CGST (${t.rate / 2}%): ${money(t.tax / 2)}`,
           `SGST (${t.rate / 2}%): ${money(t.tax / 2)}`]
        : ["GST: Not applicable"]),
      `Total paid: ${money(t.total)}`
    ];
    const url = URL.createObjectURL(new Blob([lines.join("\n")], {
      type: "text/plain;charset=utf-8"
    }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `${invoiceNo(p)}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const selectKpi = label => {
    const next = activeKpi === label ? "" : label;
    setActiveKpi(next);
    setTab(next === "Invoices" ? "Invoices" : "Payments");
    setSearch("");
  };

  const rows = (tab === "Payments" ? payments : invoices)
    .filter(p => !["Successful", "Collected"].includes(activeKpi) || p.status === "Successful")
    .filter(p =>
    [p.transaction, p.order, p.customer, p.status, invoiceNo(p)]
      .some(v => String(v).toLowerCase().includes(search.toLowerCase()))
  );

  return (
    <main className="ecm-page ecm-dashboard-match">
      <div className="ecm-topline">
        <button className="ecm-back" onClick={() => onNavigate?.("sec:E-Commerce:Dashboard")}>
          ← E-Commerce overview
        </button>
        <span className="ecm-preview">Preview data · Local storage</span>
      </div>

      <header className="ecm-heading">
        <div>
          <div className="ecm-kicker">NETRYX E-COMMERCE / PAYMENTS</div>
          <h1>Payments & Invoices</h1>
          <p>Manage transactions, invoices and GST details.</p>
        </div>
        <div className="ecm-actions">
          <button className="ecm-btn ecm-btn-primary" onClick={add}>＋ Add payment</button>
        </div>
      </header>

      <section className="ecm-summary ecm-module-stats">
        {[
          ["Transactions", payments.length],
          ["Successful", payments.filter(p => p.status === "Successful").length],
          ["Invoices", invoices.length],
          ["Collected", money(payments.filter(p => p.status === "Successful")
            .reduce((sum, p) => sum + Number(p.amount), 0))]
        ].map(([label, value], i) =>
          <article key={label}
            role="button" tabIndex={0}
            aria-pressed={activeKpi === label}
            onClick={() => selectKpi(label)}
            onKeyDown={e => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                selectKpi(label);
              }
            }}
            style={{ cursor: "pointer", outline: activeKpi === label ? "2px solid #FD7004" : undefined }}
            className={`ecm-stat-card ecm-stat-${i + 1}`}>
            <div className="ecm-stat-top"><span>{label}</span><i>•</i></div>
            <strong>{value}</strong>
          </article>
        )}
      </section>

      <section className="ecm-panel ecm-module-panel">
        <div className="ecm-toolbar">
          {["Payments", "Invoices"].map(t =>
            <button key={t} className={`ecm-btn ${tab === t ? "ecm-btn-primary" : "ecm-btn-secondary"}`}
              onClick={() => { setTab(t); setSearch(""); setActiveKpi(""); }}>{t}</button>
          )}
          <input placeholder="Search..." value={search} onChange={e => setSearch(e.target.value)} />
        </div>
        <div className="ecm-table-scroll">
          <table className="ecm-table ecm-module-table">
            <thead><tr>
              <th>{tab === "Payments" ? "Transaction ID" : "Invoice ID"}</th>
              <th>Order</th><th>Customer</th><th>Date</th>
              <th>Amount</th><th>Status</th><th>Actions</th>
            </tr></thead>
            <tbody>
              {rows.map(p => <tr key={p.id}>
                <td>{tab === "Payments" ? p.transaction : invoiceNo(p)}</td>
                <td>{p.order}</td><td>{p.customer}</td><td>{p.date}</td>
                <td>{money(p.amount)}</td>
                <td><span className={`ecm-status ${p.status.toLowerCase()}`}>{p.status}</span></td>
                <td><div className="ecm-row-actions">
                  {tab === "Payments"
                    ? <button onClick={() => edit(p)}>Edit</button>
                    : <><button onClick={() => setView(p)}>View</button>
                        <button onClick={() => download(p)}>Download</button></>}
                </div></td>
              </tr>)}
              {!rows.length && <tr><td colSpan="7" className="ecm-empty">No records found.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      {editing !== null && <div className="ecm-modal-backdrop">
        <form className="ecm-modal" onSubmit={save}>
          <div className="ecm-modal-heading">
            <h2>{editing === "new" ? "Add payment" : "Edit payment"}</h2>
            <button type="button" onClick={() => setEditing(null)}>×</button>
          </div>
          <div className="ecm-form-grid">
            {[
              ["transaction", "Transaction ID", "text"],
              ["order", "Order ID", "text"],
              ["customer", "Customer", "text"],
              ["amount", "Total paid (GST inclusive)", "number"],
              ["date", "Payment date", "date"]
            ].map(([key, label, type]) =>
              <label key={key}><span>{label}</span>
                <input required type={type} min={type === "number" ? "0" : undefined}
                  step={type === "number" ? "0.01" : undefined}
                  value={form[key]} onChange={e => change(key, e.target.value)} />
              </label>
            )}
            <label><span>Payment method</span>
              <select value={form.method} onChange={e => change("method", e.target.value)}>
                {["UPI", "Card", "Net banking", "Cash", "Wallet"].map(x => <option key={x}>{x}</option>)}
              </select>
            </label>
            <label><span>Payment status</span>
              <select value={form.status} onChange={e => change("status", e.target.value)}>
                {["Pending", "Successful", "Failed", "Refunded"].map(x => <option key={x}>{x}</option>)}
              </select>
            </label>
            <label><span>Apply GST</span>
              <select value={form.gst ? "yes" : "no"} onChange={e => change("gst", e.target.value === "yes")}>
                <option value="no">No</option><option value="yes">Yes</option>
              </select>
            </label>
            {form.gst && <>
              <label><span>Seller GSTIN</span>
                <input required maxLength={15} value={form.sellerGSTIN}
                  onChange={e => change("sellerGSTIN", e.target.value.toUpperCase())} />
              </label>
              <label><span>Customer GSTIN (optional)</span>
                <input maxLength={15} value={form.customerGSTIN}
                  onChange={e => change("customerGSTIN", e.target.value.toUpperCase())} />
              </label>
              <label><span>GST rate</span>
                <select value={form.rate} onChange={e => change("rate", Number(e.target.value))}>
                  {[0, 5, 12, 18, 28].map(x => <option key={x} value={x}>{x}%</option>)}
                </select>
              </label>
              <label><span>Tax type</span>
                <select value={form.taxType} onChange={e => change("taxType", e.target.value)}>
                  <option>CGST + SGST</option><option>IGST</option>
                </select>
              </label>
            </>}
          </div>
          {form.gst && <p>Subtotal: {money(taxBreakdown(form).subtotal)} · GST: {money(taxBreakdown(form).tax)}</p>}
          {error && <p role="alert">{error}</p>}
          <div className="ecm-modal-actions">
            <button type="button" className="ecm-btn ecm-btn-secondary" onClick={() => setEditing(null)}>Cancel</button>
            <button className="ecm-btn ecm-btn-primary" type="submit">Save payment</button>
          </div>
        </form>
      </div>}

      {view && <div className="ecm-modal-backdrop">
        <div className="ecm-modal">
          <div className="ecm-modal-heading">
            <h2>Invoice {invoiceNo(view)}</h2>
            <button onClick={() => setView(null)}>×</button>
          </div>
          <p>Customer: {view.customer}</p>
          <p>Order: {view.order}</p>
          <p>Transaction: {view.transaction}</p>
          <p>Date: {view.date}</p>
          <p>Payment method: {view.method}</p>
          <p>Status: {view.status}</p>
          <p>Subtotal: {money(taxBreakdown(view).subtotal)}</p>
          {view.gst && <>
            <p>Seller GSTIN: {view.sellerGSTIN}</p>
            <p>Customer GSTIN: {view.customerGSTIN || "—"}</p>
            {view.taxType === "IGST"
              ? <p>IGST ({view.rate}%): {money(taxBreakdown(view).tax)}</p>
              : <><p>CGST ({view.rate / 2}%): {money(taxBreakdown(view).tax / 2)}</p>
                  <p>SGST ({view.rate / 2}%): {money(taxBreakdown(view).tax / 2)}</p></>}
          </>}
          <h3>Total: {money(view.amount)}</h3>
          <div className="ecm-modal-actions">
            <button className="ecm-btn ecm-btn-secondary" onClick={() => setView(null)}>Close</button>
            <button className="ecm-btn ecm-btn-primary" onClick={() => download(view)}>Download invoice</button>
          </div>
        </div>
      </div>}
    </main>
  );
}
