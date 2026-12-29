import { forwardRef, useEffect, useImperativeHandle, useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { Modal } from '../../components/Modal'
import { Pagination } from '../../components/Pagination'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet, apiPost } from '../../services/api'

const PAGE_LENGTH = 15

export const OrganizationMastersSection = forwardRef(function OrganizationMastersSection(
  { tab, notify, onCanEditChange },
  ref,
) {
  const isCompany = tab === 'company'
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [companyFilter, setCompanyFilter] = useState('')
  const [page, setPage] = useState(1)
  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState({})
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedSearch(search.trim())
      setPage(1)
    }, 250)
    return () => clearTimeout(t)
  }, [search])

  const optionsQuery = useAsyncData(
    () => (isCompany ? Promise.resolve(null) : apiGet('netryx.tenant_api.organization.get_organization_options')),
    [isCompany],
  )

  const listQuery = useAsyncData(
    () =>
      isCompany
        ? apiGet('netryx.tenant_api.organization.list_companies', {
            search: debouncedSearch,
            status: statusFilter,
            limit: PAGE_LENGTH,
            offset: (page - 1) * PAGE_LENGTH,
          })
        : apiGet('netryx.tenant_api.organization.list_branches', {
            company: companyFilter,
            search: debouncedSearch,
            status: statusFilter,
            limit: PAGE_LENGTH,
            offset: (page - 1) * PAGE_LENGTH,
          }),
    [isCompany, companyFilter, debouncedSearch, statusFilter, page],
  )

  const canEdit = Boolean(listQuery.data?.can_edit)
  const available = listQuery.data?.available !== false
  const rows = listQuery.data?.rows || []
  const companies = optionsQuery.data?.companies || []

  useEffect(() => {
    onCanEditChange?.(canEdit)
  }, [canEdit, onCanEditChange])

  const openCreate = () => {
    setEditing(null)
    setForm(
      isCompany
        ? {
            company_code: '',
            company_name: '',
            default_currency: 'INR',
            fiscal_year_start: '',
            fiscal_year_end: '',
            country: '',
            tax_id: '',
            is_default: 0,
            description: '',
          }
        : {
            branch_code: '',
            branch_name: '',
            company: companies[0]?.name || '',
            is_default: 0,
            phone: '',
            email: '',
            address: '',
          },
    )
    setModalOpen(true)
  }

  useImperativeHandle(ref, () => ({ openCreate }))

  const openEdit = (row) => {
    setEditing(row)
    setForm({ ...row })
    setModalOpen(true)
  }

  const handleSave = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      if (isCompany) {
        await apiPost('netryx.tenant_api.organization.save_company', {
          name: editing?.name ?? null,
          data: {
            company_code: form.company_code,
            company_name: form.company_name,
            default_currency: form.default_currency,
            fiscal_year_start: form.fiscal_year_start || null,
            fiscal_year_end: form.fiscal_year_end || null,
            country: form.country || '',
            tax_id: form.tax_id || '',
            is_default: form.is_default ? 1 : 0,
            description: form.description || '',
          },
        })
      } else {
        await apiPost('netryx.tenant_api.organization.save_branch', {
          name: editing?.name ?? null,
          data: {
            branch_code: form.branch_code,
            branch_name: form.branch_name,
            company: form.company,
            is_default: form.is_default ? 1 : 0,
            phone: form.phone || '',
            email: form.email || '',
            address: form.address || '',
          },
        })
      }
      notify?.(`${isCompany ? 'Company' : 'Branch'} saved successfully.`, 'success')
      setModalOpen(false)
      listQuery.reload()
    } catch (err) {
      notify?.(err?.message || 'Unable to save record.', 'error')
    } finally {
      setSaving(false)
    }
  }

  const toggleStatus = async (row) => {
    const nextStatus = row.status === 'Active' ? 'Inactive' : 'Active'
    try {
      await apiPost(
        isCompany
          ? 'netryx.tenant_api.organization.set_company_status'
          : 'netryx.tenant_api.organization.set_branch_status',
        { name: row.name, status: nextStatus },
      )
      notify?.(`${isCompany ? 'Company' : 'Branch'} marked ${nextStatus}.`, 'success')
      listQuery.reload()
    } catch (err) {
      notify?.(err?.message || 'Unable to update status.', 'error')
    }
  }

  return (
    <div className="nx-card">
      <div className="nx-toolbar">
        <div className="nx-search-box nx-flex-1">
          <Icon name="search" size={16} />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={isCompany ? 'Search company code or name...' : 'Search branch code or name...'}
          />
        </div>
        {!isCompany ? (
          <select
            className="nx-select"
            value={companyFilter}
            onChange={(e) => {
              setCompanyFilter(e.target.value)
              setPage(1)
            }}
            aria-label="Filter by company"
          >
            <option value="">All companies</option>
            {companies.map((c) => (
              <option key={c.name} value={c.name}>
                {c.company_code} — {c.company_name}
              </option>
            ))}
          </select>
        ) : null}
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
          <option value="Active">Active</option>
          <option value="Inactive">Inactive</option>
        </select>
        <button type="button" className="nx-btn nx-btn-sm" onClick={listQuery.reload}>
          Refresh
        </button>
      </div>

      {listQuery.loading ? (
        <div className="nx-loading-box">Loading {isCompany ? 'companies' : 'branches'}...</div>
      ) : listQuery.error ? (
        <div className="nx-error-banner">
          <span>{listQuery.error}</span>
          <button type="button" className="nx-btn" onClick={listQuery.reload}>
            Retry
          </button>
        </div>
      ) : !available ? (
        <EmptyState
          title={`${isCompany ? 'Company' : 'Branch'} DocType unavailable`}
          description="Run app migration on this tenant site to enable organization master tables."
        />
      ) : rows.length === 0 ? (
        <EmptyState
          title={`No ${isCompany ? 'companies' : 'branches'} found`}
          description={`Add your first ${isCompany ? 'company' : 'branch'} to establish organization hierarchy.`}
        />
      ) : (
        <>
          <div className="nx-table-wrap">
            <table className="nx-table">
              <thead>
                <tr>
                  <th>Code</th>
                  <th>Name</th>
                  {isCompany ? <th>Currency</th> : <th>Company</th>}
                  <th>Default</th>
                  <th>Status</th>
                  {canEdit ? <th>Actions</th> : null}
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.name}>
                    <td>{isCompany ? row.company_code : row.branch_code}</td>
                    <td>{isCompany ? row.company_name : row.branch_name}</td>
                    <td>{isCompany ? row.default_currency : row.company_name || row.company}</td>
                    <td>{row.is_default ? 'Yes' : '—'}</td>
                    <td>
                      <StatusBadge status={row.status} />
                    </td>
                    {canEdit ? (
                      <td>
                        <div className="nx-row-actions">
                          <button type="button" className="nx-btn nx-btn-sm" onClick={() => openEdit(row)}>
                            Edit
                          </button>
                          <button type="button" className="nx-btn nx-btn-sm" onClick={() => toggleStatus(row)}>
                            {row.status === 'Active' ? 'Deactivate' : 'Activate'}
                          </button>
                        </div>
                      </td>
                    ) : null}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination
            page={page}
            pageLength={PAGE_LENGTH}
            total={listQuery.data?.total || 0}
            onChange={setPage}
          />
        </>
      )}

      <Modal
        open={modalOpen}
        title={`${editing ? 'Edit' : 'Add'} ${isCompany ? 'Company' : 'Branch'}`}
        onClose={() => setModalOpen(false)}
      >
        <form onSubmit={handleSave} className="nx-form-grid">
          {isCompany ? (
            <>
              <label className="nx-field">
                <span>Company Code *</span>
                <input
                  required
                  maxLength={30}
                  value={form.company_code || ''}
                  onChange={(e) => setForm((f) => ({ ...f, company_code: e.target.value }))}
                />
              </label>
              <label className="nx-field">
                <span>Company Name *</span>
                <input
                  required
                  maxLength={140}
                  value={form.company_name || ''}
                  onChange={(e) => setForm((f) => ({ ...f, company_name: e.target.value }))}
                />
              </label>
              <label className="nx-field">
                <span>Default Currency *</span>
                <input
                  required
                  maxLength={8}
                  value={form.default_currency || 'INR'}
                  onChange={(e) => setForm((f) => ({ ...f, default_currency: e.target.value }))}
                />
              </label>
              <label className="nx-field">
                <span>Tax ID</span>
                <input
                  maxLength={60}
                  value={form.tax_id || ''}
                  onChange={(e) => setForm((f) => ({ ...f, tax_id: e.target.value }))}
                />
              </label>
              <label className="nx-field">
                <span>Fiscal Year Start</span>
                <input
                  type="date"
                  value={form.fiscal_year_start || ''}
                  onChange={(e) => setForm((f) => ({ ...f, fiscal_year_start: e.target.value }))}
                />
              </label>
              <label className="nx-field">
                <span>Fiscal Year End</span>
                <input
                  type="date"
                  value={form.fiscal_year_end || ''}
                  onChange={(e) => setForm((f) => ({ ...f, fiscal_year_end: e.target.value }))}
                />
              </label>
              <label className="nx-checkbox">
                <input
                  type="checkbox"
                  checked={Boolean(form.is_default)}
                  onChange={(e) => setForm((f) => ({ ...f, is_default: e.target.checked ? 1 : 0 }))}
                />
                <span>Default company</span>
              </label>
            </>
          ) : (
            <>
              <label className="nx-field">
                <span>Branch Code *</span>
                <input
                  required
                  maxLength={30}
                  value={form.branch_code || ''}
                  onChange={(e) => setForm((f) => ({ ...f, branch_code: e.target.value }))}
                />
              </label>
              <label className="nx-field">
                <span>Branch Name *</span>
                <input
                  required
                  maxLength={140}
                  value={form.branch_name || ''}
                  onChange={(e) => setForm((f) => ({ ...f, branch_name: e.target.value }))}
                />
              </label>
              <label className="nx-field">
                <span>Parent Company *</span>
                <select
                  required
                  value={form.company || ''}
                  onChange={(e) => setForm((f) => ({ ...f, company: e.target.value }))}
                >
                  <option value="">Select company...</option>
                  {companies.map((c) => (
                    <option key={c.name} value={c.name}>
                      {c.company_code} — {c.company_name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="nx-field">
                <span>Phone</span>
                <input
                  maxLength={40}
                  value={form.phone || ''}
                  onChange={(e) => setForm((f) => ({ ...f, phone: e.target.value }))}
                />
              </label>
              <label className="nx-field">
                <span>Email</span>
                <input
                  type="email"
                  maxLength={140}
                  value={form.email || ''}
                  onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
                />
              </label>
              <label className="nx-field">
                <span>Address</span>
                <textarea
                  value={form.address || ''}
                  onChange={(e) => setForm((f) => ({ ...f, address: e.target.value }))}
                />
              </label>
              <label className="nx-checkbox">
                <input
                  type="checkbox"
                  checked={Boolean(form.is_default)}
                  onChange={(e) => setForm((f) => ({ ...f, is_default: e.target.checked ? 1 : 0 }))}
                />
                <span>Default branch for company</span>
              </label>
            </>
          )}
          <div className="nx-modal-actions">
            <button type="button" className="nx-btn" onClick={() => setModalOpen(false)}>
              Cancel
            </button>
            <button type="submit" className="nx-btn nx-btn-primary" disabled={saving}>
              {saving ? 'Saving...' : 'Save'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  )
})
