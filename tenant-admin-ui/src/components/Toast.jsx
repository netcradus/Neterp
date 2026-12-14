export function Toast({ toast, onDismiss }) {
  if (!toast) return null
  return (
    <div className={`nx-toast nx-toast-${toast.type || 'info'}`} role="status">
      <span>{toast.message}</span>
      <button type="button" className="nx-toast-close" onClick={onDismiss} aria-label="Dismiss">
        ✕
      </button>
    </div>
  )
}
