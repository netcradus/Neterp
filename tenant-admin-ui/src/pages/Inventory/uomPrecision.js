// Mirrors backend netryx/inventory/uom_precision.py defaults & validation rules.
// Never silently rounds stored/displayed fractional values; only strips redundant trailing zeros.

export const DEFAULT_FRACTIONAL_PRECISION = 3
export const MAX_PRECISION = 6

export const WHOLE_NUMBER_UOMS = new Set([
  'nos', 'no', 'number', 'numbers',
  'pc', 'pcs', 'piece', 'pieces',
  'unit', 'units', 'ea', 'each',
  'box', 'boxes',
  'set', 'sets',
  'pair', 'pairs',
  'pack', 'packs', 'pkt', 'packet', 'packets',
  'carton', 'cartons', 'ctn',
  'bag', 'bags',
  'bottle', 'bottles',
  'can', 'cans',
  'roll', 'rolls',
  'sheet', 'sheets',
  'bundle', 'bundles',
  'dozen', 'dz',
  'tray', 'trays',
  'crate', 'crates',
  'pallet', 'pallets',
  'item', 'items',
  'kit', 'kits',
])

export function normalizeUomKey(uom) {
  if (typeof uom !== 'string') return 'nos'
  const cleaned = uom.trim().replace(/\s+/g, ' ').toLowerCase()
  return cleaned || 'nos'
}

export function validatePrecisionInput(value) {
  const precision = typeof value === 'number'
    ? value
    : (typeof value === 'string' && /^(0|[1-6])$/.test(value) ? Number(value) : NaN)
  return Number.isInteger(precision) && precision >= 0 && precision <= MAX_PRECISION
    ? null
    : `Precision must be a whole number between 0 and ${MAX_PRECISION}.`
}

export function getUomRule(uom, settingsPayload = null) {
  const displayUom = typeof uom === 'string' && uom.trim() ? uom.trim().replace(/\s+/g, ' ') : 'Nos'
  const key = normalizeUomKey(displayUom)
  const overrides = settingsPayload?.overrides || {}
  const defaultPrec = Number.isInteger(settingsPayload?.default_fractional_precision)
    ? settingsPayload.default_fractional_precision
    : DEFAULT_FRACTIONAL_PRECISION

  let mustBeWholeNumber = WHOLE_NUMBER_UOMS.has(key)
  let precision = mustBeWholeNumber ? 0 : defaultPrec

  const override = overrides[key]
  if (override && typeof override === 'object' && !Array.isArray(override)) {
    const overrideIsWhole = override.must_be_whole_number === true
    const overridePrecision = override.precision ?? defaultPrec
    if (overrideIsWhole || !validatePrecisionInput(overridePrecision)) {
      mustBeWholeNumber = overrideIsWhole
      precision = mustBeWholeNumber ? 0 : Number(overridePrecision)
      if (precision === 0) mustBeWholeNumber = true
    }
  }

  const step = mustBeWholeNumber ? '1' : String(Number((10 ** -precision).toFixed(precision)))
  const min = mustBeWholeNumber ? '1' : step
  return { uom: displayUom, mustBeWholeNumber, precision, step, min }
}

function countDecimalPlaces(text) {
  const trimmed = text.trim()
  if (!/^[+-]?\d+(\.\d+)?$/.test(trimmed)) return null
  const parts = trimmed.split('.')
  if (parts.length === 1) return 0
  const frac = parts[1].replace(/0+$/, '')
  return frac.length
}

export function formatQty(value) {
  if (value === null || value === undefined || value === '') return '0'
  const num = Number(value)
  if (!Number.isFinite(num)) return String(value)
  if (Object.is(num, -0) || num === 0) return '0'
  if (Number.isInteger(num)) return String(num)
  const fixed = num.toFixed(6).replace(/0+$/, '').replace(/\.$/, '')
  return fixed === '-0' ? '0' : fixed
}

export function formatSignedQty(value) {
  const formatted = formatQty(value)
  const num = Number(value)
  if (Number.isFinite(num) && num > 0) return `+${formatted}`
  return formatted
}

export function validateQtyInput(rawValue, uom, settingsPayload = null) {
  const str = String(rawValue ?? '').trim()
  if (!str) return 'Quantity is required.'
  const places = countDecimalPlaces(str)
  if (places === null) return 'Quantity must be a valid number.'
  const num = Number(str)
  if (!Number.isFinite(num) || num <= 0) return 'Quantity must be greater than zero.'

  const rule = getUomRule(uom, settingsPayload)
  if (rule.mustBeWholeNumber && places > 0) {
    return `Quantity for UOM '${rule.uom}' must be a whole number (e.g. 10).`
  }
  if (!rule.mustBeWholeNumber && places > rule.precision) {
    return `Quantity for UOM '${rule.uom}' allows at most ${rule.precision} decimal place(s).`
  }
  return null
}

export function isQuantityColumnKey(key) {
  return (
    key === 'qty_on_hand'
    || key === 'reorder_level'
    || key === 'shortage_qty'
    || key === 'qty_delta'
    || key === 'balance_qty_after'
  )
}
