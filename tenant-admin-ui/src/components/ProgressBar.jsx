export function ProgressBar({ label, valueLabel, percent }) {
  const pct = Math.max(0, Math.min(100, Number(percent) || 0))
  const isHigh = pct >= 85

  return (
    <div className="nx-progress-wrap">
      <div className="nx-progress-head">
        <span>{label}</span>
        <strong>{valueLabel}</strong>
      </div>
      <div className="nx-progress-track">
        <div
          className={`nx-progress-fill${isHigh ? ' is-warn' : ''}`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  )
}
