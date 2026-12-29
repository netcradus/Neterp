
import React, { useMemo, useState, useCallback } from "react";
import "./ECommerceDashboard.css";
import "./RetailDashboard.css";

const SAMPLE_DATA = {
  todayRevenue: 2450,
  newOrders: 4,
  activeVisitors: 18,
  revenue: 12450,
  revenueGrowth: 5.2,
  orders: 18,
  orderGrowth: 3.1,
  averageOrder: 692,
  profit: 22,
  fulfilment: 2.1,
  satisfaction: 4.5,
  customers: 86,
  returningCustomers: 32,
  pendingOrders: 5,
  processingOrders: 4,
  shippedOrders: 6,
  deliveredOrders: 3,
  completedSales: 14,
  pendingSales: 4,
  purchaseOrders: 3,
  receivedPurchases: 1,
  pendingPurchases: 2,
  pendingReturns: 2,
  approvedReturns: 1,
  refundedReturns: 0,
  products: [
    { name: "Classic Cotton Shirt", sku: "PRD-001", sold: 12, revenue: 2400, stock: 34, status: "In stock" },
    { name: "Everyday Sneakers", sku: "PRD-002", sold: 8, revenue: 3200, stock: 5, status: "Low stock" },
    { name: "Premium Backpack", sku: "PRD-003", sold: 6, revenue: 1800, stock: 21, status: "In stock" },
    { name: "Essential Watch", sku: "PRD-004", sold: 5, revenue: 1500, stock: 0, status: "Out of stock" }
  ],
  revenueSeries: [28, 42, 35, 58, 48, 72, 62, 80, 68, 91, 76, 100],
  revenueLabels: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"],
  salesSeries: [32, 48, 40, 65, 54, 78, 68],
  salesLabels: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
};

const PERIODS = ["7 days", "30 days", "90 days"];

const money = value =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0
  }).format(Number(value || 0));

const number = value =>
  new Intl.NumberFormat("en-IN").format(Number(value || 0));

function Trend({ value, label = "vs previous period" }) {
  const positive = Number(value) >= 0;

  return (
    <span className={`ec-trend ${positive ? "positive" : "negative"}`}>
      <span>{positive ? "↗" : "↘"}</span>
      {Math.abs(Number(value || 0)).toFixed(1)}%
      <small>{label}</small>
    </span>
  );
}

function MetricCard({ icon, label, value, note, trend, tone = "orange", onClick }) {
  return (
    <article
      className={`ec-card ec-kpi ec-kpi-${tone} ec-clickable`}
      role="button"
      tabIndex={0}
      onClick={onClick}
      onKeyDown={e => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onClick?.();
        }
      }}
    >
      <div className="ec-kpi-top">
        <span className="ec-kpi-label">{label}</span>
        <span className="ec-kpi-icon">{icon}</span>
      </div>
      <div className="ec-kpi-value">{value}</div>
      <div className="ec-kpi-bottom">
        {trend !== undefined
          ? <Trend value={trend} />
          : <span className="ec-muted">{note}</span>}
      </div>
      <span className="ec-kpi-decoration" />
    </article>
  );
}

function PanelHeading({ eyebrow, title, description, action }) {
  return (
    <div className="ec-panel-heading">
      <div>
        {eyebrow && <span className="ec-eyebrow">{eyebrow}</span>}
        <h3>{title}</h3>
        {description && <p>{description}</p>}
      </div>
      {action}
    </div>
  );
}

function LineChart({ values = [], labels = [] }) {
  const [active, setActive] = useState(null);
  const width = 640;
  const height = 220;
  const pad = 20;
  const safeValues = values.length ? values : [0];
  const max = Math.max(...safeValues, 1) * 1.15;

  const points = safeValues.map((value, index) => ({
    x: pad + index * (width - pad * 2) / Math.max(safeValues.length - 1, 1),
    y: height - pad - value / max * (height - pad * 2),
    value
  }));

  const line = points.map((p, i) =>
    `${i === 0 ? "M" : "L"} ${p.x} ${p.y}`
  ).join(" ");

  const area = `${line} L ${points[points.length - 1].x} ${height - pad} L ${points[0].x} ${height - pad} Z`;

  return (
    <div className="ec-chart-wrap">
      <div className="ec-chart-tooltip">
        {active !== null
          ? `${labels[active] || `Point ${active + 1}`}: ${number(values[active])}`
          : "Hover over the chart to explore"}
      </div>

      <svg viewBox={`0 0 ${width} ${height}`} className="ec-line-chart" role="img" aria-label="Revenue trend">
        <defs>
          <linearGradient id="ecChartGradient" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#f47721" stopOpacity=".35" />
            <stop offset="100%" stopColor="#f47721" stopOpacity="0" />
          </linearGradient>
        </defs>

        {[0.25, 0.5, 0.75].map(f => (
          <line
            key={f}
            x1={pad}
            x2={width - pad}
            y1={height - f * (height - pad * 2)}
            y2={height - f * (height - pad * 2)}
            className="ec-chart-gridline"
          />
        ))}

        <path d={area} fill="url(#ecChartGradient)" />
        <path d={line} className="ec-chart-line" />

        {points.map((point, index) => (
          <g
            key={index}
            onMouseEnter={() => setActive(index)}
            onMouseLeave={() => setActive(null)}
          >
            <circle cx={point.x} cy={point.y} r="13" className="ec-chart-hit" />
            <circle
              cx={point.x}
              cy={point.y}
              r={active === index ? 6 : 3.5}
              className="ec-chart-dot"
            />
          </g>
        ))}
      </svg>

      <div className="ec-chart-labels">
        {safeValues.map((_, i) => (
          <span key={i}>{labels[i] || `P${i + 1}`}</span>
        ))}
      </div>
    </div>
  );
}

function BarChart({ values = [], labels = [] }) {
  const [active, setActive] = useState(null);
  const max = Math.max(...values, 1);

  return (
    <div className="ec-bar-chart">
      {values.map((value, index) => (
        <div
          key={index}
          className={`ec-bar-column ${active === index ? "active" : ""}`}
          onMouseEnter={() => setActive(index)}
          onMouseLeave={() => setActive(null)}
        >
          <div className="ec-bar-value">{number(value)}</div>
          <div className="ec-bar-track">
            <div
              className="ec-bar-fill"
              style={{ height: `${value / max * 100}%` }}
            />
          </div>
          <span>{labels[index] || `P${index + 1}`}</span>
        </div>
      ))}
    </div>
  );
}

function StatusRow({ label, count, total, tone }) {
  const percentage = total ? count / total * 100 : 0;

  return (
    <div className="ec-status-row">
      <div className="ec-status-label">
        <span><i className={`ec-status-dot ${tone}`} />{label}</span>
        <strong>{number(count)}</strong>
      </div>
      <div className="ec-status-track">
        <span className={tone} style={{ width: `${percentage}%` }} />
      </div>
    </div>
  );
}

export default function RetailDashboard({ onNavigate, data, onRefresh }) {
  const [period, setPeriod] = useState("30 days");
  const [refreshing, setRefreshing] = useState(false);
  const [selectedProduct, setSelectedProduct] = useState(null);
  const [lastUpdated, setLastUpdated] = useState(new Date());

  const isPreview = !data;
  const base = data || SAMPLE_DATA;

  // Prefer supplied period-specific data. Local preview data is derived
  // from the existing 30-day sample baseline.
  const previewFactors = {
    "7 days": 7 / 30,
    "30 days": 1,
    "90 days": 3
  };

  const factor = previewFactors[period] || 1;

  const periodPreview = isPreview ? {
    ...base,
    revenue: Math.round(base.revenue * factor),
    revenueGrowth: period === "7 days" ? 2.4
      : period === "30 days" ? base.revenueGrowth : 8.1,
    orders: Math.round(base.orders * factor),
    customers: Math.round(base.customers * factor),
    todayRevenue: base.todayRevenue,
    newOrders: base.newOrders,
    returningCustomers: Math.round(base.returningCustomers * factor),
    pendingOrders: Math.round(base.pendingOrders * factor),
    processingOrders: Math.round(base.processingOrders * factor),
    shippedOrders: Math.round(base.shippedOrders * factor),
    deliveredOrders: Math.round(base.deliveredOrders * factor),
    completedSales: base.completedSales == null ? undefined
      : Math.round(base.completedSales * factor),
    pendingSales: base.pendingSales == null ? undefined
      : Math.round(base.pendingSales * factor),
    purchaseOrders: base.purchaseOrders == null ? undefined
      : Math.round(base.purchaseOrders * factor),
    receivedPurchases: base.receivedPurchases == null ? undefined
      : Math.round(base.receivedPurchases * factor),
    pendingPurchases: base.pendingPurchases == null ? undefined
      : Math.round(base.pendingPurchases * factor),
    pendingReturns: base.pendingReturns == null ? undefined
      : Math.round(base.pendingReturns * factor),
    approvedReturns: base.approvedReturns == null ? undefined
      : Math.round(base.approvedReturns * factor),
    refundedReturns: base.refundedReturns == null ? undefined
      : Math.round(base.refundedReturns * factor),
    paymentSuccessRate: period === "7 days" ? 96.2
      : period === "30 days" ? 94.5 : 95.1,
    returnRate: period === "7 days" ? 2.1
      : period === "30 days" ? 3.4 : 3.0,
    products: (base.products || []).map(product => ({
      ...product,
      sold: Math.round(Number(product.sold || 0) * factor),
      revenue: Math.round(Number(product.revenue || 0) * factor)
    })),
    revenueSeries: (base.revenueSeries || []).map(value =>
      Math.max(1, Math.round(value * factor))
    ),
    salesSeries: (base.salesSeries || []).map(value =>
      Math.max(1, Math.round(value * factor))
    )
  } : base;

  const dashboard = data?.periods?.[period] || periodPreview;
  const hasPeriodData = Boolean(data?.periods?.[period]);

  const orderTotal =
    Number(dashboard.pendingOrders || 0) +
    Number(dashboard.processingOrders || 0) +
    Number(dashboard.shippedOrders || 0) +
    Number(dashboard.deliveredOrders || 0);

  const purchaseTotal = Number(dashboard.purchaseOrders || 0);
  const returnTotal =
    Number(dashboard.pendingReturns || 0) +
    Number(dashboard.approvedReturns || 0) +
    Number(dashboard.refundedReturns || 0);

  const refresh = useCallback(async () => {
    if (!onRefresh || refreshing) return;

    setRefreshing(true);
    try {
      await onRefresh();
      setLastUpdated(new Date());
    } catch (error) {
      console.error("Retail dashboard refresh failed:", error);
    } finally {
      setRefreshing(false);
    }
  }, [onRefresh, refreshing]);

  const exportProducts = useCallback(() => {
    const rows = [
      ["Product", "SKU", "Units sold", "Revenue", "Stock", "Status"],
      ...(dashboard.products || []).map(p => [
        p.name, p.sku, p.sold, p.revenue, p.stock, p.status
      ])
    ];

    const csv = rows.map(row =>
      row.map(cell =>
        `"${String(cell ?? "").replace(/"/g, '""')}"`
      ).join(",")
    ).join("\n");

    const blob = new Blob(["\uFEFF" + csv], {
      type: "text/csv;charset=utf-8;"
    });

    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "netryx-retail-products.csv";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }, [dashboard.products]);

  const products = dashboard.products || [];

  return (
    <main className="ec-page">
      <header className="ec-page-heading">
        <div>
          <div className="ec-breadcrumb">Workspace <span>/</span> Retail</div>
          <h1>Your store at a glance<span>.</span></h1>
          <p>Manage products, customers, sales, inventory, purchases and returns in one place.</p>
        </div>

        <div className="ec-header-actions">
          {isPreview && <span className="ec-preview-pill"><i /> Preview data</span>}
          <button className="ec-button ec-button-secondary" onClick={exportProducts}>
            ↓ Export
          </button>
          <button
            className="ec-button ec-button-primary"
            onClick={refresh}
            disabled={!onRefresh || refreshing}
          >
            <span className={refreshing ? "ec-spin" : ""}>↻</span>
            {refreshing ? "Refreshing" : "Refresh"}
          </button>
        </div>
      </header>

      <section className="ec-hero ec-hero-orbit">
        <div className="ec-hero-content">
          <span className="ec-hero-eyebrow"><i /> NETRYX RETAIL OVERVIEW</span>
          <h2>Your store.<br />Your <em>growth.</em></h2>
          <p>One connected view of your products, customers, sales and inventory.</p>
          <div className="ec-hero-tags">
            <span>✦ Products</span>
            <span>✦ Sales</span>
            <span>✦ Customers</span>
          </div>
        </div>
        <div className="ec-hero-visual" aria-hidden="true">
          <div className="ec-hero-glow" />
          <div className="ec-orbit ec-orbit-one" />
          <div className="ec-orbit ec-orbit-two" />
          <div className="ec-orbit ec-orbit-three" />
          <div className="ec-hero-core">
            <span className="ec-core-symbol">N</span>
            <strong>NETRYX</strong>
            <small>RETAIL</small>
          </div>
          <div
            className="ec-float-card ec-float-top ec-navigable"
            role="button"
            tabIndex={0}
            title="Double-click to open Sales"
            onDoubleClick={() => onNavigate?.("sec:Retail:Sales")}
            onKeyDown={e => {
              if (e.key === "Enter") onNavigate?.("sec:Retail:Sales")
            }}
          >
            <span>Today's sales</span>
            <strong>{money(dashboard.todayRevenue)}</strong>
            <small>↗ Store activity</small>
          </div>
          <div
            className="ec-float-card ec-float-bottom ec-navigable"
            role="button"
            tabIndex={0}
            title="Double-click to open Purchases"
            onDoubleClick={() => onNavigate?.("sec:Retail:Purchases")}
            onKeyDown={e => {
              if (e.key === "Enter") onNavigate?.("sec:Retail:Purchases")
            }}
          >
            <span>New sales</span>
            <strong>{number(dashboard.newOrders)}</strong>
            <small>Sales recorded today</small>
          </div>
        </div>
        <div className="ec-hero-bottom">
          <span>STORE PERFORMANCE</span>
          <span>One clear view of your business <b>↗</b></span>
        </div>
      </section>

      {/* MODULE DASHBOARD — HERO ABOVE THIS SECTION IS PRESERVED */}

      <section className="ec-section">
        <div className="ec-section-heading">
          <div>
            <span className="ec-eyebrow">STORE OVERVIEW</span>
            <h2>Your business at a glance</h2>
            <p>Insights across products, customers, sales and inventory.</p>
          </div>

          <div className="ec-period-control" aria-label="Select reporting period">
            {PERIODS.map(item => (
              <button
                key={item}
                className={period === item ? "active" : ""}
                onClick={() => setPeriod(item)}
              >
                {item}
              </button>
            ))}
          </div>
        </div>

        {!hasPeriodData && !isPreview && (
          <p className="ec-period-note">
            Period-specific figures are not available. Showing the supplied dashboard totals.
          </p>
        )}

        <div className="ec-kpi-grid">
          <MetricCard
            icon="₹"
            label="Monthly Revenue"
            value={money(dashboard.revenue)}
            trend={dashboard.revenueGrowth}
            note="Monthly revenue ledger"
            tone="orange"
            onClick={() => onNavigate?.("sec:Retail:RevenueLedger")}
          />
          <MetricCard
            icon="▦"
            label="Products"
            value={number(products.length)}
            note="Products in your catalogue"
            tone="orange"
            onClick={() => onNavigate?.("sec:Retail:Products")}
          />
          <MetricCard
            icon="₹"
            label="Sales"
            value={number(dashboard.orders)}
            note={`${number(dashboard.completedSales ?? dashboard.orders)} completed sales`}
            tone="green"
            onClick={() => onNavigate?.("sec:Retail:Sales")}
          />
          <MetricCard
            icon="↥"
            label="Purchases"
            value={number(purchaseTotal)}
            note={`${number(dashboard.pendingPurchases)} awaiting receipt`}
            tone="blue"
            onClick={() => onNavigate?.("sec:Retail:Purchases")}
          />
          <MetricCard
            icon="↩"
            label="Returns"
            value={number(returnTotal)}
            note={`${number(dashboard.pendingReturns)} pending review`}
            tone="purple"
            onClick={() => onNavigate?.("sec:Retail:Returns")}
          />
          <MetricCard
            icon="▤"
            label="Store Passbook"
            value="View ledger"
            note="Monthly statements · Transactions"
            tone="orange"
            onClick={() => onNavigate?.("sec:Retail:Passbook")}
          />
        </div>
      </section>

      <section className="ec-section">
        <div className="ec-section-heading">
          <div>
            <span className="ec-eyebrow">SALES ANALYTICS</span>
            <h2>Track your store performance</h2>
            <p>Understand revenue trends and daily sales activity.</p>
          </div>
        </div>

        <div className="ec-analytics-grid">
          <article className="ec-card ec-panel ec-revenue-panel">
            <PanelHeading
              eyebrow="SALES PERFORMANCE"
              title="Revenue trend"
              description={`Revenue activity for ${period}`}
            />
            <LineChart
              values={dashboard.revenueSeries || []}
              labels={dashboard.revenueLabels || []}
            />
          </article>

          <article className="ec-card ec-panel ec-sales-panel">
            <PanelHeading
              eyebrow="SALES ACTIVITY"
              title="Sales activity"
              description="Sales activity across the week."
            />
            {dashboard.salesSeries?.length ? (
              <BarChart
                values={dashboard.salesSeries}
                labels={dashboard.salesLabels || []}
              />
            ) : (
              <div className="ec-empty-state">
                <span>◈</span>
                <strong>No sales breakdown available</strong>
                <p>Sales data will appear when provided by your connected data source.</p>
              </div>
            )}
          </article>
        </div>
      </section>

      <section className="ec-section">
        <div className="ec-section-heading">
          <div>
            <span className="ec-eyebrow">DAILY OPERATIONS</span>
            <h2>Manage store operations</h2>
            <p>Monitor sales, customer activity, stock, purchases and returns.</p>
          </div>
        </div>

        <div className="ec-operations-grid">
          <article className="ec-card ec-panel">
            <PanelHeading eyebrow="SALES" title="Sales overview"
              description="Track store sales activity." />
            <div className="ec-status-list">
              <StatusRow
                label="Completed sales"
                count={dashboard.completedSales ?? dashboard.orders ?? 0}
                total={dashboard.orders || 0}
                tone="green"
              />
              <StatusRow
                label="Pending sales"
                count={dashboard.pendingSales || 0}
                total={dashboard.orders || 0}
                tone="orange"
              />
            </div>
            <button className="ec-button ec-button-secondary"
              onClick={() => onNavigate?.("sec:Retail:Sales")}>
              View sales ↗
            </button>
          </article>

          <article className="ec-card ec-panel">
            <PanelHeading eyebrow="INVENTORY" title="Stock health"
              description="Identify products that need replenishment." />
            <div className="ec-status-list">
              {["In stock", "Low stock", "Out of stock"].map((status, i) => (
                <StatusRow key={status} label={status}
                  count={products.filter(p => p.status === status).length}
                  total={products.length}
                  tone={["green", "orange", "purple"][i]} />
              ))}
            </div>
            <button className="ec-button ec-button-secondary"
              onClick={() => onNavigate?.("sec:Retail:Inventory")}>
              View inventory ↗
            </button>
          </article>

          <article className="ec-card ec-panel">
            <PanelHeading eyebrow="PURCHASES" title="Supplier purchases"
              description="Track purchase orders and incoming stock." />
            <div className="ec-status-list">
              <StatusRow
                label="Received"
                count={dashboard.receivedPurchases || 0}
                total={purchaseTotal}
                tone="green"
              />
              <StatusRow
                label="Pending receipt"
                count={dashboard.pendingPurchases || 0}
                total={purchaseTotal}
                tone="orange"
              />
            </div>
            <button className="ec-button ec-button-secondary"
              onClick={() => onNavigate?.("sec:Retail:Purchases")}>
              View purchases ↗
            </button>
          </article>

          <article className="ec-card ec-panel">
            <PanelHeading eyebrow="RETURNS" title="Returns overview"
              description="Review returned items and resolution status." />
            <div className="ec-status-list">
              <StatusRow
                label="Pending review"
                count={dashboard.pendingReturns || 0}
                total={returnTotal}
                tone="orange"
              />
              <StatusRow
                label="Approved"
                count={dashboard.approvedReturns || 0}
                total={returnTotal}
                tone="blue"
              />
              <StatusRow
                label="Refunded"
                count={dashboard.refundedReturns || 0}
                total={returnTotal}
                tone="green"
              />
            </div>
            <button className="ec-button ec-button-secondary"
              onClick={() => onNavigate?.("sec:Retail:Returns")}>
              View returns ↗
            </button>
          </article>
        </div>
      </section>

      <section className="ec-section">
        <div className="ec-section-heading">
          <div>
            <span className="ec-eyebrow">PRODUCT CATALOGUE</span>
            <h2>Product performance</h2>
            <p>Review product sales, revenue and available stock.</p>
          </div>
          <button className="ec-button ec-button-secondary" onClick={exportProducts}>
            ↓ Export products
          </button>
        </div>

        <article className="ec-card ec-panel ec-products-panel">
          <div className="ec-table-wrap">
            <table className="ec-products-table">
              <thead>
                <tr>
                  <th>Product</th>
                  <th>SKU</th>
                  <th>Units sold</th>
                  <th>Revenue</th>
                  <th>Stock</th>
                  <th>Status</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {products.length ? products.map(product => (
                  <tr
                    key={product.sku}
                    onClick={() => setSelectedProduct(
                      selectedProduct?.sku === product.sku ? null : product
                    )}
                  >
                    <td><strong>{product.name}</strong></td>
                    <td className="ec-muted">{product.sku}</td>
                    <td>{number(product.sold)}</td>
                    <td><strong>{money(product.revenue)}</strong></td>
                    <td>{number(product.stock)}</td>
                    <td>
                      <span className={`ec-stock-status ${
                        product.status === "In stock" ? "in-stock" :
                        product.status === "Low stock" ? "low-stock" : "out-stock"
                      }`}>
                        {product.status}
                      </span>
                    </td>
                    <td><span className="ec-row-action">↗</span></td>
                  </tr>
                )) : (
                  <tr>
                    <td colSpan="7" className="ec-muted">
                      No product data available.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          {selectedProduct && (
            <div className="ec-product-detail">
              <div>
                <strong>{selectedProduct.name}</strong>
                <span>{selectedProduct.sku} · Product overview</span>
              </div>
              <div>
                <strong>{number(selectedProduct.sold)}</strong>
                <span>Units sold</span>
              </div>
              <div>
                <strong>{money(selectedProduct.revenue)}</strong>
                <span>Revenue</span>
              </div>
              <button onClick={() => setSelectedProduct(null)}>Close</button>
            </div>
          )}
        </article>
      </section>

      <footer className="ec-dashboard-footer">
        <span><i /> {isPreview ? "Showing sample dashboard data" : "Connected dashboard data"}</span>
        <span>Last updated: {lastUpdated.toLocaleTimeString("en-IN", {
          hour: "2-digit",
          minute: "2-digit"
        })}</span>
      </footer>
    </main>
  );
}
