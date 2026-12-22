export function EmptyState({ title, description, action = null }) {
  return (
    <div className="nx-empty">
      <strong>{title}</strong>
      {description ? <p>{description}</p> : null}
      {action ? <div className="nx-empty-action">{action}</div> : null}
    </div>
  )
}
