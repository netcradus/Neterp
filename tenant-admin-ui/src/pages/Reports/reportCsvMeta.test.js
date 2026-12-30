import assert from 'node:assert/strict'
import test from 'node:test'
import { resolveReportExportMeta } from './reportCsvMeta.js'

test('workflow_approvals partial export via backend metadata', () => {
  const meta = resolveReportExportMeta('workflow_approvals', {
    csv_scope: 'page',
    csv_is_complete: false,
    is_truncated: true,
    rows: new Array(200).fill({}),
    pagination: {
      limit: 200,
      offset: 0,
      returned: 200,
      has_more: true,
      is_complete: false,
      truncated: true,
    },
  })
  assert.equal(meta.isInventoryReport, false)
  assert.equal(meta.isPartial, true)
  assert.equal(meta.isTruncated, true)
  assert.equal(meta.exportLabel, 'Export Page CSV')
  assert.equal(meta.exportTitle, 'Exports only the currently displayed page')
  assert.equal(meta.filename, 'netryx-workflow_approvals-page-1.csv')
  assert.match(meta.warningText, /current page/i)
  assert.match(meta.warningText, /200 rows/i)
  assert.match(meta.warningText, /Export Page CSV/)
})

test('workflow_approvals partial export when only one truncation signal is set', () => {
  for (const data of [
    { csv_scope: 'page', rows: [{}] },
    { csv_is_complete: false, rows: [{}] },
    { is_truncated: true, rows: [{}] },
    { pagination: { has_more: true, offset: 0, truncated: false }, rows: [{}] },
    { pagination: { has_more: false, offset: 50, truncated: false }, rows: [{}] },
  ]) {
    const meta = resolveReportExportMeta('workflow_approvals', data)
    assert.equal(meta.isPartial, true)
    assert.equal(meta.exportLabel, 'Export Page CSV')
    assert.ok(meta.warningText)
  }
})

test('workflow_approvals complete export is not classified as partial', () => {
  const meta = resolveReportExportMeta('workflow_approvals', {
    csv_scope: 'complete',
    csv_is_complete: true,
    is_truncated: false,
    rows: new Array(200).fill({}),
    pagination: {
      limit: 200,
      offset: 0,
      returned: 200,
      has_more: false,
      is_complete: true,
      truncated: false,
    },
  })
  assert.equal(meta.isPartial, false)
  assert.equal(meta.isTruncated, false)
  assert.equal(meta.exportLabel, 'Export CSV')
  assert.equal(meta.exportTitle, 'Exports the complete filtered result')
  assert.equal(meta.filename, 'netryx-workflow_approvals.csv')
  assert.equal(meta.warningText, null)
})

test('inventory partial and complete export behavior preserved', () => {
  const partial = resolveReportExportMeta(
    'stock_balances',
    {
      csv_scope: 'page',
      csv_is_complete: false,
      is_truncated: false,
      pagination: { offset: 50, has_more: true, truncated: false, total: 120 },
    },
    1,
  )
  assert.equal(partial.isInventoryReport, true)
  assert.equal(partial.isPartial, true)
  assert.equal(partial.exportLabel, 'Export Page CSV')
  assert.equal(partial.filename, 'netryx-stock_balances-page-2.csv')
  assert.equal(partial.warningText, null)

  const complete = resolveReportExportMeta('stock_ledger', {
    csv_scope: 'complete',
    csv_is_complete: true,
    is_truncated: false,
    pagination: { offset: 0, has_more: false, truncated: false },
  })
  assert.equal(complete.isPartial, false)
  assert.equal(complete.exportLabel, 'Export CSV')
  assert.equal(complete.filename, 'netryx-stock_ledger.csv')
})

test('other admin reports are never marked partial', () => {
  const meta = resolveReportExportMeta('user_directory', {
    csv_scope: 'page',
    csv_is_complete: false,
    is_truncated: true,
    pagination: { offset: 0, has_more: true, truncated: true },
  })
  assert.equal(meta.isPartial, false)
  assert.equal(meta.exportLabel, 'Export CSV')
  assert.equal(meta.filename, 'netryx-user_directory.csv')
  assert.equal(meta.warningText, null)
})
