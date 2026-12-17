
import React, { useMemo, useState, useCallback } from "react";
import "./ECommerceDashboard.css";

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

function MetricCard({ icon, label, value, note, trend, tone = "orange" }) {
  return (
    <article className={`ec-card ec-kpi ec-kpi-${tone}`}>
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

export default function ECommerceDashboard({ data, onRefresh }) {
  const [period, setPeriod] = useState("30 days");
  const [refreshing, setRefreshing] = useState(false);
  const [selectedProduct, setSelectedProduct] = useState(null);
  const [lastUpdated, setLastUpdated] = useState(new Date());

  const isPreview = !data;
  const base = data || SAMPLE_DATA;

  // Real period-specific data can be supplied as data.periods["7 days"], etc.
  const dashboard = data?.periods?.[period] || base;

  const hasPeriodData = Boolean(data?.periods?.[period]);

  const orderTotal =
    Number(dashboard.pendingOrders || 0) +
    Number(dashboard.processingOrders || 0) +
    Number(dashboard.shippedOrders || 0) +
    Number(dashboard.deliveredOrders || 0);

  const refresh = useCallback(async () => {
    if (!onRefresh || refreshing) return;

    setRefreshing(true);
    try {
      await onRefresh();
      setLastUpdated(new Date());
    } catch (error) {
      console.error("E-Commerce dashboard refresh failed:", error);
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
    link.download = "netryx-ecommerce-products.csv";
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
          <div className="ec-breadcrumb">Workspace <span>/</span> E-Commerce</div>
          <h1>Your store at a glance<span>.</span></h1>
          <p>Understand sales, customers, orders and store performance in one place.</p>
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

      <section className="ec-hero">
        <div className="ec-hero-content">
          <span className="ec-hero-eyebrow"><i /> NETRYX COMMERCE OVERVIEW</span>
          <h2>Every order tells<br />a story of <em>growth.</em></h2>
          <p>
            See what is happening across your store, discover opportunities
            and keep your business moving forward.
          </p>
          <div className="ec-hero-tags">
            <span>✦ Sales overview</span>
            <span>✦ Customer insights</span>
            <span>✦ Store operations</span>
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
            <small>COMMERCE</small>
          </div>

          <div className="ec-float-card ec-float-top">
            <span>Today's revenue</span>
            <strong>{money(dashboard.todayRevenue)}</strong>
            <small>↗ Store activity</small>
          </div>

          <div className="ec-float-card ec-float-bottom">
            <span>New orders</span>
            <strong>{number(dashboard.newOrders)}</strong>
            <small>Orders received today</small>
          </div>
        </div>

        <div className="ec-hero-bottom">
          <span>STORE PERFORMANCE</span>
          <span>One clear view of your business <b>↗</b></span>
        </div>
      </section>

      <section className="ec-section">
        <div className="ec-section-heading">
          <div>
            <span className="ec-eyebrow">PERFORMANCE SNAPSHOT</span>
            <h2>The numbers that matter</h2>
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
            Period-specific figures are not available from the connected data source.
            Showing the supplied dashboard totals.
          </p>
        )}

        <div className="ec-kpi-grid">
          <MetricCard icon="₹" label="Total revenue" value={money(dashboard.revenue)} trend={dashboard.revenueGrowth} />
          <MetricCard icon="↗" label="Total orders" value={number(dashboard.orders)} trend={dashboard.orderGrowth} tone="purple" />
          <MetricCard icon="♙" label="Customers" value={number(dashboard.customers)} note="Customers in your store" tone="blue" />
          <MetricCard icon="◈" label="Average order value" value={money(dashboard.averageOrder)} note="Average spend per order" tone="green" />
        </div>
      </section>

      <section className="ec-section">
        <div className="ec-section-heading">
          <div>
            <span className="ec-eyebrow">STORE INTELLIGENCE</span>
            <h2>Understand your sales</h2>
            <p>Track revenue movement and sales activity.</p>
          </div>
        </div>

        <div className="ec-analytics-grid">
          <article className="ec-card ec-panel ec-revenue-panel">
            <PanelHeading
              eyebrow="REVENUE TREND"
              title="Revenue over time"
              description={`Reporting period: ${period}`}
            />
            <div className="ec-chart-summary">
              <strong>{money(dashboard.revenue)}</strong>
              {dashboard.revenueGrowth !== undefined && <Trend value={dashboard.revenueGrowth} />}
            </div>
            <LineChart
              values={dashboard.revenueSeries || []}
              labels={dashboard.revenueLabels || []}
            />
          </article>

          <article className="ec-card ec-panel ec-sales-panel">
            <PanelHeading
              eyebrow="ORDER ACTIVITY"
              title="Sales activity"
              description="Compare activity across the week."
            />
            <div className="ec-chart-summary">
              <strong>{number(dashboard.orders)} <small>orders</small></strong>
              <span className="ec-chart-caption">Selected period</span>
            </div>
            <BarChart
              values={dashboard.salesSeries || []}
              labels={dashboard.salesLabels || []}
            />
          </article>
        </div>
      </section>

      <section className="ec-section">
        <div className="ec-section-heading">
          <div>
            <span className="ec-eyebrow">DAILY OPERATIONS</span>
            <h2>Keep your store moving</h2>
            <p>A quick view of orders, fulfilment and customer experience.</p>
          </div>
        </div>

        <div className="ec-operations-grid">
          <article className="ec-card ec-panel">
            <PanelHeading eyebrow="ORDER MANAGEMENT" title="Order status" description="Know what needs attention." />
            <div className="ec-order-total">
              <strong>{number(orderTotal)}</strong>
              <span>Orders in overview</span>
            </div>
            <div className="ec-status-list">
              <StatusRow label="Pending" count={dashboard.pendingOrders || 0} total={orderTotal} tone="orange" />
              <StatusRow label="Processing" count={dashboard.processingOrders || 0} total={orderTotal} tone="blue" />
              <StatusRow label="Shipped" count={dashboard.shippedOrders || 0} total={orderTotal} tone="purple" />
              <StatusRow label="Delivered" count={dashboard.deliveredOrders || 0} total={orderTotal} tone="green" />
            </div>
          </article>

          <article className="ec-card ec-panel ec-customer-panel">
            <PanelHeading eyebrow="CUSTOMER EXPERIENCE" title="Your customers" description="A snapshot of customer engagement." />
            <div className="ec-customer-highlight">
              <div className="ec-customer-icon">♙</div>
              <div>
                <strong>{number(dashboard.activeVisitors)}</strong>
                <span>Active visitors right now</span>
              </div>
            </div>
            <div className="ec-customer-stats">
              <div><strong>{number(dashboard.customers)}</strong><span>Total customers</span></div>
              <div><strong>{number(dashboard.returningCustomers)}</strong><span>Returning customers</span></div>
              <div>
                <strong>{Number(dashboard.satisfaction || 0).toFixed(1)}<small>/5</small></strong>
                <span>Customer rating</span>
              </div>
            </div>
          </article>

          <article className="ec-card ec-panel ec-fulfilment-panel">
            <PanelHeading eyebrow="BUSINESS HEALTH" title="Store health" description="A few indicators to keep an eye on." />
            <div className="ec-health-stat">
              <span>Average fulfilment time</span>
              <strong>{dashboard.fulfilment ?? "—"} <small>days</small></strong>
            </div>
            <div className="ec-health-stat">
              <span>Profit margin</span>
              <strong>{dashboard.profit ?? "—"}%</strong>
            </div>
            <div className="ec-health-note">
              <span>✦</span>
              Keep an eye on pending orders and low-stock products to maintain a smooth customer experience.
            </div>
          </article>
        </div>
      </section>

      <section className="ec-section">
        <div className="ec-section-heading">
          <div>
            <span className="ec-eyebrow">PRODUCT PERFORMANCE</span>
            <h2>Products to watch</h2>
            <p>See which products are selling and which need replenishment.</p>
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
                  <th>Product</th><th>SKU</th><th>Units sold</th>
                  <th>Revenue</th><th>Stock</th><th>Status</th><th />
                </tr>
              </thead>
              <tbody>
                {products.map(product => (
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
                ))}
              </tbody>
            </table>
          </div>

          {selectedProduct && (
            <div className="ec-product-detail">
              <div>
                <strong>{selectedProduct.name}</strong>
                <span>{selectedProduct.sku} · Product overview</span>
              </div>
              <div><strong>{number(selectedProduct.sold)}</strong><span>Units sold</span></div>
              <div><strong>{money(selectedProduct.revenue)}</strong><span>Revenue</span></div>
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
