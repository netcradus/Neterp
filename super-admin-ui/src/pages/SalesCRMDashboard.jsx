import React, { useState } from "react";
import "./ECommerceDashboard.css";
import "./SectorOperations.css";

const config = {
  "file": "SalesCRMDashboard",
  "sector": "Sales & CRM",
  "title": "Sales overview",
  "headline": "Build relationships.",
  "accent": "Grow your pipeline.",
  "description": "Track leads, opportunities, customers and sales performance.",
  "modules": [
    [
      "Leads",
      "◎",
      86,
      "New leads",
      "orange"
    ],
    [
      "Opportunities",
      "↗",
      24,
      "Open opportunities",
      "blue"
    ],
    [
      "Customers",
      "♙",
      142,
      "Customer records",
      "purple"
    ],
    [
      "Sales",
      "▥",
      38,
      "Completed sales",
      "green"
    ],
    [
      "Activities & Follow-ups",
      "◷",
      12,
      "Follow-ups due",
      "orange"
    ]
  ],
  "hero": [
    [
      "Pipeline value",
      "₹3,65,000",
      "Open pipeline"
    ],
    [
      "Sales revenue",
      "₹1,84,500",
      "Closed revenue"
    ]
  ],
  "analytics": "Sales performance",
  "series": [
    "Sales",
    "New leads"
  ],
  "status": [
    [
      "Lead pipeline",
      [
        [
          "Qualified",
          42
        ],
        [
          "Contacted",
          28
        ],
        [
          "New",
          16
        ]
      ]
    ],
    [
      "Opportunity status",
      [
        [
          "Open",
          24
        ],
        [
          "Won",
          18
        ],
        [
          "Lost",
          5
        ]
      ]
    ]
  ]
};

export default function SalesCRMDashboard({ onNavigate }) {
  const [period, setPeriod] = useState("30 days");
  const open = name => onNavigate?.(`sec:${config.sector}:${name}`);
  const values = period === "7 days" ? [18,32,26,42,35,55,68] :
    period === "90 days" ? [20,29,25,42,38,56,49,70,64,82,96] :
    [16,28,22,38,32,48,42,62,55,74,90];
  const points = factor => values.map((v,i) =>
    `${20+i*560/(values.length-1)},${180-v*factor}`
  ).join(" ");

  return (
    <main className="ec-page sector-operations">
      <header className="ec-page-heading">
        <div>
          <div className="ec-breadcrumb">Workspace <span>/</span> {config.sector}</div>
          <h1>{config.title}<span>.</span></h1>
          <p>{config.description}</p>
        </div>
        <div className="ec-header-actions">
          <span className="ec-preview-pill"><i /> Preview data</span>
        </div>
      </header>

      <section className="ec-hero ec-hero-orbit">
        <div className="ec-hero-content">
          <span className="ec-hero-eyebrow"><i /> NETRYX SECTOR OVERVIEW</span>
          <h2>{config.headline}<br/><em>{config.accent}</em></h2>
          <p>{config.description}</p>
          <div className="ec-hero-tags">
            {config.modules.slice(0,3).map(m => <span key={m[0]}>✦ {m[0]}</span>)}
          </div>
        </div>
        <div className="ec-hero-visual">
          <div className="ec-hero-glow"/>
          <div className="ec-orbit ec-orbit-one"/>
          <div className="ec-orbit ec-orbit-two"/>
          <div className="ec-orbit ec-orbit-three"/>
          <div className="ec-hero-core">
            <span className="ec-core-symbol">N</span>
            <strong>NETRYX</strong><small>OPERATIONS</small>
          </div>
          {config.hero.map((h,i) => (
            <div key={h[0]} className={`ec-float-card ${i ? "ec-float-bottom" : "ec-float-top"}`}>
              <span>{h[0]}</span><strong>{h[1]}</strong><small>{h[2]}</small>
            </div>
          ))}
        </div>
        <div className="ec-hero-bottom">
          <span>SECTOR PERFORMANCE</span><span>Connected operations <b>↗</b></span>
        </div>
      </section>

      <section className="ec-section">
        <div className="ec-section-heading">
          <div><span className="ec-eyebrow">WORKSPACE MODULES</span>
            <h2>Module overview</h2><p>Open a module to explore its workspace.</p></div>
        </div>
        <div className="ec-kpi-grid sector-module-grid">
          {config.modules.map(m => (
            <button key={m[0]} type="button"
              className={`ec-card ec-kpi ec-kpi-${m[4]} ec-clickable sector-module`}
              onClick={() => open(m[0])}>
              <div className="ec-kpi-top">
                <span className="ec-kpi-label">{m[0]}</span>
                <span className="ec-kpi-icon">{m[1]}</span>
              </div>
              <div className="ec-kpi-value">{m[2]}</div>
              <div className="ec-kpi-bottom"><span className="ec-muted">{m[3]}</span><span>↗</span></div>
            </button>
          ))}
        </div>
      </section>

      <section className="ec-section">
        <div className="ec-section-heading">
          <div><span className="ec-eyebrow">ANALYTICS</span>
            <h2>Performance insights</h2><p>Activity and operational status.</p></div>
          <div className="ec-period-control">
            {["7 days","30 days","90 days"].map(p => (
              <button key={p} className={period === p ? "active" : ""}
                onClick={() => setPeriod(p)}>{p}</button>
            ))}
          </div>
        </div>
        <div className="ec-analytics-grid sector-analytics">
          <article className="ec-card ec-panel">
            <div className="ec-panel-heading"><div>
              <span className="ec-eyebrow">ACTIVITY</span>
              <h3>{config.analytics}</h3><p>Sample trend for {period}.</p>
            </div></div>
            <svg viewBox="0 0 600 210" width="100%" role="img" aria-label={config.analytics}>
              {[30,80,130,180].map(y => <line key={y} x1="20" x2="580" y1={y} y2={y}
                stroke="currentColor" opacity=".12" strokeDasharray="4 5"/>)}
              <polyline points={points(1.5)} fill="none" stroke="#f47721" strokeWidth="3.5" strokeLinejoin="round"/>
              <polyline points={points(.9)} fill="none" stroke="#6593e8" strokeWidth="3" strokeLinejoin="round"/>
            </svg>
            <div className="sector-legend">
              <span style={{color:"#f47721"}}>● {config.series[0]}</span>
              <span style={{color:"#6593e8"}}>● {config.series[1]}</span>
            </div>
          </article>
          <article className="ec-card ec-panel">
            <div className="ec-panel-heading"><div>
              <span className="ec-eyebrow">STATUS BREAKDOWN</span>
              <h3>{config.status[0][0]}</h3><p>Current sample distribution.</p>
            </div></div>
            <div className="ec-status-list">
              {config.status[0][1].map(([label,count],i) => (
                <div className="ec-status-row" key={label}>
                  <div className="ec-status-label"><span><i className={`ec-status-dot ${["green","orange","purple"][i]}`}/>{label}</span><strong>{count}</strong></div>
                  <div className="ec-status-track"><span className={["green","orange","purple"][i]}
                    style={{width:`${count/config.status[0][1].reduce((a,b)=>a+b[1],0)*100}%`}}/></div>
                </div>
              ))}
            </div>
          </article>
        </div>
      </section>

      <section className="ec-section">
        <div className="ec-section-heading">
          <div><span className="ec-eyebrow">OPERATIONS</span><h2>Workflow status</h2></div>
        </div>
        <article className="ec-card ec-panel">
          <div className="ec-panel-heading"><div>
            <span className="ec-eyebrow">WORKFLOW</span><h3>{config.status[1][0]}</h3>
          </div></div>
          <div className="ec-status-list">
            {config.status[1][1].map(([label,count],i) => (
              <div className="ec-status-row" key={label}>
                <div className="ec-status-label"><span><i className={`ec-status-dot ${["green","orange","purple"][i]}`}/>{label}</span><strong>{count}</strong></div>
                <div className="ec-status-track"><span className={["green","orange","purple"][i]}
                  style={{width:`${count/config.status[1][1].reduce((a,b)=>a+b[1],0)*100}%`}}/></div>
              </div>
            ))}
          </div>
        </article>
      </section>
      <section className="ec-section">
        <div className="ec-section-heading">
          <div>
            <span className="ec-eyebrow">CUSTOMER ENGAGEMENT</span>
            <h2>Recent activities & follow-ups</h2>
            <p>Keep track of customer conversations and upcoming actions.</p>
          </div>
          <button type="button" className="ec-period-control"
            onClick={() => open("Activities & Follow-ups")}>
            View all activities ↗
          </button>
        </div>
        <article className="ec-card ec-panel">
          <div className="ec-status-list">
            {[
              ["Follow up with new lead", "Today", "Due"],
              ["Product discussion with customer", "Today", "Scheduled"],
              ["Opportunity review meeting", "Tomorrow", "Upcoming"],
              ["Call prospective customer", "Tomorrow", "Upcoming"]
            ].map(([activity, date, status]) => (
              <div className="ec-status-row" key={activity}>
                <div className="ec-status-label">
                  <span>{activity}</span>
                  <strong>{date} · {status}</strong>
                </div>
              </div>
            ))}
          </div>
        </article>
      </section>

      <footer className="ec-dashboard-footer"><span><i/> Showing sample sector data</span></footer>
    </main>
  );
}
