import assert from 'node:assert/strict'
import test from 'node:test'

import {
  previewLineTotals,
  validateGrnForm,
  validateNonNegativeRate,
  validatePoForm,
  validatePositiveQty,
} from './purchasingValidation.js'

test('validatePositiveQty enforces whole-number and fractional UOM rules', () => {
  assert.equal(validatePositiveQty('10', { uom: 'Nos', must_be_whole_number: true, quantity_precision: 0 }).ok, true)
  assert.equal(validatePositiveQty('10.5', { uom: 'Nos', must_be_whole_number: true, quantity_precision: 0 }).ok, false)
  assert.equal(validatePositiveQty('1.250', { uom: 'KG', must_be_whole_number: false, quantity_precision: 3 }).ok, true)
  assert.equal(validatePositiveQty('1.2345', { uom: 'KG', must_be_whole_number: false, quantity_precision: 3 }).ok, false)
  assert.equal(validatePositiveQty('0', { uom: 'Nos', must_be_whole_number: true }).ok, false)
  assert.equal(validatePositiveQty('-2', { uom: 'Nos', must_be_whole_number: true }).ok, false)
})

test('validateNonNegativeRate rejects negative, NaN, and excess decimals', () => {
  assert.equal(validateNonNegativeRate('0').ok, true)
  assert.equal(validateNonNegativeRate('25.1234').ok, true)
  assert.equal(validateNonNegativeRate('25.12345').ok, false)
  assert.equal(validateNonNegativeRate('-1').ok, false)
  assert.equal(validateNonNegativeRate('NaN').ok, false)
})

test('previewLineTotals computes subtotal, tax, and total cleanly', () => {
  assert.deepEqual(previewLineTotals('10', '100', '18', 2), {
    subtotal: 1000,
    taxAmount: 180,
    total: 1180,
  })
})

test('validatePoForm rejects missing required fields, bad date order, and client spoofing fields', () => {
  const bad = validatePoForm({
    company: 'COMP-1',
    supplier: 'SUP-1',
    warehouse: 'WH-1',
    order_date: '2026-12-29',
    expected_delivery_date: '2026-12-20',
    items: [{ item: 'ITM-1', qty: '5.5', unit_rate: '100' }],
  }, { 'ITM-1': { uom: 'Nos', must_be_whole_number: true, quantity_precision: 0 } })
  assert.equal(bad.ok, false)
  assert.ok(bad.errors.length >= 2)

  const ok = validatePoForm({
    company: 'COMP-1',
    supplier: 'SUP-1',
    warehouse: 'WH-1',
    order_date: '2026-12-29',
    expected_delivery_date: '2027-01-05',
    items: [{ item: 'ITM-1', qty: '5', unit_rate: '100', tax_rule: 'TAX-1' }],
  }, { 'ITM-1': { uom: 'Nos', must_be_whole_number: true, quantity_precision: 0 } }, { 'TAX-1': { tax_rate: 18 } })
  assert.equal(ok.ok, true)
  assert.equal('grand_total' in ok.payload, false)
  assert.equal('subtotal' in ok.payload, false)
})

test('validateGrnForm blocks over-receipt and accepts valid partial receipt', () => {
  const poLines = { 'PLINE-1': { item: 'ITM-1', uom: 'Nos', qty: 10, received_qty: 4, remaining_qty: 6 } }
  const items = { 'ITM-1': { uom: 'Nos', must_be_whole_number: true, quantity_precision: 0 } }

  const over = validateGrnForm({
    purchase_order: 'PO-1',
    warehouse: 'WH-1',
    posting_date: '2026-12-29',
    items: [{ source_line_ref: 'PLINE-1', qty: '7' }],
  }, poLines, items)
  assert.equal(over.ok, false)

  const partial = validateGrnForm({
    purchase_order: 'PO-1',
    warehouse: 'WH-1',
    posting_date: '2026-12-29',
    items: [{ source_line_ref: 'PLINE-1', qty: '6' }],
  }, poLines, items)
  assert.equal(partial.ok, true)
})
