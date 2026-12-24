import { useEffect, useMemo, useState } from 'react'
import { Icon } from '../../components/Icons'
import { StatusBadge } from '../../components/StatusBadge'
import { workflowApi } from './workflowApi'

const ALL_ACTIONS = ['Approve', 'Reject', 'Request Changes', 'Delegate']
const LOCKED_ACTIONS = ['Approve', 'Reject']

const EMPTY_FORM = {
  workflow_name: '',
  description: '',
  module: '',
  document_type: '',
  trigger_event: 'On Submit',
  watch_field: '',
  condition_logic: 'All',
  amount_field: '',
  stage_source: 'Defined Stages',
  priority: 'Normal',
  allow_self_approval: 0,
  auto_proceed: 1,
  sla_hours: 24,
  reminder_interval_hours: 12,
  escalation_role: '',
  escalation_user: '',
  conditions: [],
  stages: [],
}

const newStage = (n) => ({
  stage_name: '',
  sequence: n,
  approver_role: '',
  approver_user: '',
  min_approvals: 1,
  allowed_actions: [...ALL_ACTIONS],
  sla_hours: 0,
  escalation_role: '',
  escalation_user: '',
})

function validateForActivation(form) {
  const errors = []
  if (!form.workflow_name.trim()) errors.push('Workflow name is required.')
  if (!form.document_type) errors.push('Choose a document type.')
  if (!form.trigger_event) errors.push('Choose a workflow trigger.')
  if (form.trigger_event === 'On Value Change' && !form.watch_field)
    errors.push('Choose the field whose change needs approval.')
  form.conditions.forEach((c, i) => {
    if (!c.fieldname) errors.push(`Condition ${i + 1}: choose a document field.`)
    if (!['is set', 'is not set'].includes(c.operator) && String(c.value ?? '').trim() === '')
      errors.push(`Condition ${i + 1}: enter a value.`)
  })
  if (form.stage_source === 'Defined Stages') {
    if (!form.stages.length) errors.push('Add at least one approval stage.')
    form.stages.forEach((s, i) => {
      if (!s.stage_name.trim()) errors.push(`Stage ${i + 1}: stage name is required.`)
      if (!s.approver_role && !s.approver_user)
        errors.push(`Stage ${i + 1}: choose an approver role or a specific approver.`)
      if (Number(s.min_approvals) < 1) errors.push(`Stage ${i + 1}: minimum approvals must be at least 1.`)
    })
  }
  return errors
}

export function WorkflowBuilder({ name, readOnly = false, onClose, notify }) {
  const [form, setForm] = useState(EMPTY_FORM)
  const [status, setStatus] = useState('Draft')
  const [options, setOptions] = useState(null)
  const [fieldOptions, setFieldOptions] = useState({ fields: [], suggested_fields: {} })
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [errors, setErrors] = useState([])
  const [saving, setSaving] = useState(false)
  const [editing, setEditing] = useState(!readOnly)

  useEffect(() => {
    let alive = true
    Promise.all([workflowApi.options(), name ? workflowApi.definition(name) : Promise.resolve(null)])
      .then(([opts, def]) => {
        if (!alive) return
        setOptions(opts)
        if (def) {
          setStatus(def.status)
          setForm({
            ...EMPTY_FORM,
            ...Object.fromEntries(Object.entries(def).map(([k, v]) => [k, v ?? EMPTY_FORM[k] ?? ''])),
            conditions: def.conditions || [],
            stages: (def.stages || []).map((s) => ({
              ...newStage(s.sequence),
              ...Object.fromEntries(Object.entries(s).map(([k, v]) => [k, v ?? ''])),
            })),
          })
        } else {
          const first = opts.document_types[0]
          setForm({
            ...EMPTY_FORM,
            document_type: first?.name || '',
            module: first?.module || 'General',
            trigger_event: first?.submittable ? 'On Submit' : 'On Value Change',
            stages: [newStage(1)],
          })
        }
        setLoading(false)
      })
      .catch((err) => {
        if (!alive) return
        setLoadError(err.message || 'Unable to load workflow.')
        setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [name])

  useEffect(() => {
    if (!form.document_type) return
    let alive = true
    workflowApi
      .options(form.document_type)
      .then((res) => {
        if (alive) setFieldOptions({ fields: res.fields || [], suggested_fields: res.suggested_fields || {} })
      })
      .catch(() => {
        if (alive) setFieldOptions({ fields: [], suggested_fields: {} })
      })
    return () => {
      alive = false
    }
  }, [form.document_type])

  const docMeta = useMemo(
    () => options?.document_types.find((d) => d.name === form.document_type),
    [options, form.document_type],
  )
  const numericFields = fieldOptions.fields.filter((f) => f.numeric)
  const disabled = !editing || saving

  const set = (key, value) => setForm((f) => ({ ...f, [key]: value }))

  const changeDocType = (dt) => {
    const meta = options.document_types.find((d) => d.name === dt)
    setForm((f) => ({
      ...f,
      document_type: dt,
      module: meta?.module || f.module,
      trigger_event: meta?.submittable ? f.trigger_event : 'On Value Change',
      watch_field: '',
      amount_field: '',
      conditions: [],
    }))
  }

  const setStage = (idx, key, value) =>
    setForm((f) => ({ ...f, stages: f.stages.map((s, i) => (i === idx ? { ...s, [key]: value } : s)) }))

  const moveStage = (idx, delta) =>
    setForm((f) => {
      const stages = [...f.stages]
      const target = idx + delta
      if (target < 0 || target >= stages.length) return f
      ;[stages[idx], stages[target]] = [stages[target], stages[idx]]
      return { ...f, stages: stages.map((s, i) => ({ ...s, sequence: i + 1 })) }
    })

  const removeStage = (idx) =>
    setForm((f) => ({
      ...f,
      stages: f.stages.filter((_, i) => i !== idx).map((s, i) => ({ ...s, sequence: i + 1 })),
    }))

  const toggleAction = (idx, action) =>
    setForm((f) => ({
      ...f,
      stages: f.stages.map((s, i) => {
        if (i !== idx) return s
        const has = s.allowed_actions.includes(action)
        return {
          ...s,
          allowed_actions: has
            ? s.allowed_actions.filter((a) => a !== action)
            : ALL_ACTIONS.filter((a) => a === action || s.allowed_actions.includes(a)),
        }
      }),
    }))

  const setCondition = (idx, key, value) =>
    setForm((f) => ({
      ...f,
      conditions: f.conditions.map((c, i) => {
        if (i !== idx) return c
        const next = { ...c, [key]: value }
        if (key === 'condition_field' && value !== 'Custom Field') {
          next.fieldname = fieldOptions.suggested_fields[value] || ''
        }
        return next
      }),
    }))

  const addCondition = () =>
    setForm((f) => ({
      ...f,
      conditions: [
        ...f.conditions,
        {
          condition_field: 'Order Amount',
          fieldname: fieldOptions.suggested_fields['Order Amount'] || '',
          operator: '>',
          value: '',
        },
      ],
    }))

  const payload = () => ({
    ...form,
    stages: form.stages.map((s, i) => ({ ...s, sequence: i + 1 })),
  })

  const save = async (activate) => {
    const problems = activate ? validateForActivation(form) : form.workflow_name.trim() ? [] : ['Workflow name is required.']
    setErrors(problems)
    if (problems.length) {
      notify('Please fix the highlighted issues.', 'error')
      return
    }
    setSaving(true)
    try {
      const res = name
        ? await workflowApi.update(name, payload(), activate)
        : await workflowApi.create(payload(), activate)
      notify(
        res.status === 'Active'
          ? `Workflow "${res.workflow_name}" is active.`
          : `Workflow "${res.workflow_name}" saved as ${res.status.toLowerCase()}.`,
        'success',
      )
      onClose(true)
    } catch (err) {
      setErrors([err.message || 'Unable to save workflow.'])
      notify(err.message || 'Unable to save workflow.', 'error')
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <div className="nx-loading-box">Loading workflow builder…</div>
  if (loadError)
    return (
      <div className="nx-error-banner">
        <span>{loadError}</span>
        <button type="button" className="nx-btn" onClick={() => onClose(false)}>
          Back
        </button>
      </div>
    )

  const roleSelect = (value, onChange, placeholder = 'Select role…') => (
    <select value={value || ''} onChange={(e) => onChange(e.target.value)} disabled={disabled}>
      <option value="">{placeholder}</option>
      {options.roles.map((r) => (
        <option key={r} value={r}>
          {r}
        </option>
      ))}
    </select>
  )
  const userSelect = (value, onChange, placeholder = 'Any user with the role') => (
    <select value={value || ''} onChange={(e) => onChange(e.target.value)} disabled={disabled}>
      <option value="">{placeholder}</option>
      {options.users.map((u) => (
        <option key={u.name} value={u.name}>
          {u.full_name}
        </option>
      ))}
    </select>
  )

  return (
    <div className="nx-stack">
      <div className="nx-wf-builder-head">
        <button type="button" className="nx-btn nx-btn-sm" onClick={() => onClose(false)}>
          ← Back to workflows
        </button>
        <div className="nx-flex-1">
          <h2>{name ? form.workflow_name || name : 'Create Workflow'}</h2>
          <p className="nx-muted">
            {name ? `${name} · ` : ''}
            Approvals are enforced on the server for every {form.document_type || 'document'}.
          </p>
        </div>
        {name ? <StatusBadge status={status} /> : null}
        {!editing ? (
          <button type="button" className="nx-btn nx-btn-primary" onClick={() => setEditing(true)}>
            Edit
          </button>
        ) : null}
      </div>

      {errors.length ? (
        <div className="nx-wf-errors" role="alert">
          <strong>Before this workflow can be saved:</strong>
          <ul>
            {errors.map((e) => (
              <li key={e}>{e}</li>
            ))}
          </ul>
        </div>
      ) : null}

      <section className="nx-card">
        <div className="nx-card-head">
          <div>
            <h2>Basic Information</h2>
            <p className="nx-muted">What the workflow governs and when it starts.</p>
          </div>
        </div>
        <div className="nx-form">
          <div className="nx-form-grid">
            <label className="nx-field">
              <span>Workflow Name *</span>
              <input
                type="text"
                value={form.workflow_name}
                onChange={(e) => set('workflow_name', e.target.value)}
                disabled={disabled}
                placeholder="e.g. Purchase Order Approval"
              />
            </label>
            <label className="nx-field">
              <span>Status</span>
              <input type="text" value={name ? status : 'Draft (until activated)'} disabled />
            </label>
            <label className="nx-field">
              <span>Document Type *</span>
              <select value={form.document_type} onChange={(e) => changeDocType(e.target.value)} disabled={disabled || Boolean(name && status === 'Active')}>
                {options.document_types.map((d) => (
                  <option key={d.name} value={d.name}>
                    {d.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="nx-field">
              <span>Module</span>
              <select value={form.module} onChange={(e) => set('module', e.target.value)} disabled={disabled}>
                {options.modules.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </label>
            <label className="nx-field">
              <span>Workflow Trigger *</span>
              <select value={form.trigger_event} onChange={(e) => set('trigger_event', e.target.value)} disabled={disabled}>
                {options.triggers.map((t) => (
                  <option
                    key={t.value}
                    value={t.value}
                    disabled={t.value !== 'On Value Change' && !docMeta?.submittable}
                  >
                    {t.value}
                  </option>
                ))}
              </select>
              <small className="nx-muted">
                {options.triggers.find((t) => t.value === form.trigger_event)?.hint}
                {!docMeta?.submittable ? ` ${form.document_type} is not submittable, so only On Value Change applies.` : ''}
              </small>
            </label>
            {form.trigger_event === 'On Value Change' ? (
              <label className="nx-field">
                <span>Watched Field *</span>
                <select value={form.watch_field || ''} onChange={(e) => set('watch_field', e.target.value)} disabled={disabled}>
                  <option value="">Select field…</option>
                  {fieldOptions.fields.map((f) => (
                    <option key={f.fieldname} value={f.fieldname}>
                      {f.label} ({f.fieldname})
                    </option>
                  ))}
                </select>
              </label>
            ) : (
              <label className="nx-field">
                <span>Amount Field</span>
                <select value={form.amount_field || ''} onChange={(e) => set('amount_field', e.target.value)} disabled={disabled}>
                  <option value="">None</option>
                  {numericFields.map((f) => (
                    <option key={f.fieldname} value={f.fieldname}>
                      {f.label} ({f.fieldname})
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
          <label className="nx-field">
            <span>Description</span>
            <textarea
              rows={2}
              value={form.description || ''}
              onChange={(e) => set('description', e.target.value)}
              disabled={disabled}
              placeholder="When should this approval apply and why?"
            />
          </label>
        </div>
      </section>

      <section className="nx-card">
        <div className="nx-card-head">
          <div>
            <h2>Conditions</h2>
            <p className="nx-muted">
              The workflow applies only when these hold. With no conditions it applies to every{' '}
              {form.document_type}.
            </p>
          </div>
          <div className="nx-row-actions">
            <select
              className="nx-select"
              value={form.condition_logic}
              onChange={(e) => set('condition_logic', e.target.value)}
              disabled={disabled}
              aria-label="Condition logic"
            >
              <option value="All">Match all</option>
              <option value="Any">Match any</option>
            </select>
            <button type="button" className="nx-btn nx-btn-sm" onClick={addCondition} disabled={disabled}>
              + Add Condition
            </button>
          </div>
        </div>
        {form.conditions.length === 0 ? (
          <p className="nx-muted">No conditions — every document of this type requires approval.</p>
        ) : (
          <div className="nx-stack">
            {form.conditions.map((c, idx) => (
              <div key={`c-${idx}`} className="nx-wf-condition-row">
                <select value={c.condition_field} onChange={(e) => setCondition(idx, 'condition_field', e.target.value)} disabled={disabled}>
                  {options.condition_fields.map((cf) => (
                    <option key={cf} value={cf}>
                      {cf}
                    </option>
                  ))}
                </select>
                <select value={c.fieldname} onChange={(e) => setCondition(idx, 'fieldname', e.target.value)} disabled={disabled}>
                  <option value="">Document field…</option>
                  {fieldOptions.fields.map((f) => (
                    <option key={f.fieldname} value={f.fieldname}>
                      {f.label} ({f.fieldname})
                    </option>
                  ))}
                </select>
                <select value={c.operator} onChange={(e) => setCondition(idx, 'operator', e.target.value)} disabled={disabled}>
                  {options.operators.map((op) => (
                    <option key={op} value={op}>
                      {op}
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  value={c.value ?? ''}
                  onChange={(e) => setCondition(idx, 'value', e.target.value)}
                  disabled={disabled || ['is set', 'is not set'].includes(c.operator)}
                  placeholder={['in', 'not in'].includes(c.operator) ? 'a, b, c' : 'Value'}
                />
                <button
                  type="button"
                  className="nx-btn nx-btn-sm nx-btn-danger"
                  onClick={() => setForm((f) => ({ ...f, conditions: f.conditions.filter((_, i) => i !== idx) }))}
                  disabled={disabled}
                  aria-label="Remove condition"
                >
                  ✕
                </button>
                {c.condition_field !== 'Custom Field' && !fieldOptions.suggested_fields[c.condition_field] ? (
                  <small className="nx-muted nx-wf-span">
                    {form.document_type} has no standard field for {c.condition_field}; pick one manually.
                  </small>
                ) : null}
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="nx-card">
        <div className="nx-card-head">
          <div>
            <h2>Approval Stages</h2>
            <p className="nx-muted">
              Stages run sequentially (1 → N); multiple role/user approvers within a stage act in parallel until
              Minimum Approvals is met.
            </p>
          </div>
          <div className="nx-row-actions">
            <select
              className="nx-select"
              value={form.stage_source}
              onChange={(e) => set('stage_source', e.target.value)}
              disabled={disabled}
              aria-label="Stage source"
            >
              <option value="Defined Stages">Stages defined here</option>
              <option value="Approval Matrix">Route by Approval Matrix</option>
            </select>
            {form.stage_source === 'Defined Stages' ? (
              <button
                type="button"
                className="nx-btn nx-btn-sm nx-btn-primary"
                onClick={() => setForm((f) => ({ ...f, stages: [...f.stages, newStage(f.stages.length + 1)] }))}
                disabled={disabled}
              >
                <Icon name="plus" size={14} /> Add Stage
              </button>
            ) : null}
          </div>
        </div>

        {form.stage_source === 'Approval Matrix' ? (
          <div className="nx-info-box">
            Stages are chosen from the <strong>Approval Matrix</strong> rules for {form.document_type}, based on
            the document&apos;s threshold value. Configure them in the Approval Matrix tab before activating.
          </div>
        ) : form.stages.length === 0 ? (
          <p className="nx-muted">No stages yet. Add the first approval stage.</p>
        ) : (
          <ol className="nx-wf-stage-editor">
            {form.stages.map((s, idx) => (
              <li key={`s-${idx}`} className="nx-wf-stage-card">
                <div className="nx-wf-stage-card-head">
                  <span className="nx-wf-stage-num">{idx + 1}</span>
                  <input
                    type="text"
                    className="nx-flex-1"
                    value={s.stage_name}
                    onChange={(e) => setStage(idx, 'stage_name', e.target.value)}
                    disabled={disabled}
                    placeholder="Stage name, e.g. Department Manager"
                  />
                  <div className="nx-row-actions">
                    <button type="button" className="nx-btn nx-btn-sm" onClick={() => moveStage(idx, -1)} disabled={disabled || idx === 0} aria-label="Move stage up">
                      ↑
                    </button>
                    <button
                      type="button"
                      className="nx-btn nx-btn-sm"
                      onClick={() => moveStage(idx, 1)}
                      disabled={disabled || idx === form.stages.length - 1}
                      aria-label="Move stage down"
                    >
                      ↓
                    </button>
                    <button type="button" className="nx-btn nx-btn-sm nx-btn-danger" onClick={() => removeStage(idx)} disabled={disabled}>
                      Remove
                    </button>
                  </div>
                </div>
                <div className="nx-wf-stage-grid">
                  <label className="nx-field">
                    <span>Approver Role</span>
                    {roleSelect(s.approver_role, (v) => setStage(idx, 'approver_role', v))}
                  </label>
                  <label className="nx-field">
                    <span>Specific Approver (optional)</span>
                    {userSelect(s.approver_user, (v) => setStage(idx, 'approver_user', v))}
                  </label>
                  <label className="nx-field">
                    <span>Minimum Approvals</span>
                    <input
                      type="number"
                      min={1}
                      value={s.min_approvals}
                      onChange={(e) => setStage(idx, 'min_approvals', e.target.value)}
                      disabled={disabled}
                    />
                  </label>
                  <label className="nx-field">
                    <span>SLA (hours, 0 = default)</span>
                    <input
                      type="number"
                      min={0}
                      value={s.sla_hours}
                      onChange={(e) => setStage(idx, 'sla_hours', e.target.value)}
                      disabled={disabled}
                    />
                  </label>
                  <label className="nx-field">
                    <span>Escalate to Role</span>
                    {roleSelect(s.escalation_role, (v) => setStage(idx, 'escalation_role', v), 'Workflow default')}
                  </label>
                  <label className="nx-field">
                    <span>Escalate to User</span>
                    {userSelect(s.escalation_user, (v) => setStage(idx, 'escalation_user', v), 'Workflow default')}
                  </label>
                </div>
                <div className="nx-wf-actions-row">
                  <span className="nx-muted">Decision options:</span>
                  {ALL_ACTIONS.map((a) => (
                    <label key={a} className="nx-checkbox">
                      <input
                        type="checkbox"
                        checked={s.allowed_actions.includes(a)}
                        disabled={disabled || LOCKED_ACTIONS.includes(a)}
                        onChange={() => toggleAction(idx, a)}
                      />
                      <span>{a}</span>
                    </label>
                  ))}
                </div>
              </li>
            ))}
          </ol>
        )}
      </section>

      <section className="nx-card">
        <div className="nx-card-head">
          <div>
            <h2>Rules &amp; Escalation</h2>
            <p className="nx-muted">Overdue approvals are escalated, never approved automatically.</p>
          </div>
        </div>
        <div className="nx-form">
          <div className="nx-form-grid nx-form-grid-3">
            <label className="nx-field">
              <span>Priority</span>
              <select value={form.priority} onChange={(e) => set('priority', e.target.value)} disabled={disabled}>
                {options.priorities.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </label>
            <label className="nx-field">
              <span>Default SLA (hours)</span>
              <input type="number" min={0} value={form.sla_hours} onChange={(e) => set('sla_hours', e.target.value)} disabled={disabled} />
            </label>
            <label className="nx-field">
              <span>Reminder Interval (hours)</span>
              <input
                type="number"
                min={0}
                value={form.reminder_interval_hours}
                onChange={(e) => set('reminder_interval_hours', e.target.value)}
                disabled={disabled}
              />
            </label>
            <label className="nx-field">
              <span>Escalation Role</span>
              {roleSelect(form.escalation_role, (v) => set('escalation_role', v), 'None')}
            </label>
            <label className="nx-field">
              <span>Escalation User</span>
              {userSelect(form.escalation_user, (v) => set('escalation_user', v), 'None')}
            </label>
          </div>
          <div className="nx-checkbox-row">
            <label className="nx-checkbox">
              <input
                type="checkbox"
                checked={Boolean(Number(form.auto_proceed))}
                onChange={(e) => set('auto_proceed', e.target.checked ? 1 : 0)}
                disabled={disabled}
              />
              <span>Proceed automatically once fully approved (submit document / apply change)</span>
            </label>
            <label className="nx-checkbox">
              <input
                type="checkbox"
                checked={Boolean(Number(form.allow_self_approval))}
                onChange={(e) => set('allow_self_approval', e.target.checked ? 1 : 0)}
                disabled={disabled}
              />
              <span>Allow requesters to approve their own transactions</span>
            </label>
          </div>
        </div>
      </section>

      {editing ? (
        <div className="nx-wf-sticky-foot">
          <button type="button" className="nx-btn" onClick={() => onClose(false)} disabled={saving}>
            Cancel
          </button>
          {status === 'Active' ? (
            <button type="button" className="nx-btn nx-btn-primary" onClick={() => save(true)} disabled={saving}>
              {saving ? 'Saving…' : 'Save Changes'}
            </button>
          ) : (
            <>
              <button type="button" className="nx-btn" onClick={() => save(false)} disabled={saving}>
                {saving ? 'Saving…' : status === 'Inactive' ? 'Save (keep inactive)' : 'Save as Draft'}
              </button>
              <button type="button" className="nx-btn nx-btn-primary" onClick={() => save(true)} disabled={saving}>
                {saving ? 'Saving…' : status === 'Inactive' ? 'Save & Reactivate' : 'Activate Workflow'}
              </button>
            </>
          )}
        </div>
      ) : null}
    </div>
  )
}
