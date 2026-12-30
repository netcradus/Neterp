import React, { useState } from 'react'

const services = [
  { name: 'Application Server', detail: 'Web application service', status: 'Operational', value: 'Preview' },
  { name: 'Database', detail: 'Database connectivity', status: 'Operational', value: 'Preview' },
  { name: 'Background Workers', detail: 'Queued and scheduled jobs', status: 'Operational', value: 'Preview' },
  { name: 'Cache Service', detail: 'Application cache', status: 'Operational', value: 'Preview' },
  { name: 'Realtime Service', detail: 'Live updates and socket connections', status: 'Operational', value: 'Preview' },
  { name: 'File Storage', detail: 'File and attachment service', status: 'Operational', value: 'Preview' },
]

const events = [
  { title: 'System monitoring dashboard opened', detail: 'Preview event · No live event data connected', type: 'info' },
  { title: 'Service monitoring integration pending', detail: 'Connect monitoring APIs to display actual service events.', type: 'pending' },
  { title: 'Resource monitoring integration pending', detail: 'CPU, memory and disk metrics will appear here after integration.', type: 'pending' },
]

function Metric({ label, value, note }) {
  return (
    <div className="sh-metric">
      <span className="sh-metric-label">{label}</span>
      <strong>{value}</strong>
      <span className="sh-metric-note">{note}</span>
    </div>
  )
}

export default function SystemHealth() {
  const [selectedService, setSelectedService] = useState(null)

  return (
    <div className="sh-page">
      <div className="sh-header">
        <div>
          <div className="sh-eyebrow">SUPER ADMIN / MONITORING</div>
          <h1>System Health</h1>
          <p>Monitor platform services, infrastructure and system activity.</p>
        </div>
        <span className="sh-preview-badge">PREVIEW MODE</span>
      </div>

      <div className="sh-notice">
        <span className="sh-notice-icon">i</span>
        <div>
          <strong>Monitoring is not connected yet</strong>
          <p>This page currently shows interface previews. No live server checks or health measurements are being performed.</p>
        </div>
      </div>

      <div className="sh-section-heading">
        <div>
          <h2>Platform overview</h2>
          <p>Infrastructure monitoring summary</p>
        </div>
      </div>

      <div className="sh-metrics">
        <Metric label="Platform status" value="Preview" note="Live status not connected" />
        <Metric label="Services monitored" value="6" note="Preview service list" />
        <Metric label="Active incidents" value="—" note="Incident monitoring pending" />
        <Metric label="Last health check" value="—" note="No checks performed" />
      </div>

      <div className="sh-panel">
        <div className="sh-panel-header">
          <div>
            <h2>Service health</h2>
            <p>Platform components and their monitoring status</p>
          </div>
          <span className="sh-muted-tag">Sample layout</span>
        </div>

        <div className="sh-service-list">
          {services.map((service) => (
            <div className="sh-service" key={service.name}>
              <div className="sh-service-symbol">●</div>
              <div className="sh-service-info">
                <strong>{service.name}</strong>
                <span>{service.detail}</span>
              </div>
              <span className="sh-service-status">{service.status}</span>
              <button
                className="sh-detail-button"
                onClick={() => setSelectedService(selectedService === service.name ? null : service.name)}
              >
                {selectedService === service.name ? 'Close' : 'Details'}
              </button>
              {selectedService === service.name && (
                <div className="sh-service-detail">
                  <strong>{service.name}</strong>
                  <p>{service.detail}</p>
                  <span>Preview only — actual connectivity and response checks are not available yet.</span>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      <div className="sh-section-heading">
        <div>
          <h2>Resource monitoring</h2>
          <p>Infrastructure capacity and utilization</p>
        </div>
      </div>

      <div className="sh-resource-grid">
        {[
          ['CPU usage', '—', 'Live CPU metrics not connected'],
          ['Memory usage', '—', 'Live memory metrics not connected'],
          ['Disk usage', '—', 'Live disk metrics not connected'],
          ['Network activity', '—', 'Live network metrics not connected'],
        ].map(([label, value, note]) => (
          <div className="sh-resource-card" key={label}>
            <div className="sh-resource-top">
              <strong>{label}</strong>
              <span>PREVIEW</span>
            </div>
            <div className="sh-resource-value">{value}</div>
            <p>{note}</p>
            <div className="sh-resource-track"><span /></div>
          </div>
        ))}
      </div>

      <div className="sh-panel sh-events-panel">
        <div className="sh-panel-header">
          <div>
            <h2>System activity</h2>
            <p>Recent monitoring events and integration notices</p>
          </div>
          <span className="sh-muted-tag">Preview events</span>
        </div>
        <div className="sh-event-list">
          {events.map((event, index) => (
            <div className="sh-event" key={index}>
              <span className={`sh-event-dot ${event.type}`} />
              <div>
                <strong>{event.title}</strong>
                <p>{event.detail}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
