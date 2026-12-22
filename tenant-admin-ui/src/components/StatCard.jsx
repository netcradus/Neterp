export function StatCard({ label, value, subtext, accent = false, icon = null }) {
  return (
    <div className={`nx-stat-card${accent ? ' is-accent' : ''}`}>
      <div className="nx-stat-top">
        <span className="nx-stat-label">{label}</span>
        {icon ? <span className="nx-stat-icon">{icon}</span> : null}
      </div>
      <div className="nx-stat-value">{value}</div>
      {subtext ? <div className="nx-stat-sub">{subtext}</div> : null}
    </div>
  )
}
