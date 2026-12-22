export const VERIFICATION_NOTICE =
  'Format/syntax validation only — does not verify official government registration.'

const MAX_INPUT_LENGTH = 200
const MAX_REGEX_LENGTH = 120

const EMAIL_RE =
  /^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$/
const PHONE_CHARS_RE = /^\+?[0-9()\-\s]{7,25}$/
const URL_RE =
  /^https?:\/\/[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*(?::\d{1,5})?(?:\/[^\s<>"']*)?$/i
const INTEGER_RE = /^[+-]?\d+$/
const DECIMAL_RE = /^[+-]?(?:\d+\.\d+|\d+|\.\d+)$/
const DATE_ISO_RE = /^\d{4}-\d{2}-\d{2}$/
const ALNUM_RE = /^[A-Za-z0-9]+$/

// Authoritative international rules (India / GSTIN intentionally excluded).
const US_INVALID_EIN_PREFIXES = new Set([
  '00', '07', '08', '09', '17', '18', '19', '28', '29', '49', '69', '70', '78', '79', '89', '96', '97',
])
const AU_ABN_WEIGHTS = [10, 1, 3, 5, 7, 9, 11, 13, 15, 17, 19]

const TAX_RULES = {
  'US:ein': {
    label: 'United States EIN',
    example: '12-3456789',
    normalize: (v) => (/^\d{9}$/.test(v.trim()) ? `${v.trim().slice(0, 2)}-${v.trim().slice(2)}` : v.trim()),
    check: (v) => {
      const m = /^(\d{2})-(\d{7})$/.exec(v)
      return Boolean(m && !US_INVALID_EIN_PREFIXES.has(m[1]))
    },
  },
  'GB:vat': {
    label: 'United Kingdom VAT',
    example: 'GB123456789',
    normalize: (v) => v.trim().toUpperCase().replace(/\s+/g, ''),
    check: (v) => /^(?:GB|XI)?(?:\d{9}|\d{12})$/.test(v) || /^(?:GB)?(?:GD[0-4]\d{2}|HA[5-9]\d{2})$/.test(v),
  },
  'DE:vat_id': {
    label: 'Germany VAT ID (USt-IdNr.)',
    example: 'DE111111125',
    normalize: (v) => v.trim().toUpperCase().replace(/\s+/g, ''),
    check: (v) => {
      const m = /^DE(\d{9})$/.exec(v)
      if (!m) return false
      const digits = m[1].split('').map(Number)
      let product = 10
      for (let i = 0; i < 8; i += 1) {
        let sum = (digits[i] + product) % 10
        if (sum === 0) sum = 10
        product = (2 * sum) % 11
      }
      let check = 11 - product
      if (check === 10) check = 0
      return check === digits[8]
    },
  },
  'FR:vat': {
    label: 'France VAT (TVA)',
    example: 'FR64443061841',
    normalize: (v) => v.trim().toUpperCase().replace(/\s+/g, ''),
    check: (v) => {
      const m = /^FR([0-9A-HJ-NP-Z]{2})(\d{9})$/.exec(v)
      if (!m) return false
      if (/^\d{2}$/.test(m[1])) {
        const expected = (12 + 3 * (Number(m[2]) % 97)) % 97
        return Number(m[1]) === expected
      }
      return true
    },
  },
  'AU:abn': {
    label: 'Australia ABN',
    example: '51824753556',
    normalize: (v) => v.trim().replace(/\s+/g, ''),
    check: (v) => {
      if (!/^\d{11}$/.test(v)) return false
      const digits = v.split('').map(Number)
      digits[0] -= 1
      const total = digits.reduce((sum, d, idx) => sum + d * AU_ABN_WEIGHTS[idx], 0)
      return total % 89 === 0
    },
  },
  'CA:gst_hst': {
    label: 'Canada GST/HST',
    example: '123456789RT0001',
    normalize: (v) => v.trim().toUpperCase().replace(/\s+/g, ''),
    check: (v) => /^\d{9}RT(?!0000)\d{4}$/.test(v),
  },
  'AE:trn': {
    label: 'UAE TRN',
    example: '100123456789003',
    normalize: (v) => v.trim().replace(/[\s-]+/g, ''),
    check: (v) => /^\d{15}$/.test(v),
  },
  'SA:vat': {
    label: 'Saudi Arabia VAT',
    example: '300000000000003',
    normalize: (v) => v.trim().replace(/\s+/g, ''),
    check: (v) => /^3\d{13}3$/.test(v),
  },
  'SG:uen': {
    label: 'Singapore UEN',
    example: '202312345A',
    normalize: (v) => v.trim().toUpperCase().replace(/\s+/g, ''),
    check: (v) => /^\d{8}[A-Z]$/.test(v) || /^(?:19|20)\d{7}[A-Z]$/.test(v) || /^[TS]\d{2}[A-Z]{2}\d{4}[A-Z]$/.test(v),
  },
}

function isValidIsoDate(text) {
  if (!DATE_ISO_RE.test(text)) return false
  const [y, m, d] = text.split('-').map(Number)
  const dt = new Date(Date.UTC(y, m - 1, d))
  return dt.getUTCFullYear() === y && dt.getUTCMonth() === m - 1 && dt.getUTCDate() === d
}

function testBoundedRegex(pattern, text) {
  if (!pattern || pattern.length > MAX_REGEX_LENGTH || text.length > MAX_INPUT_LENGTH) return true
  try {
    return new RegExp(`^(?:${pattern})$`).test(text)
  } catch {
    return true
  }
}

/**
 * Validate and optionally normalize a custom field value on the client side.
 * Returns `{ ok: true, value }` or `{ ok: false, error }`.
 * Backend validation remains authoritative before any MariaDB write.
 */
export function validateCustomFieldValue(value, field) {
  const spec = field?.validation
  const isEmpty = value === null || value === undefined || String(value).trim() === ''
  if (isEmpty) {
    if (field?.reqd) return { ok: false, error: `${field.label} is required.` }
    return { ok: true, value: '' }
  }
  if (!spec || !spec.validation_type || spec.validation_type === 'none') {
    return { ok: true, value }
  }

  const text = String(value).trim()
  if (text.length > MAX_INPUT_LENGTH) {
    return { ok: false, error: `${field.label} exceeds maximum validated length of ${MAX_INPUT_LENGTH} characters.` }
  }

  const normalize = spec.validation_normalize !== false
  const vtype = spec.validation_type

  if (vtype === 'email') {
    const candidate = normalize ? text.toLowerCase() : text
    return EMAIL_RE.test(candidate)
      ? { ok: true, value: candidate }
      : { ok: false, error: `${field.label} must be a valid email address.` }
  }

  if (vtype === 'phone') {
    const digits = (text.match(/\d/g) || []).length
    return PHONE_CHARS_RE.test(text) && digits >= 7 && digits <= 15
      ? { ok: true, value: text }
      : { ok: false, error: `${field.label} must be a valid international phone number (7–15 digits, optional leading +).` }
  }

  if (vtype === 'url') {
    return URL_RE.test(text)
      ? { ok: true, value: text }
      : { ok: false, error: `${field.label} must be a valid http:// or https:// URL.` }
  }

  if (vtype === 'integer') {
    return INTEGER_RE.test(text)
      ? { ok: true, value: text }
      : { ok: false, error: `${field.label} must be a whole number (integer).` }
  }

  if (vtype === 'decimal' || vtype === 'numeric') {
    const num = Number(text)
    return DECIMAL_RE.test(text) && Number.isFinite(num)
      ? { ok: true, value: text }
      : { ok: false, error: `${field.label} must be a valid numeric value.` }
  }

  if (vtype === 'date') {
    return isValidIsoDate(text)
      ? { ok: true, value: text }
      : { ok: false, error: `${field.label} must be a valid calendar date (YYYY-MM-DD).` }
  }

  if (vtype === 'alphanumeric') {
    return ALNUM_RE.test(text)
      ? { ok: true, value: text }
      : { ok: false, error: `${field.label} must contain letters and digits only.` }
  }

  if (vtype === 'custom_regex') {
    return testBoundedRegex(spec.validation_regex, text)
      ? { ok: true, value: text }
      : { ok: false, error: `${field.label} does not match the required format.` }
  }

  if (vtype === 'tax_id') {
    const key = `${String(spec.validation_country || '').toUpperCase()}:${String(spec.validation_id_type || '').toLowerCase()}`
    const rule = TAX_RULES[key]
    if (rule) {
      const candidate = normalize ? rule.normalize(text) : text
      return rule.check(candidate)
        ? { ok: true, value: candidate }
        : {
            ok: false,
            error: `${field.label} does not match the ${rule.label} format (expected e.g. ${rule.example}). ${VERIFICATION_NOTICE}`,
          }
    }
    const fallback = spec.validation_fallback || 'allow_any'
    if (fallback === 'alphanumeric') {
      return ALNUM_RE.test(text)
        ? { ok: true, value: text }
        : { ok: false, error: `${field.label} must contain letters and digits only (fallback rule).` }
    }
    if (fallback === 'custom_regex') {
      return testBoundedRegex(spec.validation_regex, text)
        ? { ok: true, value: text }
        : { ok: false, error: `${field.label} does not match the configured fallback format.` }
    }
    return { ok: true, value: text }
  }

  return { ok: true, value }
}
