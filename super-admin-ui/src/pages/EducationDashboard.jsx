import React, { useState } from "react";
import "./ECommerceDashboard.css";
import "./SectorOperations.css";
import "./EducationDashboard.css";

const SECTOR = "School / Education";

const modules = [
  ["Students", "♙", 1248, "Enrolled students", "orange"],
  ["Teachers", "♧", 64, "Teaching staff", "blue"],
  ["Classes", "▤", 36, "Active classes", "purple"],
  ["Attendance", "✓", 1173, "Students present today", "green"],
  ["Fees", "₹", "₹2,45,000", "Pending fees", "orange"],
  ["Exams", "▧", 12, "Upcoming exams", "blue"]
];

const samples = {
  "7 days": {
    collected: "₹84,500",
    attendance: "94%",
    present: [88, 92, 90, 96, 94, 98, 95],
    absent: [12, 8, 10, 4, 6, 2, 5]
  },
  "30 days": {
    collected: "₹4,82,000",
    attendance: "93%",
    present: [86, 90, 88, 94, 91, 95, 92, 96, 94, 97, 93],
    absent: [14, 10, 12, 6, 9, 5, 8, 4, 6, 3, 7]
  },
  "90 days": {
    collected: "₹13,75,000",
    attendance: "91%",
    present: [84, 88, 86, 90, 89, 92, 90, 94, 92, 95, 91],
    absent: [16, 12, 14, 10, 11, 8, 10, 6, 8, 5, 9]
  }
};

function StatusPanel({ title, eyebrow, rows, onOpen, button }) {
  const total = rows.reduce((sum, row) => sum + row[1], 0);
  return (
    <article className="ec-card ec-panel">
      <div className="ec-panel-heading">
        <div>
          <span className="ec-eyebrow">{eyebrow}</span>
          <h3>{title}</h3>
        </div>
      </div>
      <div className="ec-status-list">
        {rows.map(([label, count, tone]) => (
          <div className="ec-status-row" key={label}>
            <div className="ec-status-label">
              <span><i className={`ec-status-dot ${tone}`}/>{label}</span>
              <strong>{count}</strong>
            </div>
            <div className="ec-status-track">
              <span className={tone} style={{width: `${total ? count / total * 100 : 0}%`}}/>
            </div>
          </div>
        ))}
      </div>
      <button className="ec-button ec-button-secondary" onClick={onOpen}>
        {button} ↗
      </button>
    </article>
  );
}

export default function EducationDashboard({ onNavigate }) {
  const [period, setPeriod] = useState("30 days");
  const data = samples[period];
  const open = name => onNavigate?.(`sec:${SECTOR}:${name}`);
  const points = values => values.map((v, i) =>
    `${20 + i * 560 / (values.length - 1)},${180 - v * 1.5}`
  ).join(" ");

  return (
    <main className="ec-page sector-operations education-dashboard">
      <header className="ec-page-heading">
        <div>
          <div className="ec-breadcrumb">Workspace <span>/</span> {SECTOR}</div>
          <h1>Education overview<span>.</span></h1>
          <p>Manage students, teaching staff and academic operations.</p>
        </div>
        <div className="ec-header-actions">
          <span className="ec-preview-pill"><i/> Preview data</span>
        </div>
      </header>

      <section className="ec-hero ec-hero-orbit">
        <div className="ec-hero-content">
          <span className="ec-hero-eyebrow"><i/> NETRYX EDUCATION OVERVIEW</span>
          <h2>Academic excellence.<br/><em>Connected learning.</em></h2>
          <p>A connected view of academic performance and school operations.</p>
          <div className="ec-hero-tags">
            <span>✦ Academics</span>
            <span>✦ Attendance</span>
            <span>✦ Administration</span>
          </div>
        </div>

        <div className="ec-hero-visual">
          <div className="ec-hero-glow"/>
          <div className="ec-orbit ec-orbit-one"/>
          <div className="ec-orbit ec-orbit-two"/>
          <div className="ec-orbit ec-orbit-three"/>
          <div className="ec-hero-core">
            <span className="ec-core-symbol">N</span>
            <strong>NETRYX</strong>
            <small>EDUCATION</small>
          </div>
          <div className="ec-float-card ec-float-top">
            <span>Fees collected</span>
            <strong>{data.collected}</strong>
            <small>Selected period</small>
          </div>
          <div className="ec-float-card ec-float-bottom">
            <span>Attendance average</span>
            <strong>{data.attendance}</strong>
            <small>Selected period</small>
          </div>
        </div>

        <div className="ec-hero-bottom">
          <span>ACADEMIC PERFORMANCE</span>
          <span>Connected school operations <b>↗</b></span>
        </div>
      </section>

      <section className="ec-section">
        <div className="ec-section-heading">
          <div>
            <span className="ec-eyebrow">ACADEMIC MODULES</span>
            <h2>School management</h2>
            <p>Access your education modules.</p>
          </div>
        </div>
        <div className="ec-kpi-grid sector-module-grid">
          {modules.map(([name, icon, value, note, tone]) => (
            <button key={name} type="button"
              className={`ec-card ec-kpi ec-kpi-${tone} ec-clickable sector-module`}
              onClick={() => open(name)}>
              <div className="ec-kpi-top">
                <span className="ec-kpi-label">{name}</span>
                <span className="ec-kpi-icon">{icon}</span>
              </div>
              <div className="ec-kpi-value">{value}</div>
              <div className="ec-kpi-bottom">
                <span className="ec-muted">{note}</span><span>↗</span>
              </div>
            </button>
          ))}
        </div>
      </section>

      <section className="ec-section">
        <div className="ec-section-heading">
          <div>
            <span className="ec-eyebrow">ACADEMIC ANALYTICS</span>
            <h2>School performance</h2>
            <p>Track attendance and academic activity.</p>
          </div>
          <div className="ec-period-control">
            {Object.keys(samples).map(p => (
              <button key={p} className={period === p ? "active" : ""}
                onClick={() => setPeriod(p)}>{p}</button>
            ))}
          </div>
        </div>

        <div className="ec-analytics-grid sector-analytics">
          <article className="ec-card ec-panel">
            <div className="ec-panel-heading">
              <div>
                <span className="ec-eyebrow">ATTENDANCE</span>
                <h3>Attendance trend</h3>
                <p>Present and absent students (%) · {period}</p>
              </div>
            </div>
            <svg viewBox="0 0 600 210" width="100%" role="img"
              aria-label="Sample attendance and absence percentage trends">
              {[30, 80, 130, 180].map(y => (
                <line key={y} x1="20" x2="580" y1={y} y2={y}
                  stroke="currentColor" opacity=".12" strokeDasharray="4 5"/>
              ))}
              <polyline points={points(data.present)} fill="none"
                stroke="#f47721" strokeWidth="3.5" strokeLinejoin="round"/>
              <polyline points={points(data.absent)} fill="none"
                stroke="#6593e8" strokeWidth="3" strokeLinejoin="round"/>
            </svg>
            <div className="sector-legend">
              <span style={{color:"#f47721"}}>● Present</span>
              <span style={{color:"#6593e8"}}>● Absent</span>
            </div>
          </article>

          <StatusPanel title="Exam schedule" eyebrow="EXAM STATUS"
            rows={[["Upcoming", 12, "orange"], ["In progress", 3, "green"], ["Completed", 21, "purple"]]}
            onOpen={() => open("Exams")} button="View exams"/>
        </div>
      </section>

      <section className="ec-section">
        <div className="ec-section-heading">
          <div>
            <span className="ec-eyebrow">SCHOOL OPERATIONS</span>
            <h2>Academic status</h2>
          </div>
        </div>
        <div className="ec-analytics-grid">
          <StatusPanel title="Student enrollment" eyebrow="ENROLLMENT"
            rows={[["Active", 1248, "green"], ["Pending", 32, "orange"], ["Inactive", 18, "purple"]]}
            onOpen={() => open("Students")} button="View students"/>
          <StatusPanel title="Fee collection status" eyebrow="FEES"
            rows={[["Paid", 984, "green"], ["Pending", 216, "orange"], ["Overdue", 48, "purple"]]}
            onOpen={() => open("Fees")} button="View fees"/>
        </div>
      </section>

      <footer className="ec-dashboard-footer">
        <span><i/> Showing sample education data</span>
      </footer>
    </main>
  );
}
