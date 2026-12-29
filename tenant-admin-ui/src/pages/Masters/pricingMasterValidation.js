// Shared strict client-side validators for Phase 4B Tenant Admin master data forms.
// Mirrors backend rules in netryx/master_data/validators.py and netryx/tenant_api/pricing.py.

const ISO_DATE_RE = /^\d{4}-\d{2}-\d{2}$/
const INTEGER_DIGITS_RE = /^\d+$/
const CURRENCY_CODE_RE = /^[A-Z]{3}$/

export const MAX_PRECISION = 6
export const MAX_TAX_RATE = 100
export const MAX_PRICE_DECIMALS = 4

export const PRICING_TAB_META = {
  uom: { id: 'uom', label: 'UOMs', singular: 'UOM', placeholder: 'Search UOM by name or abbreviation...' },
  item_group: { id: 'item_group', label: 'Item Groups', singular: 'Item Group', placeholder: 'Search group by name or code...' },
  tax_rule: { id: 'tax_rule', label: 'Tax Rules', singular: 'Tax Rule', placeholder: 'Search tax rule by name, code, or country...' },
  price_list: { id: 'price_list', label: 'Price Lists', singular: 'Price List', placeholder: 'Search price list by name or code...' },
  item_price: { id: 'item_price', label: 'Item Prices', singular: 'Item Price', placeholder: 'Search by item, price list, or currency...' },
}

export function parseStrictUomPrecision(rawValue) {
  if (typeof rawValue === 'number') {
    if (!Number.isInteger(rawValue)) {
      return { valid: false, error: `Quantity precision must be an integer between 0 and ${MAX_PRECISION}.` }
    }
    if (rawValue < 0 || rawValue > MAX_PRECISION) {
      return { valid: false, error: `Quantity precision must be between 0 and ${MAX_PRECISION}.` }
    }
    return { valid: true, value: rawValue }
  }
  if (typeof rawValue === 'string') {
    if (!INTEGER_DIGITS_RE.test(rawValue)) {
      return { valid: false, error: `Quantity precision must be an integer between 0 and ${MAX_PRECISION}.` }
    }
    const parsed = Number(rawValue)
    if (!Number.isInteger(parsed) || parsed < 0 || parsed > MAX_PRECISION) {
      return { valid: false, error: `Quantity precision must be between 0 and ${MAX_PRECISION}.` }
    }
    return { valid: true, value: parsed }
  }
  return { valid: false, error: `Quantity precision must be an integer between 0 and ${MAX_PRECISION}.` }
}

export function parseNonNegativeDecimal(rawValue, { label, maxValue = null, maxDecimals = null }) {
  if (typeof rawValue === 'boolean' || rawValue === null || rawValue === undefined) {
    return { valid: false, error: `${label} must be a valid number.` }
  }
  const text = String(rawValue).trim()
  if (!text || !/^[+-]?(\d+(\.\d+)?|\.\d+)$/.test(text)) {
    return { valid: false, error: `${label} must be a valid finite number.` }
  }
  const num = Number(text)
  if (!Number.isFinite(num)) {
    return { valid: false, error: `${label} must be a finite number.` }
  }
  if (num < 0) {
    return { valid: false, error: `${label} cannot be negative.` }
  }
  if (maxValue !== null && num > maxValue) {
    return { valid: false, error: `${label} cannot exceed ${maxValue}.` }
  }
  if (maxDecimals !== null && text.includes('.')) {
    const frac = text.split('.')[1].replace(/0+$/, '')
    if (frac.length > maxDecimals) {
      return { valid: false, error: `${label} allows at most ${maxDecimals} decimal place(s).` }
    }
  }
  return { valid: true, value: num }
}

export function validateIsoDateRange(startValue, endValue, { startLabel = 'From date', endLabel = 'To date' } = {}) {
  const start = String(startValue || '').trim()
  const end = String(endValue || '').trim()
  if (start && !ISO_DATE_RE.test(start)) {
    return `${startLabel} must be in YYYY-MM-DD format.`
  }
  if (end && !ISO_DATE_RE.test(end)) {
    return `${endLabel} must be in YYYY-MM-DD format.`
  }
  if (start && end && start > end) {
    return `${startLabel} cannot be after ${endLabel}.`
  }
  return null
}

export function validatePricingMasterForm(masterType, form) {
  if (masterType === 'uom') {
    const name = String(form.uom_name || '').trim()
    const abbr = String(form.abbreviation || '').trim()
    if (!name) return { valid: false, error: 'UOM Name is required.' }
    if (name.length > 30) return { valid: false, error: 'UOM Name must be 30 characters or fewer.' }
    if (!abbr) return { valid: false, error: 'UOM Abbreviation is required.' }
    if (abbr.length > 16) return { valid: false, error: 'UOM Abbreviation must be 16 characters or fewer.' }
    const whole = Boolean(Number(form.must_be_whole_number))
    if (!whole) {
      const prec = parseStrictUomPrecision(form.quantity_precision)
      if (!prec.valid) return prec
      return {
        valid: true,
        payload: {
          uom_name: name,
          abbreviation: abbr.toUpperCase(),
          description: String(form.description || '').trim(),
          must_be_whole_number: prec.value === 0 ? 1 : 0,
          quantity_precision: prec.value,
          is_active: form.is_active ? 1 : 0,
        },
      }
    }
    return {
      valid: true,
      payload: {
        uom_name: name,
        abbreviation: abbr.toUpperCase(),
        description: String(form.description || '').trim(),
        must_be_whole_number: 1,
        quantity_precision: 0,
        is_active: form.is_active ? 1 : 0,
      },
    }
  }

  if (masterType === 'item_group') {
    const name = String(form.group_name || '').trim()
    const code = String(form.group_code || '').trim()
    if (!name) return { valid: false, error: 'Group Name is required.' }
    if (!code) return { valid: false, error: 'Group Code is required.' }
    return {
      valid: true,
      payload: {
        group_name: name,
        group_code: code.toUpperCase(),
        parent_group: String(form.parent_group || '').trim() || null,
        description: String(form.description || '').trim(),
        is_active: form.is_active ? 1 : 0,
      },
    }
  }

  if (masterType === 'tax_rule') {
    const name = String(form.tax_name || '').trim()
    const code = String(form.tax_code || '').trim()
    if (!name) return { valid: false, error: 'Tax Name is required.' }
    if (!code) return { valid: false, error: 'Tax Code is required.' }
    const rate = parseNonNegativeDecimal(form.tax_rate, {
      label: 'Tax rate',
      maxValue: MAX_TAX_RATE,
      maxDecimals: 4,
    })
    if (!rate.valid) return rate
    const rangeError = validateIsoDateRange(form.effective_from, form.effective_to, {
      startLabel: 'Effective From',
      endLabel: 'Effective To',
    })
    if (rangeError) return { valid: false, error: rangeError }
    return {
      valid: true,
      payload: {
        tax_name: name,
        tax_code: code.toUpperCase(),
        tax_type: String(form.tax_type || 'VAT').trim(),
        tax_rate: rate.value,
        jurisdiction: String(form.jurisdiction || '').trim(),
        effective_from: String(form.effective_from || '').trim() || null,
        effective_to: String(form.effective_to || '').trim() || null,
        description: String(form.description || '').trim(),
        is_active: form.is_active ? 1 : 0,
      },
    }
  }

  if (masterType === 'price_list') {
    const name = String(form.price_list_name || '').trim()
    const code = String(form.price_list_code || '').trim()
    const currency = String(form.currency || '').trim().toUpperCase()
    if (!name) return { valid: false, error: 'Price List Name is required.' }
    if (!code) return { valid: false, error: 'Price List Code is required.' }
    if (!CURRENCY_CODE_RE.test(currency)) {
      return { valid: false, error: 'Currency must be a valid 3-letter ISO currency code.' }
    }
    return {
      valid: true,
      payload: {
        price_list_name: name,
        price_list_code: code.toUpperCase(),
        currency,
        classification: form.classification === 'Buying' ? 'Buying' : 'Selling',
        description: String(form.description || '').trim(),
        is_active: form.is_active ? 1 : 0,
      },
    }
  }

  if (masterType === 'item_price') {
    const item = String(form.item || '').trim()
    const priceList = String(form.price_list || '').trim()
    const currency = String(form.currency || '').trim().toUpperCase()
    if (!item) return { valid: false, error: 'Item is required.' }
    if (!priceList) return { valid: false, error: 'Price List is required.' }
    if (!CURRENCY_CODE_RE.test(currency)) {
      return { valid: false, error: 'Currency must be a valid 3-letter ISO currency code.' }
    }
    const price = parseNonNegativeDecimal(form.price, {
      label: 'Price',
      maxDecimals: MAX_PRICE_DECIMALS,
    })
    if (!price.valid) return price
    const rangeError = validateIsoDateRange(form.valid_from, form.valid_to, {
      startLabel: 'Valid From',
      endLabel: 'Valid To',
    })
    if (rangeError) return { valid: false, error: rangeError }
    return {
      valid: true,
      payload: {
        item,
        price_list: priceList,
        price: price.value,
        currency,
        valid_from: String(form.valid_from || '').trim() || null,
        valid_to: String(form.valid_to || '').trim() || null,
        is_active: form.is_active ? 1 : 0,
      },
    }
  }

  return { valid: false, error: `Unsupported master type: ${masterType}` }
}
