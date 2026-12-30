import assert from 'node:assert/strict'
import test from 'node:test'
import { resolveReportExportMeta } from './reportCsvMeta.js'
import {
  PDF_SUPPORTED_REPORTS,
  buildReportPdfUrl,
  isPdfContentType,
  parseSafePdfFilename,
  resolveReportPdfMeta,
  scheduleObjectUrlRevoke,
  validatePdfResponse,
} from './reportPdfMeta.js'

const ALL_REPORTS = [
  'stock_balances',
  'low_stock_items',
  'stock_ledger',
  'workflow_approvals',
  'user_directory',
  'app_usage',
  'subscription_storage',
]

test('all 7 report types are supported for PDF export', () => {
  for (const rt of ALL_REPORTS) {
    assert.equal(PDF_SUPPORTED_REPORTS.has(rt), true, `${rt} should support PDF export`)
    const csvMeta = resolveReportExportMeta(rt, { csv_scope: 'complete', csv_is_complete: true, is_truncated: false })
    const pdfMeta = resolveReportPdfMeta(rt, csvMeta)
    assert.equal(pdfMeta.supported, true)
    assert.equal(pdfMeta.label, 'Export PDF')
    assert.equal(pdfMeta.filename, `netryx-${rt}.pdf`)
    assert.equal(pdfMeta.isPartial, false)
  }
})

test('partial workflow_approvals and inventory reports produce Export Page PDF metadata', () => {
  const wfCsv = resolveReportExportMeta('workflow_approvals', {
    csv_scope: 'page',
    csv_is_complete: false,
    is_truncated: true,
    pagination: { offset: 0, limit: 200, returned: 200, has_more: true, truncated: true, is_complete: false },
  })
  const wfPdf = resolveReportPdfMeta('workflow_approvals', wfCsv, 0)
  assert.equal(wfPdf.isPartial, true)
  assert.equal(wfPdf.label, 'Export Page PDF')
  assert.equal(wfPdf.filename, 'netryx-workflow_approvals-page-1.pdf')
  assert.match(wfPdf.title, /currently displayed page/i)

  const invCsv = resolveReportExportMeta(
    'stock_balances',
    {
      csv_scope: 'page',
      csv_is_complete: false,
      is_truncated: false,
      pagination: { offset: 50, limit: 50, has_more: true, truncated: false },
    },
    1,
  )
  const invPdf = resolveReportPdfMeta('stock_balances', invCsv, 1)
  assert.equal(invPdf.isPartial, true)
  assert.equal(invPdf.label, 'Export Page PDF')
  assert.equal(invPdf.filename, 'netryx-stock_balances-page-2.pdf')
})

test('malformed metadata and unknown report types degrade safely', () => {
  const pdfMeta = resolveReportPdfMeta('bad/report', null, -3)
  assert.equal(pdfMeta.supported, false)
  assert.equal(pdfMeta.isPartial, false)
  assert.equal(pdfMeta.label, 'Export PDF')
  assert.equal(pdfMeta.filename, 'netryx-report.pdf')
})

test('buildReportPdfUrl omits empty filters and preserves active parameters', () => {
  const url = buildReportPdfUrl({
    report_type: 'stock_ledger',
    from_date: '2026-12-01',
    to_date: '2026-12-29',
    status: '',
    warehouse: 'DEMO-MAIN',
    item: null,
    search: undefined,
    limit: 50,
    offset: 50,
  })
  assert.ok(url.startsWith('/api/method/netryx.tenant_api.reports.export_report_pdf?'))
  assert.match(url, /report_type=stock_ledger/)
  assert.match(url, /from_date=2026-12-01/)
  assert.match(url, /to_date=2026-12-29/)
  assert.match(url, /warehouse=DEMO-MAIN/)
  assert.match(url, /limit=50/)
  assert.match(url, /offset=50/)
  assert.doesNotMatch(url, /status=/)
  assert.doesNotMatch(url, /item=/)
  assert.doesNotMatch(url, /search=/)
})

test('CSV metadata behavior remains completely unchanged', () => {
  const csvMeta = resolveReportExportMeta('workflow_approvals', {
    csv_scope: 'page',
    csv_is_complete: false,
    is_truncated: true,
    rows: [{}],
    pagination: { returned: 1, has_more: true, truncated: true, offset: 0 },
  })
  assert.equal(csvMeta.exportLabel, 'Export Page CSV')
  assert.equal(csvMeta.filename, 'netryx-workflow_approvals-page-1.csv')
  assert.ok(csvMeta.warningText)
})

function fakeResponse({ status = 200, contentType = 'application/pdf', contentDisposition = '', body = '%PDF-1.7 test' } = {}) {
  const headers = new Map()
  if (contentType !== undefined && contentType !== null) headers.set('content-type', contentType)
  if (contentDisposition) headers.set('content-disposition', contentDisposition)
  return {
    status,
    ok: status >= 200 && status < 300,
    headers: { get: (k) => headers.get(String(k).toLowerCase()) ?? null },
    text: async () => String(body),
    blob: async () => new Blob([body], { type: contentType || 'application/octet-stream' }),
  }
}

test('validatePdfResponse accepts valid application/pdf and prefers safe Content-Disposition filename', async () => {
  assert.equal(isPdfContentType('application/pdf'), true)
  assert.equal(isPdfContentType('application/pdf; charset=binary'), true)
  assert.equal(isPdfContentType('APPLICATION/PDF'), true)

  const res = await validatePdfResponse(
    fakeResponse({
      status: 200,
      contentType: 'application/pdf; charset=binary',
      contentDisposition: 'inline; filename="netryx-workflow_approvals-page-1.pdf"',
      body: '%PDF-1.7 valid',
    }),
    { fallbackFilename: 'netryx-workflow_approvals.pdf' },
  )
  assert.equal(res.action, 'download')
  assert.equal(res.filename, 'netryx-workflow_approvals-page-1.pdf')
  assert.ok(res.blob.size > 0)
})

test('validatePdfResponse rejects HTTP 200 HTML login and JSON error responses', async () => {
  await assert.rejects(
    () =>
      validatePdfResponse(
        fakeResponse({
          status: 200,
          contentType: 'text/html; charset=utf-8',
          body: '<html><body>Login</body></html>',
        }),
        { fallbackFilename: 'netryx-stock_balances.pdf' },
      ),
    /did not return a valid PDF/i,
  )

  await assert.rejects(
    () =>
      validatePdfResponse(
        fakeResponse({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            exc_type: 'ValidationError',
            exception: 'frappe.exceptions.ValidationError: Invalid date range',
          }),
        }),
        { fallbackFilename: 'netryx-stock_balances.pdf' },
      ),
    /Invalid date range/,
  )
})

test('validatePdfResponse handles missing or malformed Content-Type and empty PDF', async () => {
  for (const ct of [null, '', 'not-a-mime', 'text/plain', 'application/pdf-fake']) {
    assert.equal(isPdfContentType(ct), false)
    await assert.rejects(
      () =>
        validatePdfResponse(
          fakeResponse({ status: 200, contentType: ct, body: 'junk' }),
          { fallbackFilename: 'netryx-user_directory.pdf' },
        ),
      /did not return a valid PDF/i,
    )
  }
  await assert.rejects(
    () =>
      validatePdfResponse(
        fakeResponse({ status: 200, contentType: 'application/pdf', body: '' }),
        { fallbackFilename: 'netryx-user_directory.pdf' },
      ),
    /empty PDF/i,
  )
})

test('validatePdfResponse handles HTTP 401 and guest 403 session expiry vs non-session 403 and 500', async () => {
  const r401 = await validatePdfResponse(
    fakeResponse({ status: 401, contentType: 'application/json', body: '{}' }),
    { url: '/api/method/netryx.tenant_api.reports.export_report_pdf' },
  )
  assert.deepEqual(r401, { action: 'redirect_login' })

  const r403Guest = await validatePdfResponse(
    fakeResponse({
      status: 403,
      contentType: 'application/json',
      body: JSON.stringify({
        exc_type: 'PermissionError',
        exception: 'frappe.exceptions.PermissionError: <p>You are not permitted to access this resource. Login to access</p>',
      }),
    }),
    { url: '/api/method/netryx.tenant_api.reports.export_report_pdf' },
  )
  assert.deepEqual(r403Guest, { action: 'redirect_login' })

  await assert.rejects(
    () =>
      validatePdfResponse(
        fakeResponse({
          status: 403,
          contentType: 'application/json',
          body: JSON.stringify({
            exc_type: 'PermissionError',
            exception: 'frappe.exceptions.PermissionError: Tenant Admin access required.',
          }),
        }),
      ),
    /Tenant Admin access required/,
  )

  await assert.rejects(
    () =>
      validatePdfResponse(
        fakeResponse({
          status: 500,
          contentType: 'application/json',
          body: JSON.stringify({
            _server_messages: JSON.stringify([JSON.stringify({ message: 'PDF engine unavailable' })]),
          }),
        }),
      ),
    /PDF engine unavailable/,
  )
})

test('parseSafePdfFilename falls back on traversal, non-pdf, or missing header', () => {
  const fb = 'netryx-stock_ledger.pdf'
  assert.equal(parseSafePdfFilename('', fb), fb)
  assert.equal(parseSafePdfFilename('attachment; filename="../../etc/passwd.pdf"', fb), fb)
  assert.equal(parseSafePdfFilename('attachment; filename="evil.html"', fb), fb)
  assert.equal(parseSafePdfFilename('attachment; filename="a\\b.pdf"', fb), fb)
  assert.equal(parseSafePdfFilename("attachment; filename*=UTF-8''netryx-app_usage.pdf", fb), 'netryx-app_usage.pdf')
  assert.equal(parseSafePdfFilename('inline; filename=netryx-user_directory.pdf', fb), 'netryx-user_directory.pdf')
})

test('scheduleObjectUrlRevoke defers revocation until timer fires', async () => {
  const revoked = []
  const timer = scheduleObjectUrlRevoke('blob:test-url', (u) => revoked.push(u), 20)
  assert.ok(timer)
  assert.deepEqual(revoked, [])
  await new Promise((resolve) => setTimeout(resolve, 45))
  assert.deepEqual(revoked, ['blob:test-url'])
})
