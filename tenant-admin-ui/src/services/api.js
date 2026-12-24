let cachedBoot = null

export function getBootContext() {
  if (cachedBoot) return cachedBoot
  const el = document.getElementById('netryx-boot')
  if (!el) return null
  try {
    const parsed = JSON.parse(el.textContent || 'null')
    if (parsed && typeof parsed === 'object') {
      cachedBoot = parsed
      return cachedBoot
    }
  } catch {
    // Fallback to API fetch below if SSR boot context is absent
  }
  return null
}

function stripHtmlToText(value) {
  return String(value ?? '')
    .replace(/<[^>]*>/g, ' ')
    .replace(/&nbsp;/gi, ' ')
    .replace(/&amp;/gi, '&')
    .replace(/&lt;/gi, '<')
    .replace(/&gt;/gi, '>')
    .replace(/&quot;/gi, '"')
    .replace(/&#39;|&apos;/gi, "'")
    .replace(/<[^>]*>/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

function parseFrappeError(payload, fallback) {
  if (!payload) return fallback
  if (payload._server_messages) {
    try {
      const msgs = JSON.parse(payload._server_messages)
      if (Array.isArray(msgs) && msgs.length) {
        const first = typeof msgs[0] === 'string' ? JSON.parse(msgs[0]) : msgs[0]
        if (first && first.message) return stripHtmlToText(first.message) || fallback
      }
    } catch {
      // Ignore parse errors and fall back
    }
  }
  if (payload.exception) {
    const parts = String(payload.exception).split(':')
    if (parts.length > 1) return stripHtmlToText(parts.slice(1).join(':')) || fallback
  }
  return fallback
}

async function request(method, url, body = null) {
  const headers = { Accept: 'application/json' }
  const options = {
    method,
    credentials: 'same-origin',
    cache: 'no-store',
    headers,
  }

  if (method !== 'GET') {
    headers['Content-Type'] = 'application/json'
    const bootCsrf = getBootContext()?.csrf_token
    const csrf =
      (window.frappe && window.frappe.csrf_token && window.frappe.csrf_token !== 'None'
        ? window.frappe.csrf_token
        : '') || bootCsrf
    if (csrf) {
      headers['X-Frappe-CSRF-Token'] = csrf
    }
    options.body = JSON.stringify(body || {})
  }

  const response = await fetch(url, options)
  const text = await response.text()
  let payload = null
  if (text) {
    try {
      payload = JSON.parse(text)
    } catch {
      payload = null
    }
  }

  const isGuestSessionError =
    response.status === 401 ||
    (response.status === 403 &&
      (url.includes('get_session_context') ||
        payload?.exc_type === 'AuthenticationError' ||
        /login required|please log in/i.test(parseFrappeError(payload, ''))))

  if (isGuestSessionError && !window.location.pathname.startsWith('/login')) {
    const redirectTarget = `${window.location.pathname}${window.location.hash || ''}`
    window.location.href = `/login?redirect-to=${encodeURIComponent(redirectTarget)}`
    throw new Error('Session expired. Redirecting to login...')
  }

  if (response.status === 403) {
    const error = new Error(parseFrappeError(payload, 'You do not have permission to perform this action.'))
    error.status = 403
    error.code = 'PERMISSION_DENIED'
    error.isPermissionDenied = true
    error.payload = payload
    throw error
  }

  if (!response.ok) {
    const error = new Error(parseFrappeError(payload, `Request failed (${response.status})`))
    error.status = response.status
    error.payload = payload
    throw error
  }

  return payload && Object.prototype.hasOwnProperty.call(payload, 'message')
    ? payload.message
    : payload
}

export function apiGet(methodPath, params = {}) {
  const qs = new URLSearchParams()
  Object.entries(params || {}).forEach(([key, val]) => {
    if (val !== undefined && val !== null && val !== '') {
      qs.append(key, String(val))
    }
  })
  const query = qs.toString()
  const url = `/api/method/${methodPath}${query ? `?${query}` : ''}`
  return request('GET', url)
}

export function apiPost(methodPath, body = {}) {
  return request('POST', `/api/method/${methodPath}`, body)
}

export async function uploadBrandingAsset(kind, file) {
  const form = new FormData()
  form.append('kind', kind)
  form.append('file', file)

  const headers = { Accept: 'application/json' }
  const bootCsrf = getBootContext()?.csrf_token
  const csrf =
    (window.frappe && window.frappe.csrf_token && window.frappe.csrf_token !== 'None'
      ? window.frappe.csrf_token
      : '') || bootCsrf
  if (csrf) {
    headers['X-Frappe-CSRF-Token'] = csrf
  }

  const response = await fetch('/api/method/netryx.tenant_api.branding.upload_branding_asset', {
    method: 'POST',
    credentials: 'same-origin',
    headers,
    body: form,
  })

  const payload = await response.json().catch(() => null)
  if (response.status === 401) {
    window.location.href = '/login?redirect-to=/tenant'
    throw new Error('Session expired.')
  }
  if (response.status === 403) {
    const error = new Error(parseFrappeError(payload, 'You do not have permission to upload branding assets.'))
    error.status = 403
    error.code = 'PERMISSION_DENIED'
    error.isPermissionDenied = true
    error.payload = payload
    throw error
  }
  if (!response.ok) {
    throw new Error(parseFrappeError(payload, `Upload failed (${response.status})`))
  }
  return payload && Object.prototype.hasOwnProperty.call(payload, 'message')
    ? payload.message
    : payload
}

export async function logoutSession() {
  try {
    await apiPost('logout', {})
  } finally {
    window.location.href = '/login'
  }
}
