import { useEffect, useState } from 'react'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { Modal } from '../../components/Modal'
import { Pagination } from '../../components/Pagination'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet, apiPost } from '../../services/api'

const PAGE_LENGTH = 15

const INITIAL_FORM = {
  first_name: '',
  last_name: '',
  email: '',
  password: '',
  phone: '',
  role: 'Netryx Tenant Staff',
  modules: ['Dashboard'],
}

export function UsersPage({ notify, currentUser }) {
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [roleFilter, setRoleFilter] = useState('')
  const [page, setPage] = useState(1)
  const [modalOpen, setModalOpen] = useState(false)
  const [editingUser, setEditingUser] = useState(null)
  const [form, setForm] = useState(INITIAL_FORM)
  const [submitting, setSubmitting] = useState(false)
  const [statusConfirmUser, setStatusConfirmUser] = useState(null)
  const [permModalUser, setPermModalUser] = useState(null)
  const [permList, setPermList] = useState([])
  const [permAllowedDoctypes, setPermAllowedDoctypes] = useState([])
  const [permAllow, setPermAllow] = useState('')
  const [permValue, setPermValue] = useState('')
  const [permLoading, setPermLoading] = useState(false)

  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedSearch(search)
      setPage(1)
    }, 300)
    return () => clearTimeout(t)
  }, [search])

  const { data, loading, error, reload } = useAsyncData(
    () =>
      apiGet('netryx.tenant_api.users.list_users', {
        search: debouncedSearch,
        status: statusFilter,
        role: roleFilter,
        limit: PAGE_LENGTH,
        offset: (page - 1) * PAGE_LENGTH,
      }),
    [debouncedSearch, statusFilter, roleFilter, page],
  )

  const users = data?.users || []
  const quota = data?.quota || { active: 0, limit: 0 }
  const assignableRoles = data?.assignable_roles || ['Netryx Tenant Admin', 'Netryx Tenant Staff']
  const availableModules = data?.available_modules || ['Dashboard']

  const openCreateModal = () => {
    setEditingUser(null)
    setForm({
      ...INITIAL_FORM,
      role: assignableRoles.includes('Netryx Tenant Staff') ? 'Netryx Tenant Staff' : assignableRoles[0],
      modules: availableModules.slice(0, 4),
    })
    setModalOpen(true)
  }

  const openEditModal = (u) => {
    setEditingUser(u)
    setForm({
      first_name: u.first_name || '',
      last_name: u.last_name || '',
      email: u.email || '',
      password: '',
      phone: u.phone || '',
      role: u.role || 'Netryx Tenant Staff',
      modules: Array.isArray(u.modules) ? u.modules : [],
    })
    setModalOpen(true)
  }

  const openScopeModal = async (u) => {
    setPermModalUser(u)
    setPermLoading(true)
    setPermValue('')
    try {
      const res = await apiGet('netryx.tenant_api.users.get_user_permissions', { user: u.name })
      setPermList(res.permissions || [])
      const allowed = res.allowed_doctypes || []
      setPermAllowedDoctypes(allowed)
      setPermAllow(allowed[0] || '')
    } catch (err) {
      notify(err.message || 'Unable to load user permissions.', 'error')
    } finally {
      setPermLoading(false)
    }
  }

  const handleAddUserPerm = async (e) => {
    e.preventDefault()
    if (!permModalUser || !permAllow || !permValue.trim()) return
    try {
      await apiPost('netryx.tenant_api.users.add_user_permission', {
        user: permModalUser.name,
        allow: permAllow,
        for_value: permValue.trim(),
      })
      notify('Record permission added.', 'success')
      setPermValue('')
      await openScopeModal(permModalUser)
    } catch (err) {
      notify(err.message || 'Unable to add permission.', 'error')
    }
  }

  const handleRemoveUserPerm = async (permName) => {
    try {
      await apiPost('netryx.tenant_api.users.remove_user_permission', { name: permName })
      notify('Record permission removed.', 'success')
      if (permModalUser) await openScopeModal(permModalUser)
    } catch (err) {
      notify(err.message || 'Unable to remove permission.', 'error')
    }
  }

  const toggleModule = (mod) => {
    setForm((prev) => {
      const exists = prev.modules.includes(mod)
      return {
        ...prev,
        modules: exists ? prev.modules.filter((m) => m !== mod) : [...prev.modules, mod],
      }
    })
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setSubmitting(true)
    try {
      if (editingUser) {
        await apiPost('netryx.tenant_api.users.update_user', {
          user: editingUser.name,
          first_name: form.first_name,
          last_name: form.last_name,
          phone: form.phone,
          role: form.role,
          modules: form.modules,
        })
        notify('User updated successfully.', 'success')
      } else {
        await apiPost('netryx.tenant_api.users.create_user', {
          first_name: form.first_name,
          last_name: form.last_name,
          email: form.email,
          password: form.password,
          phone: form.phone,
          role: form.role,
          modules: form.modules,
        })
        notify('User created successfully.', 'success')
      }
      setModalOpen(false)
      reload()
    } catch (err) {
      notify(err.message || 'Unable to save user.', 'error')
    } finally {
      setSubmitting(false)
    }
  }

  const handleToggleStatus = async () => {
    if (!statusConfirmUser) return
    const nextStatus = statusConfirmUser.enabled ? 0 : 1
    await apiPost('netryx.tenant_api.users.set_user_status', {
      user: statusConfirmUser.name,
      enabled: nextStatus,
    })
    notify(`${statusConfirmUser.full_name} ${nextStatus ? 'activated' : 'deactivated'}.`, 'success')
    reload()
  }

  const atLimit = quota.limit > 0 && quota.active >= quota.limit

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">Tenant Admin / User Management</div>
          <h1>Users &amp; Access</h1>
          <p className="nx-muted">
            {quota.limit
              ? `${quota.active} of ${quota.limit} active user seats used.`
              : `${quota.active} active users in your tenant workspace.`}
          </p>
        </div>
        <button
          type="button"
          className="nx-btn nx-btn-primary"
          onClick={openCreateModal}
          disabled={atLimit}
          title={atLimit ? 'User limit reached for your plan' : 'Add tenant user'}
        >
          <Icon name="plus" size={16} />
          Add User
        </button>
      </div>

      <div className="nx-card">
        <div className="nx-toolbar">
          <div className="nx-search-box nx-flex-1">
            <Icon name="search" size={16} />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by name, email, or phone..."
            />
          </div>

          <select
            className="nx-select"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value)
              setPage(1)
            }}
            aria-label="Filter by status"
          >
            <option value="">All statuses</option>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
          </select>

          <select
            className="nx-select"
            value={roleFilter}
            onChange={(e) => {
              setRoleFilter(e.target.value)
              setPage(1)
            }}
            aria-label="Filter by role"
          >
            <option value="">All roles</option>
            {assignableRoles.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </div>

        {loading ? (
          <div className="nx-loading-box">Loading tenant users...</div>
        ) : error ? (
          <div className="nx-error-banner">
            <span>{error}</span>
            <button type="button" className="nx-btn" onClick={reload}>
              Retry
            </button>
          </div>
        ) : users.length === 0 ? (
          <EmptyState
            title="No users found"
            description="Try adjusting your search or filters, or add a new tenant user."
            action={
              <button type="button" className="nx-btn nx-btn-primary" onClick={openCreateModal}>
                Add User
              </button>
            }
          />
        ) : (
          <div className="nx-table-wrap">
            <table className="nx-table">
              <thead>
                <tr>
                  <th>User</th>
                  <th>Role</th>
                  <th>Phone</th>
                  <th>Modules</th>
                  <th>Status</th>
                  <th className="nx-align-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => {
                  const isSelf = u.name === currentUser
                  return (
                    <tr key={u.name}>
                      <td>
                        <div className="nx-cell-main">{u.full_name}</div>
                        <div className="nx-cell-sub">
                          {u.email}
                          {u.employee?.employee_name ? ` • Emp: ${u.employee.employee_name}` : ''}
                        </div>
                      </td>
                      <td>
                        <span className="nx-role-tag">{u.role}</span>
                      </td>
                      <td>{u.phone || '—'}</td>
                      <td>
                        <span className="nx-muted">
                          {u.modules?.length ? `${u.modules.length} enabled` : 'None'}
                        </span>
                      </td>
                      <td>
                        <StatusBadge status={u.enabled ? 'Active' : 'Inactive'} />
                      </td>
                      <td className="nx-align-right">
                        <div className="nx-row-actions">
                          <button
                            type="button"
                            className="nx-btn nx-btn-sm"
                            onClick={() => openEditModal(u)}
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            className="nx-btn nx-btn-sm"
                            onClick={() => openScopeModal(u)}
                          >
                            Scopes
                          </button>
                          <button
                            type="button"
                            className={`nx-btn nx-btn-sm${u.enabled ? ' nx-btn-danger' : ''}`}
                            disabled={isSelf && Boolean(u.enabled)}
                            title={isSelf ? 'You cannot deactivate your own account' : ''}
                            onClick={() => setStatusConfirmUser(u)}
                          >
                            {u.enabled ? 'Deactivate' : 'Activate'}
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
        {!loading && !error && users.length > 0 ? (
          <Pagination page={page} pageLength={PAGE_LENGTH} total={data?.total || users.length} onChange={setPage} />
        ) : null}
      </div>

      <ConfirmDialog
        open={Boolean(statusConfirmUser)}
        title={statusConfirmUser?.enabled ? 'Deactivate tenant user' : 'Activate tenant user'}
        message={
          statusConfirmUser?.enabled
            ? `${statusConfirmUser.full_name} (${statusConfirmUser.email}) will immediately lose access to the tenant workspace.`
            : `${statusConfirmUser?.full_name} (${statusConfirmUser?.email}) will regain access to the tenant workspace.`
        }
        confirmLabel={statusConfirmUser?.enabled ? 'Deactivate' : 'Activate'}
        danger={Boolean(statusConfirmUser?.enabled)}
        onConfirm={handleToggleStatus}
        onClose={() => setStatusConfirmUser(null)}
      />

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingUser ? `Edit ${editingUser.full_name}` : 'Add Tenant User'}
        subtitle={
          editingUser
            ? 'Update user details, tenant role, and module permissions.'
            : 'Create a new tenant user within your subscription seat limit.'
        }
        wide
      >
        <form onSubmit={handleSubmit} className="nx-form">
          <div className="nx-form-grid">
            <label className="nx-field">
              <span>First Name *</span>
              <input
                type="text"
                required
                value={form.first_name}
                onChange={(e) => setForm({ ...form, first_name: e.target.value })}
              />
            </label>
            <label className="nx-field">
              <span>Last Name</span>
              <input
                type="text"
                value={form.last_name}
                onChange={(e) => setForm({ ...form, last_name: e.target.value })}
              />
            </label>
            <label className="nx-field">
              <span>Email *</span>
              <input
                type="email"
                required
                disabled={Boolean(editingUser)}
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
              />
            </label>
            <label className="nx-field">
              <span>Phone</span>
              <input
                type="text"
                value={form.phone}
                onChange={(e) => setForm({ ...form, phone: e.target.value })}
              />
            </label>
            {!editingUser ? (
              <label className="nx-field">
                <span>Temporary Password * (min 8 chars)</span>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={form.password}
                  onChange={(e) => setForm({ ...form, password: e.target.value })}
                />
              </label>
            ) : null}
            <label className="nx-field">
              <span>Tenant Role *</span>
              <select
                value={form.role}
                onChange={(e) => setForm({ ...form, role: e.target.value })}
              >
                {assignableRoles.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="nx-field">
            <span>Module Access</span>
            <div className="nx-checkbox-grid">
              {availableModules.map((mod) => (
                <label key={mod} className="nx-checkbox">
                  <input
                    type="checkbox"
                    checked={form.modules.includes(mod)}
                    onChange={() => toggleModule(mod)}
                  />
                  <span>{mod}</span>
                </label>
              ))}
            </div>
          </div>

          <div className="nx-modal-foot">
            <button type="button" className="nx-btn" onClick={() => setModalOpen(false)}>
              Cancel
            </button>
            <button type="submit" className="nx-btn nx-btn-primary" disabled={submitting}>
              {submitting ? 'Saving...' : editingUser ? 'Save Changes' : 'Create User'}
            </button>
          </div>
        </form>
      </Modal>

      <Modal
        open={Boolean(permModalUser)}
        onClose={() => setPermModalUser(null)}
        title={permModalUser ? `Record Scopes: ${permModalUser.full_name}` : 'Record Scopes'}
        subtitle="Restrict this user to specific operational records using Frappe User Permissions."
      >
        <div className="nx-stack">
          {permLoading ? (
            <div className="nx-loading-box">Loading record scopes...</div>
          ) : (
            <>
              <form onSubmit={handleAddUserPerm} className="nx-form-grid">
                <label className="nx-field">
                  <span>DocType</span>
                  <select value={permAllow} onChange={(e) => setPermAllow(e.target.value)}>
                    {permAllowedDoctypes.map((dt) => (
                      <option key={dt} value={dt}>
                        {dt}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="nx-field">
                  <span>Record Name / ID *</span>
                  <input
                    type="text"
                    required
                    placeholder="Exact record name"
                    value={permValue}
                    onChange={(e) => setPermValue(e.target.value)}
                  />
                </label>
                <div style={{ gridColumn: '1 / -1', display: 'flex', justifyContent: 'flex-end' }}>
                  <button
                    type="submit"
                    className="nx-btn nx-btn-sm nx-btn-primary"
                    disabled={!permAllowedDoctypes.length}
                  >
                    Add Scope
                  </button>
                </div>
              </form>

              {permList.length === 0 ? (
                <EmptyState
                  title="No record scopes assigned"
                  description="This user has no User Permission filters applied."
                />
              ) : (
                <ul className="nx-list">
                  {permList.map((p) => (
                    <li key={p.name} className="nx-list-item">
                      <div>
                        <div className="nx-list-title">
                          {p.allow}: {p.for_value}
                        </div>
                        <small className="nx-muted">Applies to all DocTypes</small>
                      </div>
                      <button
                        type="button"
                        className="nx-btn nx-btn-sm nx-btn-danger"
                        onClick={() => handleRemoveUserPerm(p.name)}
                      >
                        Remove
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </div>
      </Modal>
    </div>
  )
}
