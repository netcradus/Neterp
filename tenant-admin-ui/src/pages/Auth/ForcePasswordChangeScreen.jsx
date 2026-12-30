import { useMemo, useState } from 'react'
import { apiPost } from '../../services/api'

function checkPasswordRules(password, confirmPassword) {
  return {
    minLength: password.length >= 8,
    upper: /[A-Z]/.test(password),
    lower: /[a-z]/.test(password),
    digit: /\d/.test(password),
    match: Boolean(password) && password === confirmPassword,
  }
}

export function ForcePasswordChangeScreen({ session, branding, onComplete, onLogout }) {
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const rules = useMemo(
    () => checkPasswordRules(newPassword, confirmPassword),
    [newPassword, confirmPassword],
  )
  const allValid = rules.minLength && rules.upper && rules.lower && rules.digit && rules.match

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')

    if (!allValid) {
      setError('Please meet all password requirements and ensure both passwords match.')
      return
    }

    setSubmitting(true)
    try {
      await apiPost('netryx.api.complete_first_login_password_change', {
        new_password: newPassword,
        confirm_password: confirmPassword,
      })
      setNewPassword('')
      setConfirmPassword('')
      await onComplete()
    } catch (err) {
      setError(err?.message || 'Unable to update your password. Please try again.')
    } finally {
      setSubmitting(false)
    }
  }

  const businessName = branding?.business_name || 'Netryx Workspace'

  return (
    <div className="nx-gate">
      <div className="nx-card">
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          <div className="nx-crumb">{businessName} / Security</div>
          <h1>Set New Password</h1>
          <p className="nx-muted">
            Hello {session?.full_name || session?.email}. Your account is using a temporary password.
            Create a permanent password to access your workspace.
          </p>
        </div>

        {error ? <div className="nx-error-banner">{error}</div> : null}

        <form onSubmit={handleSubmit} className="nx-form" autoComplete="off">
          <label className="nx-field">
            <span>New Password *</span>
            <input
              type={showPassword ? 'text' : 'password'}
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
              type={showPassword ? 'text' : 'password'}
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
              checked={showPassword}
              onChange={(e) => setShowPassword(e.target.checked)}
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
            <span className={rules.minLength ? '' : 'nx-muted'}>
              {rules.minLength ? '✓' : '○'} At least 8 characters
            </span>
            <span className={rules.upper ? '' : 'nx-muted'}>
              {rules.upper ? '✓' : '○'} One uppercase letter (A–Z)
            </span>
            <span className={rules.lower ? '' : 'nx-muted'}>
              {rules.lower ? '✓' : '○'} One lowercase letter (a–z)
            </span>
            <span className={rules.digit ? '' : 'nx-muted'}>
              {rules.digit ? '✓' : '○'} One number (0–9)
            </span>
            <span className={rules.match ? '' : 'nx-muted'}>
              {rules.match ? '✓' : '○'} Passwords match
            </span>
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10 }}>
            <button type="button" className="nx-btn" onClick={onLogout} disabled={submitting}>
              Sign Out
            </button>
            <button type="submit" className="nx-btn nx-btn-primary" disabled={submitting || !allValid}>
              {submitting ? 'Updating Password...' : 'Save New Password'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
