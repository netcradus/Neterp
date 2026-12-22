import { useState } from 'react'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { Modal } from '../../components/Modal'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet, apiPost } from '../../services/api'

const PERM_FLAGS = [
  { key: 'read', label: 'Read' },
  { key: 'write', label: 'Write' },
  { key: 'create', label: 'Create' },
  { key: 'delete', label: 'Delete' },
  { key: 'export', label: 'Export' },
  { key: 'print', label: 'Print' },
  { key: 'report', label: 'Report' },
  { key: 'if_owner', label: 'If Owner' },
]

export function RolesPage({ notify }) {
  const { data, loading, error, reload } = useAsyncData(
    () => apiGet('netryx.tenant_api.roles.list_roles'),
    [],
  )

  const roles = data?.roles || []
  const [selectedRole, setSelectedRole] = useState('')
  const activeRole =
    selectedRole ||
    roles.find((r) => r.name === 'Netryx Tenant Staff')?.name ||
    roles[0]?.name ||
    ''

  const matrixQuery = useAsyncData(
    () =>
      activeRole
        ? apiGet('netryx.tenant_api.roles.get_role_permissions', { role: activeRole })
        : Promise.resolve(null),
    [activeRole],
  )

  const [updatingKey, setUpdatingKey] = useState('')
  const [modalOpen, setModalOpen] = useState(false)
  const [editingRole, setEditingRole] = useState(null)
  const [newRoleName, setNewRoleName] = useState('')
  const [deskAccess, setDeskAccess] = useState(true)
  const [twoFactorAuth, setTwoFactorAuth] = useState(false)
  const [savingRole, setSavingRole] = useState(false)
  const [confirmToggleRole, setConfirmToggleRole] = useState(null)

  const matrixData = matrixQuery.data

  const openCreateModal = () => {
    setEditingRole(null)
    setNewRoleName('')
    setDeskAccess(true)
    setTwoFactorAuth(false)
    setModalOpen(true)
  }

  const openEditModal = (r) => {
    setEditingRole(r)
    setNewRoleName(r.role_name || r.name)
    setDeskAccess(Boolean(r.desk_access))
    setTwoFactorAuth(Boolean(r.two_factor_auth))
    setModalOpen(true)
  }

  const handleSaveRole = async (e) => {
    e.preventDefault()
    setSavingRole(true)
    try {
      if (editingRole) {
        const updated = await apiPost('netryx.tenant_api.roles.update_role', {
          role: editingRole.name,
          new_role_name: newRoleName,
          desk_access: deskAccess ? 1 : 0,
          two_factor_auth: twoFactorAuth ? 1 : 0,
        })
        notify(`Role "${updated.name}" updated.`, 'success')
        setModalOpen(false)
        reload()
        setSelectedRole(updated.name)
      } else {
        const created = await apiPost('netryx.tenant_api.roles.create_role', {
          role_name: newRoleName,
          desk_access: deskAccess ? 1 : 0,
          two_factor_auth: twoFactorAuth ? 1 : 0,
        })
        notify(`Role "${created.name}" created.`, 'success')
        setModalOpen(false)
        reload()
        setSelectedRole(created.name)
      }
    } catch (err) {
      notify(err.message || 'Unable to save role.', 'error')
    } finally {
      setSavingRole(false)
    }
  }

  const handleConfirmToggleRole = async () => {
    if (!confirmToggleRole) return
    await apiPost('netryx.tenant_api.roles.toggle_role_status', {
      role: confirmToggleRole.name,
      disabled: confirmToggleRole.disabled ? 0 : 1,
    })
    notify(
      `${confirmToggleRole.name} ${confirmToggleRole.disabled ? 'enabled' : 'disabled'}.`,
      'success',
    )
    reload()
  }

  const handleTogglePerm = async (doctype, ptype, currentValue) => {
    if (!matrixData?.editable || !activeRole) return
    const nextValue = currentValue ? 0 : 1
    const key = `${doctype}:${ptype}`
    setUpdatingKey(key)
    try {
      await apiPost('netryx.tenant_api.roles.update_role_permission', {
        role: activeRole,
        doctype,
        ptype,
        value: nextValue,
      })
      matrixQuery.setData((prev) => {
        if (!prev) return prev
        return {
          ...prev,
          permissions: prev.permissions.map((row) =>
            row.doctype === doctype ? { ...row, [ptype]: nextValue, has_rule: true } : row,
          ),
        }
      })
      notify(`Updated ${ptype} access on ${doctype} for ${activeRole}.`, 'success')
    } catch (err) {
      notify(err.message || 'Failed to update permission.', 'error')
    } finally {
      setUpdatingKey('')
    }
  }

  if (loading) {
    return (
      <div className="nx-page">
        <div className="nx-loading-box">Loading tenant roles and permissions...</div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="nx-page">
        <div className="nx-error-banner">
          <span>{error}</span>
          <button type="button" className="nx-btn" onClick={reload}>
            Retry
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">Tenant Admin / Roles &amp; Permissions</div>
          <h1>Roles &amp; Permissions</h1>
          <p className="nx-muted">
            Manage tenant-scoped roles and fine-grained operational DocType access. Platform
            roles remain locked to Super Admin.
          </p>
        </div>
        <div className="nx-head-actions">
          <button type="button" className="nx-btn" onClick={reload}>
            Refresh
          </button>
          <button
            type="button"
            className="nx-btn nx-btn-primary"
            onClick={openCreateModal}
          >
            <Icon name="plus" size={16} />
            Create Tenant Role
          </button>
        </div>
      </div>

      <div className="nx-two-col">
        <section className="nx-card">
          <div className="nx-card-head">
            <div>
              <h2>Tenant Roles</h2>
              <p className="nx-muted">Select a role to inspect or configure permissions</p>
            </div>
            <span className="nx-role-tag">{roles.length} roles</span>
          </div>

          {roles.length === 0 ? (
            <EmptyState
              title="No tenant roles found"
              description="Create a custom tenant role to define specialized operational access."
            />
          ) : (
            <div className="nx-stack">
              {roles.map((r) => {
                const isSelected = r.name === activeRole
                return (
                  <div
                    key={r.name}
                    className={`nx-list-item nx-selectable-row${isSelected ? ' is-selected' : ''}`}
                    style={{
                      padding: '12px',
                      borderRadius: '10px',
                      border: isSelected ? '1px solid var(--nx-primary)' : '1px solid var(--nx-line)',
                      cursor: 'pointer',
                    }}
                    onClick={() => setSelectedRole(r.name)}
                  >
                    <div>
                      <div className="nx-cell-title">
                        {r.role_name}{' '}
                        {r.is_system ? <span className="nx-role-tag">Built-in</span> : null}
                      </div>
                      <small className="nx-muted">
                        {r.user_count} assigned user{r.user_count === 1 ? '' : 's'} •{' '}
                        {r.desk_access ? 'Workspace access' : 'Portal only'}
                      </small>
                    </div>
                    <div className="nx-row-actions">
                      <StatusBadge status={r.disabled ? 'Inactive' : 'Active'} />
                      {!r.is_system ? (
                        <>
                          <button
                            type="button"
                            className="nx-btn nx-btn-sm"
                            onClick={(e) => {
                              e.stopPropagation()
                              openEditModal(r)
                            }}
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            className={`nx-btn nx-btn-sm${r.disabled ? '' : ' nx-btn-danger'}`}
                            onClick={(e) => {
                              e.stopPropagation()
                              setConfirmToggleRole(r)
                            }}
                          >
                            {r.disabled ? 'Enable' : 'Disable'}
                          </button>
                        </>
                      ) : null}
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </section>

        <section className="nx-card">
          <div className="nx-card-head">
            <div>
              <h2>Permission Matrix: {activeRole || '—'}</h2>
              <p className="nx-muted">
                {matrixData?.editable
                  ? 'Toggle operational permissions safely for this tenant role.'
                  : 'Built-in Netryx Tenant Admin baseline permissions are read-only.'}
              </p>
            </div>
          </div>

          {matrixQuery.loading ? (
            <div className="nx-loading-box">Loading DocType permissions...</div>
          ) : !matrixData?.permissions?.length ? (
            <EmptyState
              title="No editable operational DocTypes"
              description="Select a role to view available workspace DocType rules."
            />
          ) : (
            <div className="nx-table-wrap">
              <table className="nx-table">
                <thead>
                  <tr>
                    <th>DocType</th>
                    {PERM_FLAGS.map((f) => (
                      <th key={f.key} style={{ textAlign: 'center' }}>
                        {f.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {matrixData.permissions.map((row) => (
                    <tr key={row.doctype}>
                      <td>
                        <div className="nx-cell-title">{row.doctype}</div>
                      </td>
                      {PERM_FLAGS.map((f) => {
                        const busy = updatingKey === `${row.doctype}:${f.key}`
                        return (
                          <td key={f.key} style={{ textAlign: 'center' }}>
                            <input
                              type="checkbox"
                              checked={Boolean(row[f.key])}
                              disabled={!matrixData.editable || busy}
                              aria-label={`${row.doctype} ${f.label}`}
                              onChange={() =>
                                handleTogglePerm(row.doctype, f.key, row[f.key])
                              }
                            />
                          </td>
                        )
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingRole ? `Edit Role: ${editingRole.name}` : 'Create Tenant Role'}
        subtitle="Custom roles are automatically scoped to this tenant workspace (/tenant)."
      >
        <form onSubmit={handleSaveRole} className="nx-form">
          <label className="nx-field">
            <span>Role Name *</span>
            <input
              type="text"
              required
              minLength={2}
              maxLength={60}
              placeholder="e.g. Tenant Operations Lead"
              value={newRoleName}
              onChange={(e) => setNewRoleName(e.target.value)}
            />
          </label>
          <label className="nx-checkbox">
            <input
              type="checkbox"
              checked={deskAccess}
              onChange={(e) => setDeskAccess(e.target.checked)}
            />
            <span>Allow Desk / Workspace Access</span>
          </label>
          <label className="nx-checkbox">
            <input
              type="checkbox"
              checked={twoFactorAuth}
              onChange={(e) => setTwoFactorAuth(e.target.checked)}
            />
            <span>Require Two-Factor Authentication</span>
          </label>
          <div className="nx-modal-foot">
            <button type="button" className="nx-btn" onClick={() => setModalOpen(false)}>
              Cancel
            </button>
            <button type="submit" className="nx-btn nx-btn-primary" disabled={savingRole}>
              {savingRole ? 'Saving...' : editingRole ? 'Save Changes' : 'Create Role'}
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(confirmToggleRole)}
        title={confirmToggleRole?.disabled ? 'Enable custom role' : 'Disable custom role'}
        message={
          confirmToggleRole?.disabled
            ? `Re-enable role "${confirmToggleRole.name}" for tenant assignment.`
            : `Disabling "${confirmToggleRole?.name}" prevents assigning it to new users.`
        }
        confirmLabel={confirmToggleRole?.disabled ? 'Enable' : 'Disable'}
        danger={!confirmToggleRole?.disabled}
        onConfirm={handleConfirmToggleRole}
        onClose={() => setConfirmToggleRole(null)}
      />
    </div>
  )
}
