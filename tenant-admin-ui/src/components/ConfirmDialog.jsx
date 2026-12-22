import { useState } from 'react'
import { Modal } from './Modal'

/**
 * Confirmation dialog. When `commentLabel` is set a comment box is shown;
 * `commentRequired` blocks confirmation until it is filled in.
 */
export function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = 'Confirm',
  danger = false,
  commentLabel = '',
  commentRequired = false,
  children = null,
  onConfirm,
  onClose,
}) {
  const [comment, setComment] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const close = () => {
    if (busy) return
    setComment('')
    setError('')
    onClose()
  }

  const submit = async (e) => {
    e.preventDefault()
    if (commentRequired && !comment.trim()) {
      setError(`${commentLabel || 'A comment'} is required.`)
      return
    }
    setBusy(true)
    setError('')
    try {
      await onConfirm(comment.trim())
      setComment('')
      onClose()
    } catch (err) {
      setError(err?.message || 'The action could not be completed.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open={open} title={title} onClose={close}>
      <form className="nx-form" onSubmit={submit}>
        {message ? <p className="nx-muted">{message}</p> : null}
        {children}
        {commentLabel ? (
          <label className="nx-field">
            <span>
              {commentLabel}
              {commentRequired ? ' *' : ''}
            </span>
            <textarea
              rows={3}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              placeholder={commentRequired ? 'Required' : 'Optional'}
            />
          </label>
        ) : null}
        {error ? <div className="nx-form-error">{error}</div> : null}
        <div className="nx-modal-foot">
          <button type="button" className="nx-btn" onClick={close} disabled={busy}>
            Cancel
          </button>
          <button
            type="submit"
            className={`nx-btn ${danger ? 'nx-btn-danger-solid' : 'nx-btn-primary'}`}
            disabled={busy}
          >
            {busy ? 'Working…' : confirmLabel}
          </button>
        </div>
      </form>
    </Modal>
  )
}
