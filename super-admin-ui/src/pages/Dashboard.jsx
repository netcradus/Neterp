import React, { useEffect, useState } from "react";
import "./SuperAdminDashboard.css";
import "./SuperAdminDashboardLayout.css";

const routes = {
  tenants: "sa:Tenants",
  billing: "sa:Billing",
  plans: "sa:Plans",
  storage: "sa:Usage and storage",
  support: "sa:Support requests",
  announcements: "sa:Announcements"
};

const num = value => Number(value) || 0;
const fmt = value => num(value).toLocaleString("en-IN");

async function api(method, args = {}) {
  const qs = new URLSearchParams(args);
  const response = await fetch(
    `/api/method/${method}${qs.size ? `?${qs}` : ""}`,
    { credentials: "same-origin" }
  );

  if (!response.ok) throw new Error("Request failed");

  const json = await response.json();
  if (json.exc) throw new Error("Request failed");
  return json.message;
}

async function getTenants() {
  const rows = [];

  for (let start = 0; ; start += 100) {
    const result = await api("netryx.super_admin_api.list_tenants", {
      limit_start: start,
      limit_page_length: 100
    });

    const page = Array.isArray(result) ? result : result?.data;
    if (!Array.isArray(page)) throw new Error("Invalid tenant response");

    rows.push(...page);
    if (page.length < 100) return rows;
  }
}

function Icon({ name, size = 22 }) {
  const paths = {
    grid: <><rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/></>,
    building: <><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M9 21v-5h6v5M8 7h2m4 0h2M8 11h2m4 0h2"/></>,
    users: <><circle cx="9" cy="8" r="4"/><path d="M2 21v-2a7 7 0 0 1 14 0v2M16 4a4 4 0 0 1 0 8m2 3a6 6 0 0 1 4 6"/></>,
    revenue: <><rect x="2" y="5" width="20" height="14" rx="3"/><circle cx="12" cy="12" r="3"/><path d="M5 12h1m12 0h1"/></>,
    storage: <><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/></>,
    arrow: <><path d="M5 12h14m-6-6 6 6-6 6"/></>,
    refresh: <><path d="M20 7v5h-5M4 17v-5h5"/><path d="M5 9a8 8 0 0 1 14-3l1 6M4 12l1 6a8 8 0 0 0 14-3"/></>,
    alert: <><path d="M12 3 2 21h20L12 3Z"/><path d="M12 9v5m0 3v1"/></>,
    layers: <><path d="m12 2 10 6-10 6L2 8l10-6ZM2 12l10 6 10-6M2 16l10 6 10-6"/></>
  };

  return (
    <svg width={size} height={size} viewBox="0 0 24 24"
      fill="none" stroke="currentColor" strokeWidth="1.7"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {paths[name] || paths.grid}
    </svg>
  );
}

function Metric({ label, value, note, icon, onClick }) {
  return (
    <button type="button" className="sax-metric" onClick={onClick}>
      <div className="sax-metric-head">
        <span>{label}</span>
        <span className="sax-icon"><Icon name={icon}/></span>
      </div>
      <strong>{value}</strong>
      <div className="sax-metric-foot">
        <small>{note}</small>
        <Icon name="arrow" size={16}/>
      </div>
    </button>
  );
}

function Panel({ title, subtitle, icon, action, onClick, children, wide }) {
  return (
    <section className={`sax-panel ${wide ? "sax-wide" : ""}`}>
      <div className="sax-panel-head">
        <div className="sax-panel-title">
          <span className="sax-panel-icon"><Icon name={icon} size={20}/></span>
          <div>
            <h2>{title}</h2>
            <p>{subtitle}</p>
          </div>
        </div>
        {action && (
          <button type="button" className="sax-action" onClick={onClick}>
            {action} <Icon name="arrow" size={15}/>
          </button>
        )}
      </div>
      {children}
    </section>
  );
}

export default function Dashboard({ onNavigate }) {
  const [data, setData] = useState({});
  const [loading, setLoading] = useState(true);
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);

    const jobs = [
      ["tenants", getTenants()],
      ["usage", api("netryx.usage_api.get_usage_overview")],
      ["billing", api("netryx.billing_api.get_billing_overview")],
      ["support", api("netryx.super_admin_api.list_support_requests")]
    ];

    Promise.all(jobs.map(async ([key, promise]) => {
      try {
        return [key, await promise];
      } catch {
        return [key, null];
      }
    })).then(entries => {
      if (!cancelled) {
        setData(Object.fromEntries(entries));
        setLoading(false);
      }
    });

    return () => { cancelled = true; };
  }, [refresh]);

  const go = key => () => onNavigate?.(routes[key]);
  const { tenants, usage, billing, support } = data;

  const active = tenants?.filter(t => t.status === "Active").length;
  const pending = tenants?.filter(t => t.status === "Pending").length;

  const today = new Date();
  today.setHours(0, 0, 0, 0);

  const expiryLimit = new Date(today);
  expiryLimit.setDate(expiryLimit.getDate() + 30);

  const expiringSoon = tenants?.filter(t => {
    if (t.status !== "Active" || !t.expiry_date) return false;

    const expiry = new Date(`${t.expiry_date}T00:00:00`);
    return !Number.isNaN(expiry.getTime()) &&
      expiry >= today && expiry <= expiryLimit;
  }).length;

  const open = Array.isArray(support)
    ? support.filter(r => ["Open", "In Progress"].includes(r.status)).length
    : null;

  const invoices = Array.isArray(billing?.invoices)
    ? billing.invoices
    : null;

  const totals = {};
  invoices?.forEach(invoice => {
    const currency = invoice.currency || "INR";
    totals[currency] = (totals[currency] || 0) + num(invoice.grand_total);
  });

  const currencies = Object.keys(totals);
  let revenue = "—";

  if (invoices && !currencies.length) {
    revenue = "0";
  } else if (currencies.length === 1) {
    try {
      revenue = new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: currencies[0],
        maximumFractionDigits: 0
      }).format(totals[currencies[0]]);
    } catch {
      revenue = `${currencies[0]} ${fmt(totals[currencies[0]])}`;
    }
  } else if (currencies.length > 1) {
    revenue = `${currencies.length} currencies`;
  }

  const used = num(usage?.tenant_storage_used_gb);
  const capacity = num(usage?.max_storage_gb);
  const percent = capacity > 0 ? Math.round(used / capacity * 100) : 0;

  const plans = {};
  tenants?.forEach(tenant => {
    const plan = tenant.plan || "Unassigned";
    plans[plan] = (plans[plan] || 0) + 1;
  });

  const colors = [
    "#f47721", "#eab04b", "#8b82df",
    "#4ba6ae", "#8b9cb5", "#c56a81"
  ];

  let angle = 0;
  const segments = Object.entries(plans).map(([plan, count], index) => {
    const start = angle;
    angle += count / (tenants?.length || 1) * 360;
    return `${colors[index % colors.length]} ${start}deg ${angle}deg`;
  });

  const unavailable = [tenants, usage, billing, support].some(
    value => value === null
  );

  return (
    <main className="sax-dashboard">
      <section className="sax-hero">
        <div className="sax-hero-copy">
          <div className="sax-eyebrow">
            <span/> NETRYX CONTROL CENTER
          </div>

          <h1>
            One platform.<br/>
            <span>Complete control.</span>
          </h1>

          <p>
            Everything happening across Netryx, from tenant management
            to platform performance, in one clear view.
          </p>

          <button
            type="button"
            className="sax-hero-button"
            disabled={loading}
            onClick={() => setRefresh(value => value + 1)}
          >
            <Icon name="refresh" size={16}/>
            {loading ? "Refreshing…" : "Refresh overview"}
          </button>

          <div className="sax-hero-tags">
            <span>✦ Tenant management</span>
            <span>✦ Platform insights</span>
            <span>✦ Central operations</span>
          </div>
        </div>

        <div className="sax-hero-art" aria-label="Live platform overview">
          <div className="sax-orbit sax-orbit-one"/>
          <div className="sax-orbit sax-orbit-two"/>
          <div className="sax-orbit sax-orbit-three"/>

          <div className="sax-core">
            <span className="sax-netryx-logo">
              <b>N</b>
              <strong>NETRYX</strong>
              <small>CONTROL</small>
            </span>
          </div>

          <div className="sax-rotating-ring">
            <button
              type="button"
              className="sax-rotating-tile sax-tile-tenants"
              title="Open Tenants"
              onClick={go("tenants")}
            >
              <Icon name="building" size={21}/>
              <span className="sax-live-info">
                <small>Active tenants</small>
                <strong>{active == null ? "Unavailable" : fmt(active)}</strong>
              </span>
            </button>

            <button
              type="button"
              className="sax-rotating-tile sax-tile-users"
              title="Open Usage and Storage"
              onClick={go("storage")}
            >
              <Icon name="users" size={21}/>
              <span className="sax-live-info">
                <small>Active users</small>
                <strong>
                  {usage?.active_users == null
                    ? "Unavailable"
                    : fmt(usage.active_users)}
                </strong>
              </span>
            </button>

            <button
              type="button"
              className="sax-rotating-tile sax-tile-billing"
              title="Open Billing"
              onClick={go("billing")}
            >
              <Icon name="revenue" size={21}/>
              <span className="sax-live-info">
                <small>Billing</small>
                <strong>{revenue === "—" ? "Unavailable" : revenue}</strong>
              </span>
            </button>
          </div>
        </div>
      </section>

      {unavailable && (
        <div className="sax-warning">
          Some dashboard data could not be loaded. Use Refresh overview to try again.
        </div>
      )}

      <div className="sax-metrics">
        <Metric
          label="Pending approvals"
          value={pending == null ? "—" : fmt(pending)}
          note="Tenants awaiting activation"
          icon="alert"
          onClick={go("tenants")}
        />

        <Metric
          label="Subscriptions expiring soon"
          value={expiringSoon == null ? "—" : fmt(expiringSoon)}
          note="Active tenants · next 30 days"
          icon="alert"
          onClick={go("tenants")}
        />

        <Metric
          label="Open support requests"
          value={open == null ? "—" : fmt(open)}
          note="Open or in progress"
          icon="users"
          onClick={go("support")}
        />

        <Metric
          label="Announcements"
          value="Manage"
          note="Platform updates and notices"
          icon="alert"
          onClick={go("announcements")}
        />
      </div>

      <div className="sax-grid">
        <Panel
          title="Subscription mix"
          subtitle="Tenant distribution by plan"
          icon="layers"
          action="Plans"
          onClick={go("plans")}
        >
          <div className="sax-distribution">
            <div
              className="sax-donut"
              style={{
                background: segments.length
                  ? `conic-gradient(${segments.join(",")})`
                  : "var(--sax-track)"
              }}
            >
              <div>
                <strong>{Object.keys(plans).length}</strong>
                <small>Plan types</small>
              </div>
            </div>

            <div className="sax-legend">
              {Object.entries(plans).map(([plan, count], index) => (
                <div key={plan}>
                  <i style={{ background: colors[index % colors.length] }}/>
                  <span>{plan}</span>
                  <b>{count}</b>
                </div>
              ))}

              {!Object.keys(plans).length && (
                <small>
                  {tenants ? "No plans assigned" : "Unavailable"}
                </small>
              )}
            </div>
          </div>
        </Panel>

        <Panel
          title="Capacity overview"
          subtitle="Platform storage allocation"
          icon="storage"
          action="Usage"
          onClick={go("storage")}
        >
          <div className="sax-capacity">
            <div className="sax-capacity-top">
              <strong>{usage && capacity ? `${percent}%` : "—"}</strong>
              <span>Capacity used</span>
            </div>

            <div className="sax-progress">
              <div
                style={{
                  width: `${Math.min(100, Math.max(0, percent))}%`
                }}
              />
            </div>

            <div className="sax-capacity-foot">
              <span>Used</span>
              <b>{usage ? `${used.toFixed(1)} GB` : "—"}</b>
            </div>

            <div className="sax-capacity-foot">
              <span>Available</span>
              <b>
                {usage && capacity
                  ? `${Math.max(0, capacity - used).toFixed(1)} GB`
                  : "—"}
              </b>
            </div>
          </div>
        </Panel>

        <Panel
          title="Recent tenants"
          subtitle="Latest business registrations"
          icon="building"
          action="View all"
          onClick={go("tenants")}
          wide
        >
          <div className="sax-table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Business</th>
                  <th>Plan</th>
                  <th>Status</th>
                  <th>Expiry</th>
                </tr>
              </thead>

              <tbody>
                {tenants?.slice(0, 5).map(tenant => (
                  <tr key={tenant.name}>
                    <td>
                      <strong>{tenant.tenant_name || tenant.name}</strong>
                    </td>
                    <td>{tenant.plan || "—"}</td>
                    <td>
                      <span className={`sax-status ${String(tenant.status).toLowerCase()}`}>
                        {tenant.status || "—"}
                      </span>
                    </td>
                    <td>{tenant.expiry_date || "—"}</td>
                  </tr>
                ))}

                {(!tenants || !tenants.length) && (
                  <tr>
                    <td colSpan="4">
                      {tenants ? "No tenants yet." : "Tenant data unavailable."}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Panel>
      </div>
    </main>
  );
}
