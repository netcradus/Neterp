import { useEffect } from 'react'

export function Modal({ open, title, subtitle, onClose, children, wide = false }) {
  useEffect(() => {
    if (!open) return undefined
    const onKey = (e) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  if (!open) return null

  return (
    <div
      className="nx-modal-backdrop"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
      role="dialog"
      aria-modal="true"
    >
      <div className={`nx-modal${wide ? ' is-wide' : ''}`}>
        <div className="nx-modal-head">
          <div>
            <h2>{title}</h2>
            {subtitle ? <p className="nx-muted">{subtitle}</p> : null}
          </div>
          <button type="button" className="nx-icon-btn" onClick={onClose} aria-label="Close modal">
            ✕
          </button>
        </div>
        <div className="nx-modal-body">{children}</div>
      </div>
    </div>
  )
}
