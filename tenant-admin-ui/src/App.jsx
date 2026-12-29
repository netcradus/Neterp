import { useCallback, useEffect, useState } from 'react'
import { Toast } from './components/Toast'
import { DashboardLayout } from './layouts/DashboardLayout'
import { AppsPage } from './pages/Applications/AppsPage'
import { BrandingPage } from './pages/Branding/BrandingPage'
import { CustomizationPage } from './pages/Customization/CustomizationPage'
import { DashboardPage } from './pages/Dashboard/DashboardPage'
import { InventoryPage } from './pages/Inventory/InventoryPage'
import { MastersPage } from './pages/Masters/MastersPage'
import { PurchasingPage } from './pages/Purchasing/PurchasingPage'
import { NotificationsPage } from './pages/Notifications/NotificationsPage'
import { ReportsPage } from './pages/Reports/ReportsPage'
import { RolesPage } from './pages/Roles/RolesPage'
import { SettingsPage } from './pages/Settings/SettingsPage'
import { SubscriptionPage } from './pages/Subscription/SubscriptionPage'
import { UsersPage } from './pages/Users/UsersPage'
import { WorkflowsPage } from './pages/Workflows/WorkflowsPage'
import { apiGet, getBootContext, logoutSession } from './services/api'

const VALID_PAGES = new Set([
  'overview',
  'masters',
  'inventory',
  'purchasing',
  'users',
  'roles',
  'apps',
  'workflows',
  'notifications',
  'reports',
  'subscription',
  'settings',
  'branding',
  'customization',
])

// Staff (approvers) only get the approvals area; every API they call re-checks this on the server.
const STAFF_PAGES = new Set(['workflows'])

function readInitialPage() {
  const hash = window.location.hash.replace(/^#/, '').split('/')[0]
  return VALID_PAGES.has(hash) ? hash : 'overview'
}

export default function App() {
  const [session, setSession] = useState(() => getBootContext())
  const [bootError, setBootError] = useState('')
  const [activePage, setActivePage] = useState(readInitialPage)
  const [branding, setBranding] = useState(() => getBootContext()?.branding || null)
  const [theme, setTheme] = useState(() => localStorage.getItem('netryxTenantTheme') || 'light')
  const [toast, setToast] = useState(null)

  const notify = useCallback((message, type = 'info') => {
    setToast({ message, type, id: Date.now() })
  }, [])

  useEffect(() => {
    if (!toast) return undefined
    const timer = setTimeout(() => setToast(null), 3200)
    return () => clearTimeout(timer)
  }, [toast])

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
    localStorage.setItem('netryxTenantTheme', theme)
  }, [theme])

  useEffect(() => {
    if (branding?.primary_color) {
      document.documentElement.style.setProperty('--nx-primary', branding.primary_color)
    }
    if (branding?.secondary_color) {
      document.documentElement.style.setProperty('--nx-sidebar-bg', branding.secondary_color)
    }
    if (branding?.business_name) {
      document.title = `${branding.business_name} — Tenant Admin`
    }
    if (branding?.favicon) {
      const link = document.querySelector("link[rel='icon']")
      if (link) link.setAttribute('href', branding.favicon)
    }
  }, [branding])

  useEffect(() => {
    const onHash = () => setActivePage(readInitialPage())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  useEffect(() => {
    if (session?.role_mode) {
      if (session.role_mode === 'super') {
        window.location.replace('/netryx')
      }
      return
    }
    apiGet('netryx.tenant_api.auth.get_session_context')
      .then((ctx) => {
        if (ctx?.role_mode === 'super') {
          window.location.replace('/netryx')
          return
        }
        setSession(ctx)
        if (ctx?.branding) setBranding(ctx.branding)
      })
      .catch((err) => {
        setBootError(err?.message || 'Unable to verify Tenant Admin session.')
      })
  }, [session])

  const isStaff = session?.role_mode === 'staff'

  const navigate = (page) => {
    if (!VALID_PAGES.has(page)) return
    if (isStaff && !STAFF_PAGES.has(page)) return
    window.location.hash = page
    setActivePage(page)
  }

  const handleBrandingUpdated = (next) => {
    setBranding((prev) => ({ ...(prev || {}), ...next }))
  }

  const handleUnreadChange = useCallback((count) => {
    setSession((prev) => (prev ? { ...prev, unread_notifications: count } : prev))
  }, [])

  if (bootError) {
    return (
      <div className="nx-gate">
        <div className="nx-card">
          <h1>Access Restricted</h1>
          <p className="nx-muted">{bootError}</p>
          <button type="button" className="nx-btn nx-btn-primary" onClick={logoutSession}>
            Return to Login
          </button>
        </div>
      </div>
    )
  }

  if (!session) {
    return (
      <div className="nx-gate">
        <div className="nx-card">
          <p className="nx-muted">Loading Tenant Admin workspace...</p>
        </div>
      </div>
    )
  }

  if (isStaff) {
    return (
      <>
        <DashboardLayout
          activePage="workflows"
          onNavigate={navigate}
          session={session}
          branding={branding}
          theme={theme}
          onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
          onLogout={logoutSession}
          allowedPages={STAFF_PAGES}
          panelLabel="Approvals"
        >
          <WorkflowsPage notify={notify} staffMode currentUser={session.user} />
        </DashboardLayout>
        <Toast toast={toast} onDismiss={() => setToast(null)} />
      </>
    )
  }

  return (
    <>
      <DashboardLayout
        activePage={activePage}
        onNavigate={navigate}
        session={session}
        branding={branding}
        theme={theme}
        onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
        onLogout={logoutSession}
      >
        {activePage === 'overview' && <DashboardPage onNavigate={navigate} />}
        {activePage === 'masters' && <MastersPage notify={notify} />}
        {activePage === 'inventory' && <InventoryPage notify={notify} />}
        {activePage === 'purchasing' && <PurchasingPage notify={notify} />}
        {activePage === 'users' && <UsersPage notify={notify} currentUser={session.user} />}
        {activePage === 'roles' && <RolesPage notify={notify} />}
        {activePage === 'apps' && <AppsPage notify={notify} onNavigate={navigate} />}
        {activePage === 'workflows' && <WorkflowsPage notify={notify} currentUser={session.user} />}
        {activePage === 'notifications' && (
          <NotificationsPage notify={notify} onNavigate={navigate} onUnreadChange={handleUnreadChange} />
        )}
        {activePage === 'reports' && <ReportsPage />}
        {activePage === 'subscription' && <SubscriptionPage />}
        {activePage === 'settings' && (
          <SettingsPage notify={notify} onBrandingUpdated={handleBrandingUpdated} />
        )}
        {activePage === 'branding' && (
          <BrandingPage
            notify={notify}
            theme={theme}
            onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
            onBrandingUpdated={handleBrandingUpdated}
          />
        )}
        {activePage === 'customization' && (
          <CustomizationPage notify={notify} canManage={['admin', 'super'].includes(session.role_mode)} />
        )}
      </DashboardLayout>
      <Toast toast={toast} onDismiss={() => setToast(null)} />
    </>
  )
}
