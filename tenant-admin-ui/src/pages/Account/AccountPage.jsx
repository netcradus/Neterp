import { useMemo, useState } from 'react'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet, apiPost } from '../../services/api'

function checkPasswordRules(oldPassword, newPassword, confirmPassword) {
  return {
    minLength: newPassword.length >= 8,
    upper: /[A-Z]/.test(newPassword),
    lower: /[a-z]/.test(newPassword),
    digit: /\d/.test(newPassword),
    different: Boolean(newPassword) && newPassword !== oldPassword,
    match: Boolean(newPassword) && newPassword === confirmPassword,
  }
}

export function AccountPage({ session, notify, onSessionUpdated }) {
  const profileQuery = useAsyncData(() => apiGet('netryx.api.get_my_profile'), [])
  const [profileEdits, setProfileEdits] = useState(null)
  const [savingProfile, setSavingProfile] = useState(false)
  const [profileError, setProfileError] = useState('')

  const [oldPassword, setOldPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPasswords, setShowPasswords] = useState(false)
  const [savingPassword, setSavingPassword] = useState(false)
  const [passwordError, setPasswordError] = useState('')
  const [passwordSuccess, setPasswordSuccess] = useState('')

  const profileForm = useMemo(() => {
    const p = profileQuery.data || {}
    return {
      first_name: profileEdits?.first_name ?? p.first_name ?? '',
      middle_name: profileEdits?.middle_name ?? p.middle_name ?? '',
      last_name: profileEdits?.last_name ?? p.last_name ?? '',
      birth_date: profileEdits?.birth_date ?? p.birth_date ?? '',
      phone: profileEdits?.phone ?? p.phone ?? '',
      mobile_no: profileEdits?.mobile_no ?? p.mobile_no ?? '',
      location: profileEdits?.location ?? p.location ?? '',
      bio: profileEdits?.bio ?? p.bio ?? '',
    }
  }, [profileQuery.data, profileEdits])

  const setProfileForm = (next) => setProfileEdits(next)

  const rules = useMemo(
    () => checkPasswordRules(oldPassword, newPassword, confirmPassword),
    [oldPassword, newPassword, confirmPassword],
  )
  const canChangePassword =
    Boolean(oldPassword) &&
    rules.minLength &&
    rules.upper &&
    rules.lower &&
    rules.digit &&
    rules.different &&
    rules.match

  const handleSaveProfile = async (e) => {
    e.preventDefault()
    setProfileError('')
    if (!profileForm.first_name.trim()) {
      setProfileError('First name is required.')
      return
    }
    setSavingProfile(true)
    try {
      const updated = await apiPost('netryx.api.update_my_profile', {
        first_name: profileForm.first_name.trim(),
        middle_name: profileForm.middle_name.trim(),
        last_name: profileForm.last_name.trim(),
        birth_date: profileForm.birth_date || null,
        phone: profileForm.phone.trim(),
        mobile_no: profileForm.mobile_no.trim(),
        location: profileForm.location.trim(),
        bio: profileForm.bio.trim(),
      })
      notify?.('Profile updated successfully.', 'success')
      setProfileEdits(null)
      profileQuery.reload()
      if (onSessionUpdated && updated?.name) {
        onSessionUpdated({ full_name: updated.name })
      }
    } catch (err) {
      setProfileError(err?.message || 'Unable to update profile.')
    } finally {
      setSavingProfile(false)
    }
  }

  const handleChangePassword = async (e) => {
    e.preventDefault()
    setPasswordError('')
    setPasswordSuccess('')
    if (!oldPassword) {
      setPasswordError('Please enter your current password.')
      return
    }
    if (!rules.different) {
      setPasswordError('New password must be different from your current password.')
      return
    }
    if (!canChangePassword) {
      setPasswordError('Please meet all password requirements and confirm both new passwords match.')
      return
    }
    setSavingPassword(true)
    try {
      await apiPost('netryx.api.change_my_password', {
        old_password: oldPassword,
        new_password: newPassword,
        confirm_password: confirmPassword,
      })
      setOldPassword('')
      setNewPassword('')
      setConfirmPassword('')
      setPasswordSuccess('Password changed successfully. Other active sessions have been signed out.')
      notify?.('Password changed successfully.', 'success')
    } catch (err) {
      setPasswordError(err?.message || 'Unable to change password.')
    } finally {
      setSavingPassword(false)
    }
  }

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">Workspace / My Account</div>
          <h1>My Account &amp; Security</h1>
          <p className="nx-muted">Manage your personal profile details and update your own account password.</p>
        </div>
      </div>

      <div className="nx-two-col">
        <div className="nx-card">
          <div className="nx-card-head">
            <div>
              <h2>Account Information</h2>
              <p className="nx-muted">Your registered workspace identity and editable profile fields.</p>
            </div>
            <StatusBadge status="Active" />
          </div>

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(2, minmax(0, 1fr))',
              gap: 12,
              marginBottom: 18,
              padding: 12,
              borderRadius: 8,
              border: '1px solid var(--nx-border, #e5e7eb)',
            }}
          >
            <div>
              <div className="nx-muted" style={{ fontSize: 12 }}>Registered Email</div>
              <strong>{profileQuery.data?.email || session?.email || session?.user}</strong>
            </div>
            <div>
              <div className="nx-muted" style={{ fontSize: 12 }}>Assigned Role</div>
              <strong>{session?.role_label || 'Staff'}</strong>
            </div>
            <div>
              <div className="nx-muted" style={{ fontSize: 12 }}>Tenant Workspace</div>
              <strong>{session?.tenant?.name || 'Netryx Workspace'}</strong>
            </div>
            <div>
              <div className="nx-muted" style={{ fontSize: 12 }}>Tenant Site</div>
              <strong>{session?.tenant?.site || window.location.host}</strong>
            </div>
          </div>

          {profileQuery.loading ? (
            <div className="nx-loading-box">Loading profile...</div>
          ) : profileQuery.error ? (
            <div className="nx-error-banner">
              <span>{profileQuery.error}</span>
              <button type="button" className="nx-btn nx-btn-sm" onClick={profileQuery.reload}>Retry</button>
            </div>
          ) : (
            <form onSubmit={handleSaveProfile} className="nx-form">
              {profileError ? <div className="nx-error-banner">{profileError}</div> : null}
              <div className="nx-form-grid">
                <label className="nx-field">
                  <span>First Name *</span>
                  <input
                    type="text"
                    required
                    value={profileForm.first_name}
                    onChange={(e) => setProfileForm({ ...profileForm, first_name: e.target.value })}
                  />
                </label>
                <label className="nx-field">
                  <span>Middle Name</span>
                  <input
                    type="text"
                    value={profileForm.middle_name}
                    onChange={(e) => setProfileForm({ ...profileForm, middle_name: e.target.value })}
                  />
                </label>
                <label className="nx-field">
                  <span>Last Name</span>
                  <input
                    type="text"
                    value={profileForm.last_name}
                    onChange={(e) => setProfileForm({ ...profileForm, last_name: e.target.value })}
                  />
                </label>
                <label className="nx-field">
                  <span>Date of Birth</span>
                  <input
                    type="date"
                    value={profileForm.birth_date}
                    onChange={(e) => setProfileForm({ ...profileForm, birth_date: e.target.value })}
                  />
                </label>
                <label className="nx-field">
                  <span>Phone</span>
                  <input
                    type="text"
                    value={profileForm.phone}
                    onChange={(e) => setProfileForm({ ...profileForm, phone: e.target.value })}
                  />
                </label>
                <label className="nx-field">
                  <span>Mobile Number</span>
                  <input
                    type="text"
                    value={profileForm.mobile_no}
                    onChange={(e) => setProfileForm({ ...profileForm, mobile_no: e.target.value })}
                  />
                </label>
                <label className="nx-field" style={{ gridColumn: '1 / -1' }}>
                  <span>Location</span>
                  <input
                    type="text"
                    value={profileForm.location}
                    onChange={(e) => setProfileForm({ ...profileForm, location: e.target.value })}
                  />
                </label>
                <label className="nx-field" style={{ gridColumn: '1 / -1' }}>
                  <span>Bio</span>
                  <textarea
                    rows={3}
                    value={profileForm.bio}
                    onChange={(e) => setProfileForm({ ...profileForm, bio: e.target.value })}
                  />
                </label>
              </div>
              <div className="nx-form-actions">
                <button type="submit" className="nx-btn nx-btn-primary" disabled={savingProfile}>
                  {savingProfile ? 'Saving...' : 'Save Profile'}
                </button>
              </div>
            </form>
          )}
        </div>

        <div className="nx-card">
          <div className="nx-card-head">
            <div>
              <h2>Change Password</h2>
              <p className="nx-muted">You can change only your own password. Other sessions will be signed out.</p>
            </div>
          </div>

          <form onSubmit={handleChangePassword} className="nx-form" autoComplete="off">
            {passwordError ? <div className="nx-error-banner">{passwordError}</div> : null}
            {passwordSuccess ? (
              <div
                style={{
                  padding: '10px 12px',
                  borderRadius: 8,
                  border: '1px solid var(--nx-success, #16a34a)',
                  color: 'var(--nx-success, #15803d)',
                  fontSize: 13,
                }}
              >
                {passwordSuccess}
              </div>
            ) : null}

            <label className="nx-field">
              <span>Current Password *</span>
              <input
                type={showPasswords ? 'text' : 'password'}
                required
                autoComplete="current-password"
                value={oldPassword}
                onChange={(e) => setOldPassword(e.target.value)}
                placeholder="Enter your current password"
              />
            </label>

            <label className="nx-field">
              <span>New Password *</span>
              <input
                type={showPasswords ? 'text' : 'password'}
                required
                minLength={8}
                autoComplete="new-password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Enter a strong new password"
              />
            </label>

            <label className="nx-field">
              <span>Confirm New Password *</span>
              <input
                type={showPasswords ? 'text' : 'password'}
                required
                minLength={8}
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Re-enter your new password"
              />
            </label>

            <label className="nx-checkbox">
              <input
                type="checkbox"
                checked={showPasswords}
                onChange={(e) => setShowPasswords(e.target.checked)}
              />
              <span>Show passwords</span>
            </label>

            <div
              style={{
                fontSize: 12.5,
                display: 'grid',
                gap: 4,
                padding: '10px 12px',
                borderRadius: 8,
                border: '1px solid var(--nx-border, #e5e7eb)',
              }}
            >
              <strong style={{ marginBottom: 2 }}>Password requirements</strong>
              <span className={rules.minLength ? '' : 'nx-muted'}>{rules.minLength ? '✓' : '○'} At least 8 characters</span>
              <span className={rules.upper ? '' : 'nx-muted'}>{rules.upper ? '✓' : '○'} One uppercase letter (A–Z)</span>
              <span className={rules.lower ? '' : 'nx-muted'}>{rules.lower ? '✓' : '○'} One lowercase letter (a–z)</span>
              <span className={rules.digit ? '' : 'nx-muted'}>{rules.digit ? '✓' : '○'} One number (0–9)</span>
              <span className={rules.different ? '' : 'nx-muted'}>{rules.different ? '✓' : '○'} Different from current password</span>
              <span className={rules.match ? '' : 'nx-muted'}>{rules.match ? '✓' : '○'} New passwords match</span>
            </div>

            <div className="nx-form-actions">
              <button type="submit" className="nx-btn nx-btn-primary" disabled={savingPassword || !canChangePassword}>
                {savingPassword ? 'Updating...' : 'Update Password'}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  )
}
