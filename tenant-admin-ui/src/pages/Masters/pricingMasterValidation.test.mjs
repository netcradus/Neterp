import assert from 'node:assert/strict'
import test from 'node:test'

import {
  parseNonNegativeDecimal,
  parseStrictUomPrecision,
  validateIsoDateRange,
  validatePricingMasterForm,
} from './pricingMasterValidation.js'

test('parseStrictUomPrecision enforces integers 0..6', () => {
  for (let i = 0; i <= 6; i += 1) {
    assert.deepEqual(parseStrictUomPrecision(i), { valid: true, value: i })
    assert.deepEqual(parseStrictUomPrecision(String(i)), { valid: true, value: i })
  }
  for (const bad of [1.5, 2.5, '1.5', '2.0', ' 2 ', '-1', '7', '', '   ', NaN, Infinity, -Infinity, true, false, null]) {
    assert.equal(parseStrictUomPrecision(bad).valid, false, `Expected invalid precision for ${String(bad)}`)
  }
})

test('parseNonNegativeDecimal rejects negative, NaN, Infinity, and excess decimals', () => {
  assert.deepEqual(parseNonNegativeDecimal('19.25', { label: 'Tax rate', maxValue: 100, maxDecimals: 4 }), {
    valid: true,
    value: 19.25,
  })
  assert.equal(parseNonNegativeDecimal('-1', { label: 'Price' }).valid, false)
  assert.equal(parseNonNegativeDecimal('NaN', { label: 'Price' }).valid, false)
  assert.equal(parseNonNegativeDecimal('Infinity', { label: 'Price' }).valid, false)
  assert.equal(parseNonNegativeDecimal('101', { label: 'Tax rate', maxValue: 100 }).valid, false)
  assert.equal(parseNonNegativeDecimal('1.23456', { label: 'Price', maxDecimals: 4 }).valid, false)
  assert.equal(parseNonNegativeDecimal(true, { label: 'Price' }).valid, false)
})

test('validateIsoDateRange validates format and ordering', () => {
  assert.equal(validateIsoDateRange('2026-01-01', '2026-12-31'), null)
  assert.equal(validateIsoDateRange('', ''), null)
  assert.match(validateIsoDateRange('2026-12-31', '2026-01-01'), /cannot be after/)
  assert.match(validateIsoDateRange('01/01/2026', ''), /YYYY-MM-DD/)
})

test('validatePricingMasterForm normalizes payloads and rejects invalid entries', () => {
  const uomOk = validatePricingMasterForm('uom', {
    uom_name: 'Kilogram',
    abbreviation: 'kg',
    must_be_whole_number: 0,
    quantity_precision: '3',
    is_active: 1,
  })
  assert.equal(uomOk.valid, true)
  assert.equal(uomOk.payload.abbreviation, 'KG')
  assert.equal(uomOk.payload.quantity_precision, 3)

  assert.equal(
    validatePricingMasterForm('uom', { uom_name: 'KG', abbreviation: 'KG', must_be_whole_number: 0, quantity_precision: '1.5', is_active: 1 }).valid,
    false,
  )
  assert.equal(
    validatePricingMasterForm('price_list', { price_list_name: 'Retail', price_list_code: 'ret', currency: 'US', classification: 'Selling', is_active: 1 }).valid,
    false,
  )
  const ipOk = validatePricingMasterForm('item_price', {
    item: 'ITEM-00001',
    price_list: 'PL-00001',
    price: '49.99',
    currency: 'usd',
    valid_from: '2026-01-01',
    valid_to: '2026-12-31',
    is_active: 1,
  })
  assert.equal(ipOk.valid, true)
  assert.equal(ipOk.payload.currency, 'USD')
  assert.equal(ipOk.payload.price, 49.99)
})
