// All requests go to relative /api URLs (proxied to FastAPI in dev, same origin in prod).

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

export async function apiGet(path, params = {}) {
  const qs = new URLSearchParams(
    Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ''),
  ).toString()
  let res
  try {
    res = await fetch(`/api${path}${qs ? `?${qs}` : ''}`)
  } catch {
    throw new ApiError('The API is not reachable. Start the backend on port 8000.', 0)
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') detail = body.detail
    } catch {
      /* not JSON */
    }
    throw new ApiError(detail, res.status)
  }
  return res.json()
}
