const ISO_DATE_RE = /^\d{4}-\d{2}-\d{2}$/

export function formatMoney(amount, currency = 'INR', precision = 2) {
  const num = Number(amount)
  if (!Number.isFinite(num)) return `${currency} 0.00`
  const safePrec = Number.isInteger(precision) && precision >= 0 && precision <= 4 ? precision : 2
  return `${currency} ${num.toLocaleString(undefined, {
    minimumFractionDigits: safePrec,
    maximumFractionDigits: safePrec,
  })}`
}

export function validatePositiveQty(rawValue, uomRule = {}) {
  const text = String(rawValue ?? '').trim()
  if (!text) return { ok: false, error: 'Quantity is required.' }
  const num = Number(text)
  if (!Number.isFinite(num) || num <= 0) {
    return { ok: false, error: 'Quantity must be greater than zero.' }
  }
  const mustBeWhole = Boolean(uomRule.must_be_whole_number)
  const precision = Number.isInteger(uomRule.quantity_precision) ? uomRule.quantity_precision : 3
  if (mustBeWhole && !Number.isInteger(num)) {
    return { ok: false, error: `Quantity for ${uomRule.uom || 'this UOM'} must be a whole number.` }
  }
  const decimalPart = text.includes('.') ? text.split('.')[1] : ''
  if (!mustBeWhole && decimalPart.length > precision) {
    return { ok: false, error: `Quantity allows at most ${precision} decimal place(s).` }
  }
  return { ok: true, value: text }
}

export function validateNonNegativeRate(rawValue) {
  const text = String(rawValue ?? '').trim()
  if (!text) return { ok: false, error: 'Unit rate is required.' }
  const num = Number(text)
  if (!Number.isFinite(num) || num < 0) {
    return { ok: false, error: 'Unit rate must be a non-negative number.' }
  }
  const decimalPart = text.includes('.') ? text.split('.')[1] : ''
  if (decimalPart.length > 4) {
    return { ok: false, error: 'Unit rate allows at most 4 decimal places.' }
  }
  return { ok: true, value: text }
}

export function previewLineTotals(qtyRaw, rateRaw, taxRateRaw = 0, precision = 2) {
  const qty = Number(qtyRaw)
  const rate = Number(rateRaw)
  const taxRate = Number(taxRateRaw)
  if (!Number.isFinite(qty) || !Number.isFinite(rate) || qty <= 0 || rate < 0) {
    return { subtotal: 0, taxAmount: 0, total: 0 }
  }
  const factor = 10 ** (Number.isInteger(precision) && precision >= 0 ? precision : 2)
  const subtotal = Math.round(qty * rate * factor) / factor
  const safeTaxRate = Number.isFinite(taxRate) && taxRate >= 0 ? taxRate : 0
  const taxAmount = Math.round(subtotal * (safeTaxRate / 100) * factor) / factor
  const total = Math.round((subtotal + taxAmount) * factor) / factor
  return { subtotal, taxAmount, total }
}

export function validatePoForm(form, itemsByName = {}, taxByName = {}) {
  const errors = []
  if (!form.company) errors.push('Company is required.')
  if (!form.supplier) errors.push('Supplier is required.')
  if (!form.warehouse) errors.push('Target warehouse is required.')
  if (!form.order_date || !ISO_DATE_RE.test(form.order_date)) {
    errors.push('Order date must be in YYYY-MM-DD format.')
  }
  if (form.expected_delivery_date) {
    if (!ISO_DATE_RE.test(form.expected_delivery_date)) {
      errors.push('Expected delivery date must be in YYYY-MM-DD format.')
    } else if (form.order_date && form.expected_delivery_date < form.order_date) {
      errors.push('Expected delivery date cannot be before order date.')
    }
  }
  const lines = Array.isArray(form.items) ? form.items : []
  if (lines.length === 0) errors.push('Add at least one line item.')
  const normalizedItems = []
  lines.forEach((line, idx) => {
    const label = `Row ${idx + 1}`
    if (!line.item) {
      errors.push(`${label}: item is required.`)
      return
    }
    const itemMeta = itemsByName[line.item] || {}
    const qtyRes = validatePositiveQty(line.qty, itemMeta)
    if (!qtyRes.ok) errors.push(`${label}: ${qtyRes.error}`)
    const rateRes = validateNonNegativeRate(line.unit_rate)
    if (!rateRes.ok) errors.push(`${label}: ${rateRes.error}`)
    if (line.tax_rule && Object.keys(taxByName).length > 0 && !taxByName[line.tax_rule]) {
      errors.push(`${label}: selected tax rule is not active.`)
    }
    normalizedItems.push({
      item: line.item,
      qty: qtyRes.value ?? line.qty,
      unit_rate: rateRes.value ?? line.unit_rate,
      tax_rule: line.tax_rule || null,
      line_note: (line.line_note || '').trim(),
    })
  })
  return {
    ok: errors.length === 0,
    errors,
    payload: {
      company: form.company,
      branch: form.branch || null,
      supplier: form.supplier,
      warehouse: form.warehouse,
      price_list: form.price_list || null,
      currency: form.currency || 'INR',
      order_date: form.order_date,
      expected_delivery_date: form.expected_delivery_date || null,
      remarks: (form.remarks || '').trim(),
      items: normalizedItems,
    },
  }
}

export function validateGrnForm(form, poLinesByRef = {}, itemsByName = {}) {
  const errors = []
  if (!form.purchase_order) errors.push('Purchase Order is required.')
  if (!form.warehouse) errors.push('Warehouse is required.')
  if (!form.posting_date || !ISO_DATE_RE.test(form.posting_date)) {
    errors.push('Posting date must be in YYYY-MM-DD format.')
  }
  const activeLines = (Array.isArray(form.items) ? form.items : []).filter(
    (l) => String(l.qty ?? '').trim() !== '' && Number(l.qty) !== 0,
  )
  if (activeLines.length === 0) {
    errors.push('Enter a receiving quantity for at least one line.')
  }
  const normalizedItems = []
  activeLines.forEach((line, idx) => {
    const label = `Row ${idx + 1}`
    const poLine = poLinesByRef[line.source_line_ref]
    if (!poLine) {
      errors.push(`${label}: invalid Purchase Order line reference.`)
      return
    }
    const itemMeta = itemsByName[poLine.item] || { uom: poLine.uom }
    const qtyRes = validatePositiveQty(line.qty, itemMeta)
    if (!qtyRes.ok) {
      errors.push(`${label}: ${qtyRes.error}`)
      return
    }
    const remaining = Number(poLine.remaining_qty ?? (Number(poLine.qty) - Number(poLine.received_qty || 0)))
    if (Number(qtyRes.value) > remaining) {
      errors.push(`${label}: cannot receive ${qtyRes.value}; remaining ordered qty is ${remaining}.`)
      return
    }
    normalizedItems.push({
      source_line_ref: line.source_line_ref,
      qty: qtyRes.value,
      line_note: (line.line_note || '').trim(),
    })
  })
  return {
    ok: errors.length === 0,
    errors,
    payload: {
      purchase_order: form.purchase_order,
      warehouse: form.warehouse,
      posting_date: form.posting_date,
      remarks: (form.remarks || '').trim(),
      items: normalizedItems,
    },
  }
}
