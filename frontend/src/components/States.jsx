export function Loading({ what = 'data' }) {
  return (
    <div className="loading" role="status">
      Loading {what}…
    </div>
  )
}

export function ErrorState({ error }) {
  return (
    <div className="error panel" role="alert">
      <h2>Couldn't load this page</h2>
      <p>{error?.message || 'The request failed.'}</p>
    </div>
  )
}

export function Empty({ title, children }) {
  return (
    <div className="empty panel">
      <h2>{title}</h2>
      <p>{children}</p>
    </div>
  )
}

export function Pager({ total, offset, limit, onChange }) {
  if (!total || total <= limit) return null
  const end = Math.min(offset + limit, total)
  return (
    <nav className="pager" aria-label="Pages">
      <span>
        {offset + 1}–{end} of {total.toLocaleString()}
      </span>
      <div>
        <button className="btn" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - limit))}>
          Previous
        </button>
        <button className="btn" disabled={end >= total} onClick={() => onChange(offset + limit)}>
          Next
        </button>
      </div>
    </nav>
  )
}
