export function Pagination({ page, pageLength, total, onChange }) {
  const pages = Math.max(1, Math.ceil((Number(total) || 0) / (pageLength || 1)))
  if (!total) return null
  const from = (page - 1) * pageLength + 1
  const to = Math.min(total, page * pageLength)
  return (
    <div className="nx-pagination">
      <span className="nx-muted">
        {from}–{to} of {total}
      </span>
      <div className="nx-row-actions">
        <button
          type="button"
          className="nx-btn nx-btn-sm"
          disabled={page <= 1}
          onClick={() => onChange(page - 1)}
        >
          Previous
        </button>
        <span className="nx-pagination-page">
          Page {page} of {pages}
        </span>
        <button
          type="button"
          className="nx-btn nx-btn-sm"
          disabled={page >= pages}
          onClick={() => onChange(page + 1)}
        >
          Next
        </button>
      </div>
    </div>
  )
}
