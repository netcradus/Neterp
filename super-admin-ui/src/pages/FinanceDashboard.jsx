import React, { useState } from "react";
import "./ECommerceDashboard.css";
import "./FinanceDashboard.css";

const SECTOR = "Finance & Accounting";

const modules = [
  { name: "Accounts", icon: "▤", value: 24, note: "Active accounts", tone: "orange" },
  { name: "Invoices", icon: "▧", value: 48, note: "Total invoices", tone: "blue" },
  { name: "Expenses", icon: "↗", value: 18, note: "Recorded expenses", tone: "purple" },
  { name: "Payments", icon: "₹", value: 32, note: "Completed payments", tone: "green" },
  { name: "Reports", icon: "▥", value: 6, note: "Available reports", tone: "orange" }
];

const money = value => new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0
}).format(value);

const samples = {
  "7 days": {
    revenue: 28450, outstanding: 4200, expenses: 12400,
    income: [12, 20, 16, 30, 25, 38, 45],
    costs: [8, 12, 10, 18, 16, 22, 25],
    labels: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
  },
  "30 days": {
    revenue: 124500, outstanding: 18500, expenses: 68700,
    income: [20, 32, 28, 42, 35, 55, 48, 64, 58, 76, 88, 96],
    costs: [12, 18, 16, 24, 20, 30, 27, 38, 34, 45, 50, 56],
    labels: ["1", "3", "5", "7", "9", "11", "13", "15", "17", "21", "25", "30"]
  },
  "90 days": {
    revenue: 358000, outstanding: 42000, expenses: 192000,
    income: [22, 35, 30, 48, 40, 58, 52, 70, 62, 82, 76, 98],
    costs: [14, 22, 19, 28, 24, 34, 31, 42, 38, 48, 45, 58],
    labels: ["1", "8", "15", "22", "29", "36", "43", "50", "57", "64", "75", "90"]
  }
};

function PanelHeading({ eyebrow, title, description }) {
  return (
    <div className="ec-panel-heading">
      <div>
        <span className="ec-eyebrow">{eyebrow}</span>
        <h3>{title}</h3>
        <p>{description}</p>
      </div>
    </div>
  );
}

function MetricCard({ item, onClick }) {
  return (
    <article
      className={`ec-card ec-kpi ec-kpi-${item.tone} ec-clickable`}
      role="button"
      tabIndex={0}
      onClick={onClick}
      onKeyDown={e => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onClick();
        }
      }}
    >
      <div className="ec-kpi-top">
        <span className="ec-kpi-label">{item.name}</span>
        <span className="ec-kpi-icon">{item.icon}</span>
      </div>
      <div className="ec-kpi-value">{item.value}</div>
      <div className="ec-kpi-bottom">
        <span className="ec-muted">{item.note}</span>
      </div>
      <span className="ec-kpi-decoration" />
    </article>
  );
}

function Chart({ data }) {
  const points = values => values.map((v, i) =>
    `${20 + i * 560 / (values.length - 1)},${180 - v * 1.5}`
  ).join(" ");

  return (
    <div>
      <svg viewBox="0 0 600 210" width="100%" role="img"
        aria-label="Revenue and expense trends">
        {[30, 80, 130, 180].map(y => (
          <line key={y} x1="20" x2="580" y1={y} y2={y}
            stroke="currentColor" opacity=".12" strokeDasharray="4 5" />
        ))}
        <polyline points={points(data.income)} fill="none"
          stroke="#f47721" strokeWidth="3.5" strokeLinejoin="round" />
        <polyline points={points(data.costs)} fill="none"
          stroke="#6593e8" strokeWidth="3" strokeLinejoin="round" />
      </svg>
      <div style={{display:"flex", gap:18, fontSize:12, flexWrap:"wrap"}}>
        <span style={{color:"#f47721"}}>● Revenue</span>
        <span style={{color:"#6593e8"}}>● Expenses</span>
      </div>
    </div>
  );
}

function StatusRow({ label, count, total, tone }) {
  return (
    <div className="ec-status-row">
      <div className="ec-status-label">
        <span><i className={`ec-status-dot ${tone}`} />{label}</span>
        <strong>{count}</strong>
      </div>
      <div className="ec-status-track">
        <span className={tone}
          style={{width: `${total ? count / total * 100 : 0}%`}} />
      </div>
    </div>
  );
}

export default function FinanceDashboard({ onNavigate }) {
  const [period, setPeriod] = useState("30 days");
  const data = samples[period];
  const open = module => onNavigate?.(`sec:${SECTOR}:${module}`);

  return (
    <main className="ec-page finance-dashboard">
      <header className="ec-page-heading">
        <div>
          <div className="ec-breadcrumb">Workspace <span>/</span> Finance & Accounting</div>
          <h1>Financial overview<span>.</span></h1>
          <p>Monitor accounts, invoices, expenses and financial performance.</p>
        </div>
        <div className="ec-header-actions">
          <span className="ec-preview-pill"><i /> Preview data</span>
        </div>
      </header>

      <section className="ec-hero ec-hero-orbit">
        <div className="ec-hero-content">
          <span className="ec-hero-eyebrow"><i /> NETRYX FINANCE OVERVIEW</span>
          <h2>Financial clarity.<br />Better <em>decisions.</em></h2>
          <p>One connected view of your financial records and accounting workflows.</p>
          <div className="ec-hero-tags">
            <span>✦ Accounts</span>
            <span>✦ Invoices</span>
            <span>✦ Payments</span>
          </div>
        </div>

        <div className="ec-hero-visual">
          <div className="ec-hero-glow" />
          <div className="ec-orbit ec-orbit-one" />
          <div className="ec-orbit ec-orbit-two" />
          <div className="ec-orbit ec-orbit-three" />
          <div className="ec-hero-core">
            <span className="ec-core-symbol">N</span>
            <strong>NETRYX</strong>
            <small>FINANCE</small>
          </div>

          <div className="ec-float-card ec-float-top ec-navigable"
            role="button" tabIndex={0}
            title="Double-click to open Accounts"
            onDoubleClick={() => open("Accounts")}
            onKeyDown={e => { if (e.key === "Enter") open("Accounts"); }}>
            <span>Total revenue</span>
            <strong>{money(data.revenue)}</strong>
            <small>↗ Financial income</small>
          </div>

          <div className="ec-float-card ec-float-bottom ec-navigable"
            role="button" tabIndex={0}
            title="Double-click to open Invoices"
            onDoubleClick={() => open("Invoices")}
            onKeyDown={e => { if (e.key === "Enter") open("Invoices"); }}>
            <span>Outstanding invoices</span>
            <strong>{money(data.outstanding)}</strong>
            <small>Awaiting payment</small>
          </div>
        </div>

        <div className="ec-hero-bottom">
          <span>FINANCIAL PERFORMANCE</span>
          <span>One clear view of your finances <b>↗</b></span>
        </div>
      </section>

      <section className="ec-section">
        <div className="ec-section-heading">
          <div>
            <span className="ec-eyebrow">FINANCE OVERVIEW</span>
            <h2>Accounting at a glance</h2>
            <p>Access your financial modules.</p>
          </div>
          <div className="ec-period-control">
            {Object.keys(samples).map(p => (
              <button key={p} className={period === p ? "active" : ""}
                onClick={() => setPeriod(p)}>{p}</button>
            ))}
          </div>
        </div>

        <div className="ec-kpi-grid finance-kpi-grid">
          {modules.map(item => (
            <MetricCard key={item.name} item={item}
              onClick={() => open(item.name)} />
          ))}
        </div>
      </section>

      <section className="ec-section">
        <div className="ec-section-heading">
          <div>
            <span className="ec-eyebrow">FINANCIAL ANALYTICS</span>
            <h2>Track financial performance</h2>
            <p>Understand income, spending and profitability.</p>
          </div>
        </div>

        <div className="ec-analytics-grid">
          <article className="ec-card ec-panel">
            <PanelHeading eyebrow="INCOME & EXPENSES"
              title="Financial trend"
              description={`Revenue and expenses for ${period}.`} />
            <Chart data={data} />
          </article>

          <article className="ec-card ec-panel">
            <PanelHeading eyebrow="PROFITABILITY"
              title="Profit overview"
              description="Income remaining after recorded expenses." />
            <div className="ec-kpi-value">
              {money(data.revenue - data.expenses)}
            </div>
            <div className="ec-status-list">
              <StatusRow label="Expense share"
                count={data.expenses} total={data.revenue} tone="orange" />
              <StatusRow label="Profit share"
                count={data.revenue - data.expenses}
                total={data.revenue} tone="green" />
            </div>
          </article>
        </div>
      </section>

      <section className="ec-section">
        <div className="ec-section-heading">
          <div>
            <span className="ec-eyebrow">ACCOUNTING OPERATIONS</span>
            <h2>Financial status</h2>
          </div>
        </div>

        <div className="finance-status-grid">
          <article className="ec-card ec-panel">
            <PanelHeading eyebrow="INVOICES" title="Invoice status"
              description="Track invoice settlement." />

            <div className="ec-status-list">
              <StatusRow label="Paid" count={32} total={48} tone="green" />
              <StatusRow label="Pending" count={12} total={48} tone="orange" />
              <StatusRow label="Overdue" count={4} total={48} tone="purple" />
            </div>

            <button className="ec-button ec-button-secondary"
              onClick={() => open("Invoices")}>View invoices ↗</button>
          </article>

          <article className="ec-card ec-panel">
            <PanelHeading eyebrow="PAYMENTS" title="Payment status"
              description="Monitor payment processing." />

            <div className="ec-status-list">
              <StatusRow label="Completed" count={32} total={40} tone="green" />
              <StatusRow label="Pending" count={6} total={40} tone="orange" />
              <StatusRow label="Failed" count={2} total={40} tone="purple" />
            </div>

            <button className="ec-button ec-button-secondary"
              onClick={() => open("Payments")}>View payments ↗</button>
          </article>
        </div>
      </section>

      <footer className="ec-dashboard-footer">
        <span><i /> Showing sample financial data</span>
      </footer>
    </main>
  );
}
