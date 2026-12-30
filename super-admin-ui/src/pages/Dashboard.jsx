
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
  salesSeries: [32, 48, 40, 65, 54, 78, 68],
  salesLabels: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
};

const PERIODS = ["7 days", "30 days", "90 days"];

const money = (value) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0
  }).format(Number(value || 0));

const number = (value) =>
  new Intl.NumberFormat("en-IN").format(Number(value || 0));

function Icon({ children, className = "" }) {
  return <span className={`ec-icon ${className}`} aria-hidden="true">{children}</span>;
}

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
        <Icon>{icon}</Icon>
      </div>
      <div className="ec-kpi-value">{value}</div>
      <div className="ec-kpi-bottom">
        {trend !== undefined ? <Trend value={trend} /> : <span className="ec-muted">{note}</span>}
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

function LineChart({ values, labels }) {
  const [active, setActive] = useState(null);
  const width = 640;
  const height = 220;
  const pad = 18;
  const max = Math.max(...values, 10) * 1.15;
  const points = values.map((value, index) => ({
    x: pad + (index * (width - pad * 2)) / Math.max(values.length - 1, 1),
    y: height - pad - (value / max) * (height - pad * 2),
    value
  }));

  const line = points.map((p, i) => `${i === 0 ? "M" : "L"} ${p.x} ${p.y}`).join(" ");
  const area = `${line} L ${points[points.length - 1].x} ${height - pad} L ${points[0].x} ${height - pad} Z`;

  return (
    <div className="ec-chart-wrap">
      <div className="ec-chart-tooltip">
        {active !== null
          ? `${labels?.[active] || `Point ${active + 1}`}: ${number(values[active])}`
          : "Move over the chart to explore"}
      </div>
      <svg className="ec-line-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Revenue trend chart">
        {[0.25, 0.5, 0.75].map((fraction) => (
          <line key={fraction} x1={pad} x2={width - pad} y1={height - fraction * (height - pad * 2)} y2={height - fraction * (height - pad * 2)} className="ec-chart-gridline" />
        ))}
        <path d={area} className="ec-chart-area" />
        <path d={line} className="ec-chart-line" />
        {points.map((point, index) => (
          <g key={index} onMouseEnter={() => setActive(index)} onMouseLeave={() => setActive(null)}>
            <circle cx={point.x} cy={point.y} r="13" className="ec-chart-hit" />
            <circle cx={point.x} cy={point.y} r={active === index ? 6 : 3.5} className="ec-chart-dot" />
          </g>
        ))}
      </svg>
      <div className="ec-chart-labels">
        {(labels || values.map((_, i) => `P${i + 1}`)).map((label, i) => (
          <span key={i}>{label}</span>
        ))}
      </div>
    </div>
  );
}

function BarChart({ values, labels }) {
  const [active, setActive] = useState(null);
  const max = Math.max(...values, 1);

  return (
    <div className="ec-bar-chart">
      {values.map((value, index) => (
        <div
          className={`ec-bar-column ${active === index ? "active" : ""}`}
          key={index}
          onMouseEnter={() => setActive(index)}
          onMouseLeave={() => setActive(null)}
        >
          <div className="ec-bar-value">{number(value)}</div>
          <div className="ec-bar-track">
            <div className="ec-bar-fill" style={{ height: `${(value / max) * 100}%` }} />
          </div>
          <span>{labels?.[index] || `P${index + 1}`}</span>
        </div>
      ))}
    </div>
  );
}

function StatusRow({ label, count, total, tone }) {
  const percentage = total ? (count / total) * 100 : 0;

  return (
    <div className="ec-status-row">
      <div className="ec-status-label">
        <span><i className={`ec-status-dot ${tone}`} />{label}</span>
        <strong>{count}</strong>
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
  const [lastUpdated, setLastUpdated] = useState(new Date());
  const [selectedProduct, setSelectedProduct] = useState(null);

  const dashboard = data || SAMPLE_DATA;
  const isPreview = !data;

  const periodFactor = period === "7 days" ? 0.28 : period === "90 days" ? 2.7 : 1;

  const metrics = useMemo(() => ({
    revenue: dashboard.revenue * periodFactor,
    orders: Math.max(0, Math.round(dashboard.orders * periodFactor)),
    revenueSeries: dashboard.revenueSeries.map((v) => Math.round(v * periodFactor)),
    salesSeries: dashboard.salesSeries.map((v) => Math.max(0, Math.round(v * periodFactor)))
  }), [dashboard, periodFactor]);

  const orderTotal =
    dashboard.pendingOrders +
    dashboard.processingOrders +
    dashboard.shippedOrders +
    dashboard.deliveredOrders;

  const refresh = useCallback(async () => {
    if (!onRefresh || refreshing) return;
    setRefreshing(true);
    try {
      await onRefresh();
      setLastUpdated(new Date());
    } finally {
      setRefreshing(false);
    }
  }, [onRefresh, refreshing]);

  const exportProducts = useCallback(() => {
    const rows = [
      ["Product", "SKU", "Units sold", "Revenue", "Stock", "Status"],
      ...dashboard.products.map((p) => [p.name, p.sku, p.sold, p.revenue, p.stock, p.status])
    ];
    const csv = rows.map((row) => row.map((cell) => `"${String(cell ?? "").replace(/"/g, '""')}"`).join(",")).join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8;" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "ecommerce-products.csv";
    link.click();
    URL.revokeObjectURL(url);
  }, [dashboard.products]);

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
          <button className="ec-button ec-button-secondary" onClick={exportProducts}>↓ Export</button>
          <button className="ec-button ec-button-primary" onClick={refresh} disabled={!onRefresh || refreshing}>
            <span className={refreshing ? "ec-spin" : ""}>↻</span> {refreshing ? "Refreshing" : "Refresh"}
          </button>
        </div>
      </header>

      <section className="ec-hero">
        <div className="ec-hero-content">
          <span className="ec-hero-eyebrow"><i /> NETRYX COMMERCE OVERVIEW</span>
          <h2>Every order tells<br />a story of <em>growth.</em></h2>
          <p>See what is happening across your store, discover opportunities and keep your business moving forward.</p>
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
            {PERIODS.map((item) => (
              <button key={item} className={period === item ? "active" : ""} onClick={() => setPeriod(item)}>
                {item}
              </button>
            ))}
          </div>
        </div>

        <div className="ec-kpi-grid">
          <MetricCard icon="₹" label="Total revenue" value={money(metrics.revenue)} trend={dashboard.revenueGrowth} />
          <MetricCard icon="↗" label="Total orders" value={number(metrics.orders)} trend={dashboard.orderGrowth} tone="purple" />
          <MetricCard icon="♙" label="Customers" value={number(dashboard.customers)} note="Customers in your store" tone="blue" />
          <MetricCard icon="◈" label="Average order value" value={money(dashboard.averageOrder)} note="Average spend per order" tone="green" />
        </div>
      </section>

      <section className="ec-section">
        <div className="ec-section-heading">
          <div>
            <span className="ec-eyebrow">STORE INTELLIGENCE</span>
            <h2>Understand your sales</h2>
            <p>Track revenue movement and sales activity over your selected period.</p>
          </div>
        </div>

        <div className="ec-analytics-grid">
          <article className="ec-card ec-panel ec-revenue-panel">
            <PanelHeading
              eyebrow="REVENUE TREND"
              title="Revenue over time"
              description={`Performance across the last ${period.toLowerCase()}.`}
            />
            <div className="ec-chart-summary">
              <strong>{money(metrics.revenue)}</strong>
              <Trend value={dashboard.revenueGrowth} />
            </div>
            <LineChart values={metrics.revenueSeries} labels={["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"]} />
          </article>

          <article className="ec-card ec-panel ec-sales-panel">
            <PanelHeading
              eyebrow="ORDER ACTIVITY"
              title="Sales activity"
              description="Compare activity across the week."
            />
            <div className="ec-chart-summary">
              <strong>{number(metrics.orders)} <small>orders</small></strong>
              <span className="ec-chart-caption">Selected period</span>
            </div>
            <BarChart values={metrics.salesSeries} labels={dashboard.salesLabels} />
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
              <StatusRow label="Pending" count={dashboard.pendingOrders} total={orderTotal} tone="orange" />
              <StatusRow label="Processing" count={dashboard.processingOrders} total={orderTotal} tone="blue" />
              <StatusRow label="Shipped" count={dashboard.shippedOrders} total={orderTotal} tone="purple" />
              <StatusRow label="Delivered" count={dashboard.deliveredOrders} total={orderTotal} tone="green" />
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
              <div><strong>{Number(dashboard.satisfaction).toFixed(1)}<small>/5</small></strong><span>Customer rating</span></div>
            </div>
          </article>

          <article className="ec-card ec-panel ec-fulfilment-panel">
            <PanelHeading eyebrow="BUSINESS HEALTH" title="Store health" description="A few indicators to keep an eye on." />
            <div className="ec-health-stat">
              <span>Average fulfilment time</span>
              <strong>{dashboard.fulfilment} <small>days</small></strong>
            </div>
            <div className="ec-health-stat">
              <span>Profit margin</span>
              <strong>{dashboard.profit}%</strong>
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
          <button className="ec-button ec-button-secondary" onClick={exportProducts}>↓ Export products</button>
        </div>

        <article className="ec-card ec-panel ec-products-panel">
          <div className="ec-table-wrap">
            <table className="ec-products-table">
              <thead>
                <tr><th>Product</th><th>SKU</th><th>Units sold</th><th>Revenue</th><th>Stock</th><th>Status</th><th /></tr>
              </thead>
              <tbody>
                {dashboard.products.map((product) => (
                  <tr key={product.sku} onClick={() => setSelectedProduct(selectedProduct?.sku === product.sku ? null : product)}>
                    <td><strong>{product.name}</strong></td>
                    <td className="ec-muted">{product.sku}</td>
                    <td>{number(product.sold)}</td>
                    <td><strong>{money(product.revenue)}</strong></td>
                    <td>{number(product.stock)}</td>
                    <td><span className={`ec-stock-status ${product.status === "In stock" ? "in-stock" : product.status === "Low stock" ? "low-stock" : "out-stock"}`}>{product.status}</span></td>
                    <td><button className="ec-row-action" aria-label={`View ${product.name}`}>↗</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {selectedProduct && (
            <div className="ec-product-detail">
              <div><strong>{selectedProduct.name}</strong><span>{selectedProduct.sku} · Product overview</span></div>
              <div><strong>{number(selectedProduct.sold)}</strong><span>Units sold</span></div>
              <div><strong>{money(selectedProduct.revenue)}</strong><span>Revenue</span></div>
              <button onClick={() => setSelectedProduct(null)}>Close</button>
            </div>
          )}
        </article>
      </section>

      <footer className="ec-dashboard-footer">
        <span><i /> {isPreview ? "Showing sample dashboard data" : "Connected dashboard data"}</span>
        <span>Last updated: {lastUpdated.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}</span>
      </footer>
    </main>
  );
}
