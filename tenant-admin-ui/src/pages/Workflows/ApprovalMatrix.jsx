import { useEffect, useState } from 'react'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { formatAmount, workflowApi } from './workflowApi'

const BASIS_DEFAULT_FIELD = {
  Amount: 'Order Amount',
  'Discount Percentage': 'Discount Percentage',
  'Credit Limit Exceeded': 'Credit Status',
}

const stage = (name) => ({ stage_name: name, approver_role: '', approver_user: '', min_approvals: 1 })

// Illustrative tiers only: the admin picks the roles/users and adjusts thresholds before saving.
function suggestedTiers(field) {
  return [
    { rule_name: 'Up to 10,000', basis: 'Amount', basis_field: field, min_value: 0, max_value: 10000, enabled: 1, stages: [stage('Department Manager')] },
    { rule_name: '10,001 – 50,000', basis: 'Amount', basis_field: field, min_value: 10000.01, max_value: 50000, enabled: 1, stages: [stage('Department Manager'), stage('Finance')] },
    { rule_name: 'Above 50,000', basis: 'Amount', basis_field: field, min_value: 50000.01, max_value: 0, enabled: 1, stages: [stage('Department Manager'), stage('Finance'), stage('Authorized Approver')] },
  ]
}

export function ApprovalMatrix({ notify, onChanged }) {
  const { data: options, loading: optLoading, error: optError } = useAsyncData(() => workflowApi.options(), [])
  const [selectedDocType, setDocType] = useState('')
  const [rules, setRules] = useState([])
  const [fields, setFields] = useState({ fields: [], suggested_fields: {} })
  const [dirty, setDirty] = useState(false)
  const [saving, setSaving] = useState(false)
  const [loadedFor, setLoadedFor] = useState('')
  const [usage, setUsage] = useState([])
  const [error, setError] = useState('')
  const [discardTarget, setDiscardTarget] = useState('')
  const [removeRuleIndex, setRemoveRuleIndex] = useState(null)

  const docType = selectedDocType || options?.document_types?.[0]?.name || ''
  const loadingRules = Boolean(docType) && loadedFor !== docType

  useEffect(() => {
    if (!docType) return undefined
    let alive = true
    Promise.all([workflowApi.matrix(docType), workflowApi.options(docType)])
      .then(([m, o]) => {
        if (!alive) return
        setRules(
          m.rules.map((r) => ({
            ...r,
            stages: r.stages.map((s) => ({ ...s, approver_role: s.approver_role || '', approver_user: s.approver_user || '' })),
          })),
        )
        setUsage(m.workflows_using_matrix.filter((w) => w.document_type === docType))
        setFields({ fields: (o.fields || []).filter((f) => f.numeric), suggested_fields: o.suggested_fields || {} })
        setDirty(false)
        setError('')
      })
      .catch((err) => alive && setError(err.message || 'Unable to load the approval matrix.'))
      .finally(() => alive && setLoadedFor(docType))
    return () => {
      alive = false
    }
  }, [docType])

  const update = (fn) => {
    setRules(fn)
    setDirty(true)
  }
  const setRule = (idx, key, value) => update((rs) => rs.map((r, i) => (i === idx ? { ...r, [key]: value } : r)))
  const setStage = (ri, si, key, value) =>
    update((rs) =>
      rs.map((r, i) => (i === ri ? { ...r, stages: r.stages.map((s, j) => (j === si ? { ...s, [key]: value } : s)) } : r)),
    )

  const defaultField = (basis = 'Amount') =>
    fields.suggested_fields[BASIS_DEFAULT_FIELD[basis]] || fields.fields[0]?.fieldname || ''

  const addRule = () =>
    update((rs) => [
      ...rs,
      { rule_name: '', basis: 'Amount', basis_field: defaultField(), min_value: 0, max_value: 0, enabled: 1, stages: [stage('')] },
    ])

  const save = async () => {
    const problems = []
    rules.forEach((r, idx) => {
      if (!String(r.rule_name || '').trim()) problems.push(`Rule ${idx + 1}: enter a rule name.`)
      if (!r.basis_field) problems.push(`Rule ${idx + 1}: select a compared numeric field.`)
      ;(r.stages || []).forEach((s, si) => {
        if (!String(s.stage_name || '').trim()) problems.push(`Rule ${idx + 1}, stage ${si + 1}: stage name is required.`)
        if (!s.approver_role && !s.approver_user)
          problems.push(`Rule ${idx + 1}, stage ${si + 1}: select an approver role or user.`)
      })
    })
    if (problems.length) {
      setError(problems[0])
      notify(problems[0], 'error')
      return
    }
    setSaving(true)
    setError('')
    try {
      const res = await workflowApi.saveMatrix(
        docType,
        rules.map((r, i) => ({ ...r, rule_order: (i + 1) * 10, stages: r.stages.map((s, j) => ({ ...s, sequence: j + 1 })) })),
      )
      setRules(res.rules)
      setDirty(false)
      notify(`Approval matrix for ${docType} saved.`, 'success')
      onChanged?.()
    } catch (err) {
      setError(err.message || 'Unable to save the approval matrix.')
      notify(err.message || 'Unable to save the approval matrix.', 'error')
    } finally {
      setSaving(false)
    }
  }

  if (optLoading) return <div className="nx-loading-box">Loading approval matrix…</div>
  if (optError) return <div className="nx-error-banner">{optError}</div>

  return (
    <section className="nx-card">
      <div className="nx-card-head">
        <div>
          <h2>Approval Matrix</h2>
          <p className="nx-muted">
            Route approvals by threshold. A workflow uses these rules when its stages are set to “Route by Approval Matrix”.
          </p>
        </div>
        <div className="nx-row-actions">
          <select
            className="nx-select"
            value={docType}
            onChange={(e) => {
              const nextDt = e.target.value
              if (dirty) {
                setDiscardTarget(nextDt)
                return
              }
              setDocType(nextDt)
            }}
            aria-label="Document type"
          >
            {(options?.document_types || []).map((d) => (
              <option key={d.name} value={d.name}>
                {d.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {usage.length ? (
        <div className="nx-wf-usage">
          Used by:{' '}
          {usage.map((w) => (
            <span key={w.name} className="nx-wf-usage-chip">
              {w.workflow_name} <StatusBadge status={w.status} />
            </span>
          ))}
        </div>
      ) : (
        <div className="nx-info-box">
          No workflow routes {docType} through the matrix yet. After saving rules, create a workflow for {docType} and
          choose “Route by Approval Matrix”.
        </div>
      )}

      {error ? <div className="nx-wf-errors" role="alert">{error}</div> : null}

      {loadingRules ? (
        <div className="nx-loading-box">Loading rules…</div>
      ) : fields.fields.length === 0 ? (
        <EmptyState
          title={`${docType} has no numeric fields`}
          description="The approval matrix compares a numeric field (amount, discount, credit flag) against thresholds."
        />
      ) : (
        <div className="nx-stack">
          {rules.length === 0 ? (
            <EmptyState
              title="No matrix rules"
              description="Add threshold rules, or start from an example tier structure and adapt it."
              action={
                <div className="nx-row-actions">
                  <button type="button" className="nx-btn" onClick={() => update(() => suggestedTiers(defaultField()))}>
                    Start from example tiers
                  </button>
                  <button type="button" className="nx-btn nx-btn-primary" onClick={addRule}>
                    Add Rule
                  </button>
                </div>
              }
            />
          ) : (
            rules.map((r, ri) => (
              <div key={`r-${ri}`} className={`nx-wf-rule${r.enabled ? '' : ' is-disabled'}`}>
                <div className="nx-wf-rule-head">
                  <input
                    type="text"
                    className="nx-flex-1"
                    value={r.rule_name}
                    placeholder="Rule name, e.g. Above 50,000"
                    onChange={(e) => setRule(ri, 'rule_name', e.target.value)}
                  />
                  <label className="nx-checkbox">
                    <input type="checkbox" checked={Boolean(r.enabled)} onChange={(e) => setRule(ri, 'enabled', e.target.checked ? 1 : 0)} />
                    <span>Enabled</span>
                  </label>
                  <button
                    type="button"
                    className="nx-btn nx-btn-sm nx-btn-danger"
                    onClick={() => setRemoveRuleIndex(ri)}
                  >
                    Remove
                  </button>
                </div>
                <div className="nx-wf-rule-grid">
                  <label className="nx-field">
                    <span>Basis</span>
                    <select
                      value={r.basis}
                      onChange={(e) => {
                        setRule(ri, 'basis', e.target.value)
                        if (BASIS_DEFAULT_FIELD[e.target.value]) setRule(ri, 'basis_field', defaultField(e.target.value))
                      }}
                    >
                      {options.matrix_bases.map((b) => (
                        <option key={b} value={b}>
                          {b}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="nx-field">
                    <span>Compared field</span>
                    <select value={r.basis_field} onChange={(e) => setRule(ri, 'basis_field', e.target.value)}>
                      <option value="">Select field…</option>
                      {fields.fields.map((f) => (
                        <option key={f.fieldname} value={f.fieldname}>
                          {f.label} ({f.fieldname})
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="nx-field">
                    <span>From value</span>
                    <input type="number" min={0} step="any" value={r.min_value} onChange={(e) => setRule(ri, 'min_value', e.target.value)} />
                  </label>
                  <label className="nx-field">
                    <span>To value (0 = no limit)</span>
                    <input type="number" min={0} step="any" value={r.max_value} onChange={(e) => setRule(ri, 'max_value', e.target.value)} />
                  </label>
                </div>
                <div className="nx-muted nx-wf-range">
                  Applies when {r.basis_field || 'the field'} is {formatAmount(r.min_value) === '—' ? '0' : formatAmount(r.min_value)}
                  {Number(r.max_value) ? ` – ${formatAmount(r.max_value)}` : ' or more'}
                </div>
                <div className="nx-wf-rule-stages">
                  {r.stages.map((s, si) => (
                    <div key={`s-${si}`} className="nx-wf-rule-stage">
                      <span className="nx-wf-stage-num">{si + 1}</span>
                      <input type="text" value={s.stage_name} placeholder="Stage name" onChange={(e) => setStage(ri, si, 'stage_name', e.target.value)} />
                      <select value={s.approver_role} onChange={(e) => setStage(ri, si, 'approver_role', e.target.value)}>
                        <option value="">Approver role…</option>
                        {options.roles.map((role) => (
                          <option key={role} value={role}>
                            {role}
                          </option>
                        ))}
                      </select>
                      <select value={s.approver_user} onChange={(e) => setStage(ri, si, 'approver_user', e.target.value)}>
                        <option value="">Any user with the role</option>
                        {options.users.map((u) => (
                          <option key={u.name} value={u.name}>
                            {u.full_name}
                          </option>
                        ))}
                      </select>
                      <input
                        type="number"
                        min={1}
                        value={s.min_approvals}
                        title="Minimum approvals"
                        onChange={(e) => setStage(ri, si, 'min_approvals', e.target.value)}
                      />
                      <button
                        type="button"
                        className="nx-btn nx-btn-sm nx-btn-danger"
                        disabled={r.stages.length === 1}
                        onClick={() => setRule(ri, 'stages', r.stages.filter((_, j) => j !== si))}
                        aria-label="Remove stage"
                      >
                        ✕
                      </button>
                    </div>
                  ))}
                  <button type="button" className="nx-btn nx-btn-sm" onClick={() => setRule(ri, 'stages', [...r.stages, stage('')])}>
                    + Add stage
                  </button>
                </div>
              </div>
            ))
          )}

          {rules.length || dirty ? (
            <div className="nx-wf-sticky-foot">
              <button type="button" className="nx-btn" onClick={addRule}>
                <Icon name="plus" size={14} /> Add Rule
              </button>
              <span className="nx-flex-1 nx-muted">{dirty ? 'Unsaved changes' : 'All changes saved'}</span>
              <button type="button" className="nx-btn nx-btn-primary" onClick={save} disabled={saving || !dirty}>
                {saving ? 'Saving…' : 'Save Matrix'}
              </button>
            </div>
          ) : null}
        </div>
      )}

      <ConfirmDialog
        open={Boolean(discardTarget)}
        title="Discard unsaved matrix changes"
        message={`Switching to ${discardTarget} will discard unsaved changes for ${docType}.`}
        confirmLabel="Discard & Switch"
        danger
        onConfirm={async () => {
          setDocType(discardTarget)
          setDiscardTarget('')
        }}
        onClose={() => setDiscardTarget('')}
      />

      <ConfirmDialog
        open={removeRuleIndex !== null}
        title="Remove matrix rule"
        message={`Remove "${rules[removeRuleIndex]?.rule_name || `Rule ${(removeRuleIndex ?? 0) + 1}`}" from the matrix draft? Click Save Matrix afterward to persist.`}
        confirmLabel="Remove Rule"
        danger
        onConfirm={async () => {
          const target = removeRuleIndex
          update((rs) => rs.filter((_, i) => i !== target))
          setRemoveRuleIndex(null)
        }}
        onClose={() => setRemoveRuleIndex(null)}
      />
    </section>
  )
}
