import assert from 'node:assert/strict'
import test from 'node:test'

import {
  formatQty,
  formatSignedQty,
  getUomRule,
  isQuantityColumnKey,
  validatePrecisionInput,
  validateQtyInput,
} from './uomPrecision.js'

test('formats whole numbers without trailing decimals and preserves fractions', () => {
  assert.equal(formatQty(10), '10')
  assert.equal(formatQty(10.0), '10')
  assert.equal(formatQty('10.00'), '10')
  assert.equal(formatQty(10.5), '10.5')
  assert.equal(formatQty('12.340000'), '12.34')
  assert.equal(formatQty(0), '0')
  assert.equal(formatQty(-0), '0')
  assert.equal(formatSignedQty(10), '+10')
  assert.equal(formatSignedQty(-2.0), '-2')
  assert.equal(formatSignedQty(2.5), '+2.5')
})

test('validates whole-number and fractional UOMs with overrides', () => {
  assert.equal(validateQtyInput('10', 'Nos'), null)
  assert.equal(validateQtyInput('10.00', 'Box'), null)
  assert.match(validateQtyInput('10.5', 'Nos'), /whole number/)
  assert.match(validateQtyInput('1.2', 'Pieces'), /whole number/)
  assert.equal(validateQtyInput('10.5', 'KG'), null)
  assert.equal(validateQtyInput('2.375', 'Litre'), null)
  assert.match(validateQtyInput('1.2345', 'Metre'), /at most 3 decimal/)

  const custom = { overrides: { kg: { must_be_whole_number: false, precision: 4 }, drum: { must_be_whole_number: true, precision: 0 } } }
  assert.equal(validateQtyInput('1.2345', 'KG', custom), null)
  assert.equal(getUomRule('KG', custom).step, '0.0001')
  assert.equal(getUomRule('Drum', custom).step, '1')
  assert.match(validateQtyInput('1.5', 'Drum', custom), /whole number/)
})

test('identifies quantity report column keys', () => {
  assert.equal(isQuantityColumnKey('qty_on_hand'), true)
  assert.equal(isQuantityColumnKey('reorder_level'), true)
  assert.equal(isQuantityColumnKey('shortage_qty'), true)
  assert.equal(isQuantityColumnKey('qty_delta'), true)
  assert.equal(isQuantityColumnKey('balance_qty_after'), true)
  assert.equal(isQuantityColumnKey('stock_value'), false)
})

test('rejects non-integer and non-finite precision input without coercion', () => {
  for (const value of [1.5, '1.5', '2.0', Infinity, -Infinity, NaN, 'Infinity', '-Infinity', 'NaN', '', '7']) {
    assert.match(validatePrecisionInput(value), /whole number between 0 and 6/)
  }
  assert.equal(validatePrecisionInput(2), null)
  assert.equal(validatePrecisionInput('2'), null)
})

test('malformed precision overrides fall back to the safe UOM default', () => {
  const settings = { overrides: { kg: { must_be_whole_number: false, precision: 'NaN' } } }
  assert.equal(getUomRule('KG', settings).precision, 3)
  assert.equal(getUomRule('KG', settings).step, '0.001')
})
