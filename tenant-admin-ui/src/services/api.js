let cachedBoot = null
let liveCsrfToken = ''

function isUsableToken(token) {
  return Boolean(
    token &&
      typeof token === 'string' &&
      token !== 'None' &&
      !token.includes('{{'),
  )
}

export function syncCsrfToken(token) {
  if (!isUsableToken(token)) return
  liveCsrfToken = token
  if (typeof window !== 'undefined') {
    window.frappe = window.frappe || {}
    window.frappe.csrf_token = token
  }
  if (cachedBoot && typeof cachedBoot === 'object') {
    cachedBoot.csrf_token = token
  }
}

function getCurrentCsrfToken() {
  if (isUsableToken(liveCsrfToken)) return liveCsrfToken
  if (typeof window !== 'undefined' && isUsableToken(window.frappe?.csrf_token)) {
    return window.frappe.csrf_token
  }
  const bootCsrf = getBootContext()?.csrf_token
  return isUsableToken(bootCsrf) ? bootCsrf : ''
}

export function getBootContext() {
  if (cachedBoot) return cachedBoot
  const el = document.getElementById('netryx-boot')
  if (!el) return null
  try {
    const parsed = JSON.parse(el.textContent || 'null')
    if (parsed && typeof parsed === 'object') {
      cachedBoot = parsed
      if (isUsableToken(parsed.csrf_token)) {
        syncCsrfToken(parsed.csrf_token)
      }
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

export function parseFrappeError(payload, fallback) {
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

export function isGuestSessionError(status, payload, url = '') {
  return (
    status === 401 ||
    (status === 403 &&
      (url.includes('get_session_context') ||
        payload?.exc_type === 'AuthenticationError' ||
        /login required|please log in|login to access/i.test(parseFrappeError(payload, ''))))
  )
}

async function refreshCsrfTokenForSameUser() {
  const previousUser = getBootContext()?.user || ''
  const res = await fetch('/api/method/netryx.tenant_api.auth.get_session_context', {
    method: 'GET',
    credentials: 'same-origin',
    cache: 'no-store',
    headers: { Accept: 'application/json' },
  })
  if (!res.ok) return { ok: false, changedUser: false }
  const payload = await res.json().catch(() => null)
  const ctx = payload && Object.prototype.hasOwnProperty.call(payload, 'message')
    ? payload.message
    : payload
  if (!ctx || !isUsableToken(ctx.csrf_token)) return { ok: false, changedUser: false }
  if (previousUser && ctx.user && ctx.user !== previousUser) {
    return { ok: false, changedUser: true }
  }
  syncCsrfToken(ctx.csrf_token)
  return { ok: true, changedUser: false }
}

async function request(method, url, body = null, _csrfRetried = false) {
  const headers = { Accept: 'application/json' }
  const options = {
    method,
    credentials: 'same-origin',
    cache: 'no-store',
    headers,
  }

  if (method !== 'GET') {
    headers['Content-Type'] = 'application/json'
    const csrf = getCurrentCsrfToken()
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

  if (isGuestSessionError(response.status, payload, url) && !window.location.pathname.startsWith('/login')) {
    const redirectTarget = `${window.location.pathname}${window.location.hash || ''}`
    window.location.href = `/login?redirect-to=${encodeURIComponent(redirectTarget)}`
    throw new Error('Session expired. Redirecting to login...')
  }

  if (
    response.status === 400 &&
    method !== 'GET' &&
    !_csrfRetried &&
    payload?.exc_type === 'CSRFTokenError'
  ) {
    const refreshed = await refreshCsrfTokenForSameUser()
    if (refreshed.changedUser) {
      throw new Error('Your session changed in another tab. Please refresh the page and try again.')
    }
    if (refreshed.ok) {
      return request(method, url, body, true)
    }
  }

  if (!response.ok) {
    const error = new Error(parseFrappeError(payload, `Request failed (${response.status})`))
    error.status = response.status
    error.payload = payload
    throw error
  }

  const data = payload && Object.prototype.hasOwnProperty.call(payload, 'message')
    ? payload.message
    : payload
  if (url.includes('get_session_context') && isUsableToken(data?.csrf_token)) {
    syncCsrfToken(data.csrf_token)
  }
  return data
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
  const csrf = getCurrentCsrfToken()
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
