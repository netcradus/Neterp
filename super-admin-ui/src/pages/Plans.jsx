
import { useEffect, useMemo, useState } from 'react'
import { apiGet, apiPost } from '../services/api'
import './Plans.css'

const emptyPlan = {
  name: '', description: '', users: 3, storage: 2,
  chat: false, custom: false, active: true,
  monthly: '', quarterly: '', halfYearly: '', yearly: '',
}

const emptyAddon = {
  name: '', unit: '', price: '', availability: 'All plans',
}

const money = value =>
  value === '' || value === null || value === undefined
    ? 'Custom'
    : `₹${Number(value).toLocaleString('en-IN')}`

export default function Plans() {
  const [plans, setPlans] = useState([])
  const [addons, setAddons] = useState([])

  const [planModal, setPlanModal] = useState(false)
  const [planId, setPlanId] = useState(null)
  const [planForm, setPlanForm] = useState(emptyPlan)
  const [planError, setPlanError] = useState('')

  const [addonModal, setAddonModal] = useState(false)
  const [addonId, setAddonId] = useState(null)
  const [addonForm, setAddonForm] = useState(emptyAddon)
  const [addonError, setAddonError] = useState('')


  const unwrap = response => response?.data ?? response
  const toPlan = p => ({
    id: p.name,
    code: p.plan_code,
    name: p.plan_name,
    description: p.description || '',
    users: p.custom_pricing ? 'Custom' : Number(p.user_limit),
    storage: p.custom_pricing ? 'Custom' : Number(p.storage_limit_gb),
    sectors: p.sector_limit,
    chat: !!Number(p.allow_chat),
    custom: !!Number(p.custom_pricing),
    branding: !!Number(p.allow_custom_branding),
    active: !!Number(p.enabled),
    monthly: p.custom_pricing ? '' : String(p.monthly_price ?? ''),
    quarterly: p.custom_pricing ? '' : String(p.quarterly_price ?? ''),
    halfYearly: p.custom_pricing ? '' : String(p.half_yearly_price ?? ''),
    yearly: p.custom_pricing ? '' : String(p.yearly_price ?? ''),
  })
  const toAddon = a => ({
    id: a.name, name: a.addon_name, unit: a.unit,
    price: a.price, availability: a.availability,
  })
  const loadPlans = async () => {
    const response = await apiGet('list_plans')
    setPlans((unwrap(response) || []).map(toPlan))
  }
  const loadAddons = async () => {
    const response = await apiGet('list_addons')
    setAddons((unwrap(response) || []).map(toAddon))
  }
  useEffect(() => {
    loadPlans().catch(error => setPlanError(error.message || 'Unable to load plans.'))
    loadAddons().catch(error => setAddonError(error.message || 'Unable to load add-ons.'))
  }, [])

  const activeCount = useMemo(
    () => plans.filter(plan => plan.active).length,
    [plans]
  )

  const openNewPlan = () => {
    setPlanId(null)
    setPlanForm({ ...emptyPlan })
    setPlanError('')
    setPlanModal(true)
  }

  const openEditPlan = plan => {
    setPlanId(plan.id)
    setPlanForm({ ...plan })
    setPlanError('')
    setPlanModal(true)
  }

  const updatePlanField = event => {
    const { name, value, type, checked } = event.target
    setPlanForm(previous => ({
      ...previous,
      [name]: type === 'checkbox' ? checked : value,
    }))
  }


  const savePlan = async event => {
    event.preventDefault()
    const name = planForm.name.trim()
    if (!name) {
      setPlanError('Please enter a plan name.')
      return
    }
    try {
      const code = planForm.code || name.toUpperCase().replace(/[^A-Z0-9]+/g, '-').replace(/^-|-$/g, '')
      const payload = {
        plan_code: code,
        description: planForm.description,
        user_limit: planForm.users === 'Custom' ? 0 : Number(planForm.users),
        storage_limit_gb: planForm.storage === 'Custom' ? 0 : Number(planForm.storage),
        sector_limit: planForm.sectors ?? 1,
        allow_chat: planForm.chat ? 1 : 0,
        allow_custom_branding: planForm.branding ? 1 : 0,
        enabled: planForm.active ? 1 : 0,
        custom_pricing: planForm.custom ? 1 : 0,
        monthly_price: Number(planForm.monthly || 0),
        quarterly_price: Number(planForm.quarterly || 0),
        half_yearly_price: Number(planForm.halfYearly || 0),
        yearly_price: Number(planForm.yearly || 0),
      }
      if (planId !== null) {
        await apiPost('update_plan', { name: planId, payload: JSON.stringify(payload) })
      } else {
        await apiPost('create_plan', { payload: JSON.stringify({ ...payload, plan_name: name }) })
      }
      await loadPlans()
      setPlanModal(false)
    } catch (error) {
      setPlanError(error.message || 'Unable to save plan.')
    }
  }

  const deletePlan = async () => {
    if (planId === null || !window.confirm('Delete this plan?')) return
    try {
      await apiPost('delete_plan', { name: planId })
      await loadPlans()
      setPlanModal(false)
    } catch (error) {
      setPlanError(error.message || 'Unable to delete plan.')
    }
  }

  const openNewAddon = () => {
    setAddonId(null)
    setAddonForm({ ...emptyAddon })
    setAddonError('')
    setAddonModal(true)
  }

  const openEditAddon = addon => {
    setAddonId(addon.id)
    setAddonForm({ ...addon })
    setAddonError('')
    setAddonModal(true)
  }

  const updateAddonField = event => {
    const { name, value } = event.target
    setAddonForm(previous => ({ ...previous, [name]: value }))
  }


  const saveAddon = async event => {
    event.preventDefault()
    if (!addonForm.name.trim() || !addonForm.unit.trim()) {
      setAddonError('Please enter the add-on name and unit.')
      return
    }
    if (addonForm.price === '' || Number(addonForm.price) < 0) {
      setAddonError('Please enter a valid price.')
      return
    }
    try {
      const payload = {
        addon_name: addonForm.name.trim(),
        unit: addonForm.unit.trim(),
        price: Number(addonForm.price),
        availability: addonForm.availability,
      }
      await apiPost('save_addon', { name: addonId || undefined, payload: JSON.stringify(payload) })
      await loadAddons()
      setAddonModal(false)
    } catch (error) {
      setAddonError(error.message || 'Unable to save add-on.')
    }
  }

  const deleteAddon = async () => {
    if (addonId === null || !window.confirm('Delete this add-on?')) return
    try {
      await apiPost('delete_addon', { name: addonId })
      await loadAddons()
      setAddonModal(false)
    } catch (error) {
      setAddonError(error.message || 'Unable to delete add-on.')
    }
  }

  const togglePlan = async id => {
    const plan = plans.find(p => p.id === id)
    if (!plan) return
    try {
      await apiPost('update_plan', { name: id, payload: JSON.stringify({ enabled: plan.active ? 0 : 1 }) })
      await loadPlans()
    } catch (error) {
      window.alert(error.message || 'Unable to update plan.')
    }
  }

  return (
    <div className="sa-plans-page">
      <header className="sa-plans-heading">
        <div>
          <span className="sa-eyebrow">PLATFORM MANAGEMENT</span>
          <h1>Plans & Pricing</h1>
          <p>Manage subscription plans, pricing and additional services.</p>
        </div>
        <button className="sa-primary-button" onClick={openNewPlan}>
          ＋ New Plan
        </button>
      </header>

      <div className="sa-plan-summary">
        <div className="sa-plan-summary-card">
          <span>Total Plans</span>
          <strong>{plans.length}</strong>
          <small>Configured subscription plans</small>
        </div>
        <div className="sa-plan-summary-card">
          <span>Active Plans</span>
          <strong>{activeCount}</strong>
          <small>Currently enabled plans</small>
        </div>
        <div className="sa-plan-summary-card">
          <span>Additional Services</span>
          <strong>{addons.length}</strong>
          <small>Available add-ons</small>
        </div>
      </div>

      <section className="sa-plan-section">
        <div className="sa-section-heading">
          <div>
            <h2>Subscription Plans</h2>
            <p>Plan features and all available billing prices.</p>
          </div>
        </div>

        <div className="sa-plan-cards">
          {plans.map(plan => (
            <article className="sa-plan-card" key={plan.id}>
              <div className="sa-plan-card-top">
                <div>
                  <h3>{plan.name}</h3>
                  <span className={plan.active ? 'sa-status-active' : 'sa-status-inactive'}>
                    {plan.active ? 'Active' : 'Inactive'}
                  </span>
                </div>
                <button
                  type="button"
                  className="sa-plan-edit-icon"
                  title={`Edit ${plan.name}`}
                  aria-label={`Edit ${plan.name}`}
                  onClick={() => openEditPlan(plan)}
                >
                  ✎
                </button>
              </div>

              <p className="sa-plan-description">{plan.description}</p>

              <div className="sa-plan-features">
                <div><span>Users</span><strong>{plan.users}</strong></div>
                <div><span>Storage</span><strong>{plan.storage === 'Custom' ? 'Custom' : `${plan.storage} GB`}</strong></div>
                <div><span>Chat</span><strong>{plan.chat ? 'Included' : 'Not included'}</strong></div>
              </div>

              <div className="sa-card-pricing">
                <h4>Subscription Pricing</h4>
                <div><span>1 Month</span><strong>{money(plan.monthly)}</strong></div>
                <div><span>3 Months</span><strong>{money(plan.quarterly)}</strong></div>
                <div><span>6 Months</span><strong>{money(plan.halfYearly)}</strong></div>
                <div><span>12 Months</span><strong>{money(plan.yearly)}</strong></div>
              </div>
            </article>
          ))}
        </div>

        {plans.length === 0 && (
          <div className="sa-empty-cell">No plans created yet.</div>
        )}
      </section>

      <section className="sa-plan-section">
        <div className="sa-section-heading sa-addon-heading">
          <div>
            <h2>Additional Services & Add-ons</h2>
            <p>Add and manage optional services for subscription plans.</p>
          </div>
          <button className="sa-primary-button" onClick={openNewAddon}>
            ＋ Add New Add-on
          </button>
        </div>

        <div className="sa-plan-table-wrap">
          <table className="sa-plan-table sa-addon-table">
            <thead>
              <tr>
                <th>Add-on</th>
                <th>Unit</th>
                <th>Price</th>
                <th>Available For</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {addons.map(addon => (
                <tr key={addon.id}>
                  <td><strong>{addon.name}</strong></td>
                  <td>{addon.unit}</td>
                  <td>{money(addon.price)}</td>
                  <td>{addon.availability}</td>
                  <td>
                    <div className="sa-addon-actions">
                      <button
                        type="button"
                        className="sa-table-edit-button"
                        onClick={() => openEditAddon(addon)}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="sa-addon-delete"
                        onClick={() => {
                          if (window.confirm(`Delete ${addon.name}?`)) {
                            setAddons(previous => previous.filter(item => item.id !== addon.id))
                          }
                        }}
                      >
                        Delete
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
              {addons.length === 0 && (
                <tr><td colSpan="5" className="sa-empty-cell">No add-ons created yet.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {planModal && (
        <div className="sa-modal-backdrop" onMouseDown={e => {
          if (e.target === e.currentTarget) setPlanModal(false)
        }}>
          <form className="sa-plan-modal" onSubmit={savePlan}>
            <div className="sa-plan-modal-header">
              <div>
                <span className="sa-eyebrow">PLAN CONFIGURATION</span>
                <h2>{planId !== null ? 'Edit Plan' : 'Create New Plan'}</h2>
                <p>Configure plan details, limits, features and prices.</p>
              </div>
              <button type="button" className="sa-modal-close" onClick={() => setPlanModal(false)}>×</button>
            </div>

            <div className="sa-plan-modal-body">
              {planError && <div className="sa-plan-error">{planError}</div>}

              <h3>Basic Information</h3>
              <div className="sa-plan-form-grid">
                <label className="sa-field-full">Plan Name
                  <input name="name" value={planForm.name} onChange={updatePlanField} required />
                </label>
                <label className="sa-field-full">Description
                  <textarea name="description" rows="3" value={planForm.description} onChange={updatePlanField} />
                </label>
                <label>User Limit
                  <select value={planForm.users === 'Custom' ? 'Custom' : 'Limited'} onChange={e => setPlanForm(p => ({ ...p, users: e.target.value === 'Custom' ? 'Custom' : 3 }))}>
                    <option value="Limited">Limited</option>
                    <option value="Custom">Custom</option>
                  </select>
                </label>
                {planForm.users !== 'Custom' && (
                  <label>Number of Users
                    <input name="users" type="number" min="1" value={planForm.users} onChange={updatePlanField} />
                  </label>
                )}
                <label>Storage Limit
                  <select value={planForm.storage === 'Custom' ? 'Custom' : 'Limited'} onChange={e => setPlanForm(p => ({ ...p, storage: e.target.value === 'Custom' ? 'Custom' : 2 }))}>
                    <option value="Limited">Limited</option>
                    <option value="Custom">Custom</option>
                  </select>
                </label>
                {planForm.storage !== 'Custom' && (
                  <label>Storage (GB)
                    <input name="storage" type="number" min="0" step="0.5" value={planForm.storage} onChange={updatePlanField} />
                  </label>
                )}
              </div>

              <h3>Features</h3>
              <div className="sa-plan-checkboxes">
                <label><input type="checkbox" name="chat" checked={!!planForm.chat} onChange={updatePlanField} /> Enable Chat</label>
                <label><input type="checkbox" name="custom" checked={!!planForm.custom} onChange={updatePlanField} /> Custom Pricing</label>
                <label><input type="checkbox" name="active" checked={!!planForm.active} onChange={updatePlanField} /> Plan Active</label>
              </div>

              <h3>Subscription Rates</h3>
              <div className="sa-plan-form-grid">
                <label>1 Month (₹)<input name="monthly" type="number" min="0" value={planForm.monthly} onChange={updatePlanField} disabled={planForm.custom} /></label>
                <label>3 Months (₹)<input name="quarterly" type="number" min="0" value={planForm.quarterly} onChange={updatePlanField} disabled={planForm.custom} /></label>
                <label>6 Months (₹)<input name="halfYearly" type="number" min="0" value={planForm.halfYearly} onChange={updatePlanField} disabled={planForm.custom} /></label>
                <label>12 Months (₹)<input name="yearly" type="number" min="0" value={planForm.yearly} onChange={updatePlanField} disabled={planForm.custom} /></label>
              </div>
            </div>

            <div className="sa-plan-modal-footer">
              {planId !== null && <button type="button" className="sa-delete-button" onClick={deletePlan}>Delete Plan</button>}
              <div className="sa-modal-footer-right">
                <button type="button" className="sa-cancel-button" onClick={() => setPlanModal(false)}>Cancel</button>
                <button type="submit" className="sa-primary-button">{planId !== null ? 'Save Changes' : 'Create Plan'}</button>
              </div>
            </div>
          </form>
        </div>
      )}

      {addonModal && (
        <div className="sa-modal-backdrop" onMouseDown={e => {
          if (e.target === e.currentTarget) setAddonModal(false)
        }}>
          <form className="sa-plan-modal sa-addon-modal" onSubmit={saveAddon}>
            <div className="sa-plan-modal-header">
              <div>
                <span className="sa-eyebrow">ADD-ON CONFIGURATION</span>
                <h2>{addonId !== null ? 'Edit Add-on' : 'Add New Add-on'}</h2>
                <p>Configure the additional service and its price.</p>
              </div>
              <button type="button" className="sa-modal-close" onClick={() => setAddonModal(false)}>×</button>
            </div>

            <div className="sa-plan-modal-body">
              {addonError && <div className="sa-plan-error">{addonError}</div>}
              <div className="sa-plan-form-grid">
                <label className="sa-field-full">Add-on Name
                  <input name="name" value={addonForm.name} onChange={updateAddonField} placeholder="e.g. Extra Storage" required />
                </label>
                <label>Unit
                  <input name="unit" value={addonForm.unit} onChange={updateAddonField} placeholder="e.g. Per user" required />
                </label>
                <label>Price (₹)
                  <input name="price" type="number" min="0" value={addonForm.price} onChange={updateAddonField} required />
                </label>
                <label className="sa-field-full">Available For
                  <select name="availability" value={addonForm.availability} onChange={updateAddonField}>
                    <option>All plans</option>
                    <option>Starter and above</option>
                    <option>Medium and above</option>
                    <option>Premium and above</option>
                    <option>Enterprise only</option>
                  </select>
                </label>
              </div>
            </div>

            <div className="sa-plan-modal-footer">
              {addonId !== null && <button type="button" className="sa-delete-button" onClick={deleteAddon}>Delete Add-on</button>}
              <div className="sa-modal-footer-right">
                <button type="button" className="sa-cancel-button" onClick={() => setAddonModal(false)}>Cancel</button>
                <button type="submit" className="sa-primary-button">{addonId !== null ? 'Save Changes' : 'Add Add-on'}</button>
              </div>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}
