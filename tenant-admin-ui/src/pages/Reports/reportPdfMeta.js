import { isGuestSessionError, parseFrappeError } from '../../services/api.js'

export const PDF_SUPPORTED_REPORTS = new Set([
  'stock_balances',
  'low_stock_items',
  'stock_ledger',
  'workflow_approvals',
  'user_directory',
  'app_usage',
  'subscription_storage',
])

const SAFE_PDF_FILENAME_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.pdf$/i

/**
 * Derive PDF button label, tooltip, and fallback download filename from existing
 * CSV/report completeness metadata without altering CSV behavior.
 */
export function resolveReportPdfMeta(reportType, exportMeta, page = 0) {
  const safeType = PDF_SUPPORTED_REPORTS.has(reportType) ? reportType : 'report'
  const isPartial = Boolean(exportMeta?.isPartial)
  const supportsPartial = Boolean(exportMeta?.supportsPartialExport)
  const safePage = Number.isInteger(page) && page >= 0 ? page : 0

  return {
    supported: PDF_SUPPORTED_REPORTS.has(reportType),
    isPartial,
    label: isPartial ? 'Export Page PDF' : 'Export PDF',
    title: supportsPartial
      ? isPartial
        ? 'Exports only the currently displayed page as PDF'
        : 'Exports the complete filtered result as PDF'
      : 'Exports the report as PDF',
    filename: isPartial
      ? `netryx-${safeType}-page-${safePage + 1}.pdf`
      : `netryx-${safeType}.pdf`,
  }
}

/**
 * Build the authorized GET URL for server-side PDF generation using only active filters.
 */
export function buildReportPdfUrl(params = {}) {
  const qs = new URLSearchParams()
  Object.entries(params || {}).forEach(([key, val]) => {
    if (val !== undefined && val !== null && val !== '') {
      qs.append(key, String(val))
    }
  })
  const query = qs.toString()
  return `/api/method/netryx.tenant_api.reports.export_report_pdf${query ? `?${query}` : ''}`
}

export function isPdfContentType(contentType) {
  if (typeof contentType !== 'string') return false
  const mediaType = contentType.split(';')[0].trim().toLowerCase()
  return mediaType === 'application/pdf'
}

export function parseSafePdfFilename(contentDisposition, fallbackFilename = 'netryx-report.pdf') {
  if (typeof contentDisposition !== 'string' || !contentDisposition.trim()) {
    return fallbackFilename
  }
  let candidate = ''
  const extMatch = contentDisposition.match(/filename\*\s*=\s*(?:UTF-8''|utf-8'')([^;]+)/i)
  if (extMatch && extMatch[1]) {
    try {
      candidate = decodeURIComponent(extMatch[1].trim().replace(/^"(.*)"$/, '$1'))
    } catch {
      candidate = ''
    }
  }
  if (!candidate) {
    const basicMatch = contentDisposition.match(/filename\s*=\s*(?:"([^"]*)"|([^;\s]+))/i)
    candidate = (basicMatch?.[1] ?? basicMatch?.[2] ?? '').trim()
  }
  if (!candidate || candidate.includes('/') || candidate.includes('\\') || candidate.includes('..')) {
    return fallbackFilename
  }
  const cleaned = candidate.replace(/[\r\n\0]/g, '').trim()
  if (!SAFE_PDF_FILENAME_RE.test(cleaned)) {
    return fallbackFilename
  }
  return cleaned
}

async function readJsonPayloadSafely(response) {
  try {
    const text = await response.text()
    if (!text) return null
    const parsed = JSON.parse(text)
    return parsed && typeof parsed === 'object' ? parsed : null
  } catch {
    return null
  }
}

/**
 * Validate a fetch() response for PDF export before allowing a browser download.
 * Never returns a blob for non-PDF, error, or guest/session-expiry responses.
 */
export async function validatePdfResponse(
  response,
  { url = '', fallbackFilename = 'netryx-report.pdf' } = {},
) {
  const status = Number(response?.status || 0)
  const contentType = response?.headers?.get?.('content-type') || ''

  if (status === 401) {
    return { action: 'redirect_login' }
  }

  if (!response?.ok) {
    const payload = await readJsonPayloadSafely(response)
    if (isGuestSessionError(status, payload, url)) {
      return { action: 'redirect_login' }
    }
    throw new Error(parseFrappeError(payload, `PDF export failed (${status || 'unknown'})`))
  }

  if (!isPdfContentType(contentType)) {
    const payload = await readJsonPayloadSafely(response)
    if (payload) {
      throw new Error(parseFrappeError(payload, 'Server did not return a valid PDF document.'))
    }
    throw new Error('Server did not return a valid PDF document.')
  }

  const blob = await response.blob()
  if (!blob || blob.size === 0) {
    throw new Error('Server returned an empty PDF document.')
  }

  const filename = parseSafePdfFilename(
    response.headers?.get?.('content-disposition'),
    fallbackFilename,
  )
  return { action: 'download', blob, filename }
}

export function scheduleObjectUrlRevoke(
  url,
  revokeFn = (u) => URL.revokeObjectURL(u),
  delayMs = 1000,
) {
  if (!url || typeof revokeFn !== 'function') return null
  return setTimeout(() => {
    try {
      revokeFn(url)
    } catch {
      // Ignore revoke errors after download handoff
    }
  }, delayMs)
}
