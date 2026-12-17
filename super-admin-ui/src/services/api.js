function parseError(payload, fallback) {
  if (payload?._server_messages) {
    try {
      const messages = JSON.parse(payload._server_messages)
      const first = messages?.[0]
      const parsed = typeof first === 'string' ? JSON.parse(first) : first
      if (parsed?.message) return parsed.message
    } catch {}
  }

  if (payload?.exception) {
    return String(payload.exception).split(':').slice(1).join(':').trim() || fallback
  }

  return fallback
}

async function request(method, methodPath, params = {}) {
  const headers = { Accept: 'application/json' }
  const options = {
    method,
    credentials: 'same-origin',
    cache: 'no-store',
    headers,
  }

  let url = `/api/method/netryx.super_admin_api.${methodPath}`

  if (method === 'GET') {
    const query = new URLSearchParams()
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== '') {
        query.append(key, String(value))
      }
    })
    if (query.size) url += `?${query.toString()}`
  } else {
    headers['Content-Type'] = 'application/json'
    const csrf = window.frappe?.csrf_token
    if (csrf && csrf !== 'None') {
      headers['X-Frappe-CSRF-Token'] = csrf
    }
    options.body = JSON.stringify(params)
  }

  const response = await fetch(url, options)
  const payload = await response.json().catch(() => null)

  if (response.status === 401) {
    window.location.href = `/login?redirect-to=${encodeURIComponent(location.pathname)}`
    throw new Error('Session expired. Redirecting to login.')
  }

  if (!response.ok) {
    throw new Error(parseError(payload, `Request failed (${response.status})`))
  }

  const result = payload?.message ?? payload

  if (result?.success === false) {
    throw new Error(result.message || 'Request failed.')
  }

  return result
}

export const apiGet = (methodPath, params = {}) =>
  request('GET', methodPath, params)

export const apiPost = (methodPath, params = {}) =>
  request('POST', methodPath, params)
