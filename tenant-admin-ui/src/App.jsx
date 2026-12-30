import { useCallback, useEffect, useMemo, useState } from 'react'
import { Toast } from './components/Toast'
import { DashboardLayout } from './layouts/DashboardLayout'
import { AccountPage } from './pages/Account/AccountPage'
import { AppsPage } from './pages/Applications/AppsPage'
import { ForcePasswordChangeScreen } from './pages/Auth/ForcePasswordChangeScreen'
import { BrandingPage } from './pages/Branding/BrandingPage'
import { CustomizationPage } from './pages/Customization/CustomizationPage'
import { DashboardPage } from './pages/Dashboard/DashboardPage'
import { InventoryPage } from './pages/Inventory/InventoryPage'
import { MastersPage } from './pages/Masters/MastersPage'
import { NotificationsPage } from './pages/Notifications/NotificationsPage'
import { OrdersPage } from './pages/Orders/OrdersPage'
import { ReportsPage } from './pages/Reports/ReportsPage'
import { RolesPage } from './pages/Roles/RolesPage'
import { SalesPage } from './pages/Sales/SalesPage'
import { SettingsPage } from './pages/Settings/SettingsPage'
import { SubscriptionPage } from './pages/Subscription/SubscriptionPage'
import { UsersPage } from './pages/Users/UsersPage'
import { WorkflowsPage } from './pages/Workflows/WorkflowsPage'
import { CalendarPage } from './pages/Workspace/CalendarPage'
import { ChatPage } from './pages/Workspace/ChatPage'
import { EmailPage } from './pages/Workspace/EmailPage'
import { WorkspaceModulePage } from './pages/Workspace/WorkspaceModulePage'
import { apiGet, getBootContext, logoutSession } from './services/api'

const VALID_PAGES = new Set([
  'overview',
  'chat',
  'email',
  'todo',
  'calendar',
  'files',
  'masters',
  'inventory',
  'sales',
  'orders',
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
  'account',
])

function parseHashRoute() {
  const raw = window.location.hash.replace(/^#/, '')
  const [page = '', param = ''] = raw.split('/')
  return { page, param }
}

function readRawHashPage() {
  return parseHashRoute().page
}

function readInitialPage() {
  const hash = readRawHashPage()
  return VALID_PAGES.has(hash) ? hash : 'overview'
}

function readInitialParam() {
  return parseHashRoute().param || ''
}

export default function App() {
  const [session, setSession] = useState(() => getBootContext())
  const [bootError, setBootError] = useState('')
  const [activePage, setActivePage] = useState(readInitialPage)
  const [routeParam, setRouteParam] = useState(readInitialParam)
  const [branding, setBranding] = useState(() => getBootContext()?.branding || null)
  const [theme, setTheme] = useState(() => localStorage.getItem('netryxTenantTheme') || 'light')
  const [toast, setToast] = useState(null)
  const [commBadges, setCommBadges] = useState({ chat: 0, email: 0 })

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
    const onHash = () => {
      const parsed = parseHashRoute()
      setActivePage(VALID_PAGES.has(parsed.page) ? parsed.page : 'overview')
      setRouteParam(parsed.param || '')
    }
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  // Keep the top notification bell and Chat/Email unread badges fresh without logout/login.
  const hasSessionUser = Boolean(session?.user && !session?.must_change_password)
  const refreshCommBadges = useCallback(() => {
    if (!hasSessionUser) return
    apiGet('netryx.tenant_api.communication.get_communication_unread_counts')
      .then((res) => {
        if (!res) return
        setCommBadges({ chat: res.chat_unread || 0, email: res.email_unread || 0 })
        if (typeof res.unread_notifications === 'number') {
          setSession((prev) =>
            prev && prev.unread_notifications !== res.unread_notifications
              ? { ...prev, unread_notifications: res.unread_notifications }
              : prev,
          )
        }
      })
      .catch(() => {})
  }, [hasSessionUser])

  useEffect(() => {
    if (!hasSessionUser) return undefined
    const refreshBadge = () => {
      if (document.visibilityState !== 'visible') return
      refreshCommBadges()
    }
    refreshBadge()
    const timer = setInterval(refreshBadge, 30000)
    window.addEventListener('focus', refreshBadge)
    document.addEventListener('visibilitychange', refreshBadge)
    return () => {
      clearInterval(timer)
      window.removeEventListener('focus', refreshBadge)
      document.removeEventListener('visibilitychange', refreshBadge)
    }
  }, [hasSessionUser, refreshCommBadges])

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

  const staffAllowedList = useMemo(() => {
    if (!isStaff) return []
    const list = Array.isArray(session?.allowed_pages) ? session.allowed_pages : ['account']
    return list.filter((p) => VALID_PAGES.has(p))
  }, [isStaff, session])

  const staffAllowedPages = useMemo(
    () => (isStaff ? new Set(staffAllowedList) : null),
    [isStaff, staffAllowedList],
  )

  const navigate = (target) => {
    const [page = '', param = ''] = String(target || '').replace(/^#/, '').split('/')
    if (!VALID_PAGES.has(page)) return
    if (isStaff && staffAllowedPages && !staffAllowedPages.has(page)) {
      notify('You do not have permission to open that module.', 'error')
      return
    }
    window.location.hash = param ? `${page}/${param}` : page
    setActivePage(page)
    setRouteParam(param || '')
  }

  const clearRouteParam = useCallback(() => {
    setRouteParam('')
    const currentPage = readRawHashPage()
    if (currentPage && window.location.hash.includes('/')) {
      window.history.replaceState(null, '', `#${currentPage}`)
    }
  }, [])

  const handleBrandingUpdated = (next) => {
    setBranding((prev) => ({ ...(prev || {}), ...next }))
  }

  const handleUnreadChange = useCallback((count) => {
    setSession((prev) => (prev ? { ...prev, unread_notifications: count } : prev))
  }, [])

  const handleSessionUpdated = useCallback((patch) => {
    setSession((prev) => (prev ? { ...prev, ...patch } : prev))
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

  if (session.must_change_password && session.role_mode !== 'super') {
    const handlePasswordChangeDone = async () => {
      try {
        const refreshed = await apiGet('netryx.tenant_api.auth.get_session_context')
        if (refreshed?.role_mode === 'super') {
          window.location.replace('/netryx')
          return
        }
        setSession(refreshed)
        if (refreshed?.branding) setBranding(refreshed.branding)
        notify('Password updated successfully. Welcome to your workspace.', 'success')
      } catch {
        window.location.replace('/tenant')
      }
    }

    return (
      <>
        <ForcePasswordChangeScreen
          session={session}
          branding={branding}
          onComplete={handlePasswordChangeDone}
          onLogout={logoutSession}
        />
        <Toast toast={toast} onDismiss={() => setToast(null)} />
      </>
    )
  }

  if (isStaff) {
    const rawHash = readRawHashPage()
    const defaultStaffPage = staffAllowedList[0] || 'account'
    const isExplicitlyDenied = Boolean(rawHash) && !staffAllowedPages?.has(rawHash)
    const staffPage = !rawHash
      ? defaultStaffPage
      : staffAllowedPages?.has(activePage)
        ? activePage
        : defaultStaffPage
    const panelTitle = session?.is_sales_role ? 'Sales Workspace' : 'Staff Workspace'
    return (
      <>
        <DashboardLayout
          activePage={isExplicitlyDenied ? '' : staffPage}
          onNavigate={navigate}
          session={session}
          branding={branding}
          theme={theme}
          onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
          onLogout={logoutSession}
          allowedPages={staffAllowedPages}
          panelLabel={panelTitle}
          badges={commBadges}
        >
          {isExplicitlyDenied ? (
            <div className="nx-page">
              <div className="nx-card">
                <h1>Access Restricted</h1>
                <p className="nx-muted">
                  You do not have permission to access <strong>#{rawHash}</strong>. Contact your Tenant Admin to request access.
                </p>
                <div style={{ marginTop: 12 }}>
                  <button type="button" className="nx-btn nx-btn-primary" onClick={() => navigate(defaultStaffPage)}>
                    Go to Permitted Workspace
                  </button>
                </div>
              </div>
            </div>
          ) : (
            <>
              {staffPage === 'overview' && <DashboardPage onNavigate={navigate} />}
              {staffPage === 'chat' && (
                <ChatPage
                  notify={notify}
                  currentUser={session.user}
                  initialRoomId={routeParam}
                  onClearRouteParam={clearRouteParam}
                  onUnreadChange={(n) => setCommBadges((prev) => ({ ...prev, chat: n }))}
                  onReadRefresh={refreshCommBadges}
                />
              )}
              {staffPage === 'email' && (
                <EmailPage
                  notify={notify}
                  initialEmailId={routeParam}
                  onClearRouteParam={clearRouteParam}
                  onUnreadChange={refreshCommBadges}
                />
              )}
              {staffPage === 'todo' && (
                <WorkspaceModulePage
                  module="todo"
                  notify={notify}
                  currentUser={session.user}
                  initialTaskId={routeParam}
                  onClearRouteParam={clearRouteParam}
                />
              )}
              {staffPage === 'calendar' && (
                <CalendarPage
                  notify={notify}
                  currentUser={session.user}
                  initialEventId={routeParam}
                  onClearRouteParam={clearRouteParam}
                />
              )}
              {staffPage === 'notifications' && (
                <NotificationsPage
                  notify={notify}
                  onNavigate={navigate}
                  onUnreadChange={handleUnreadChange}
                  staffMode
                />
              )}
              {staffPage === 'files' && <WorkspaceModulePage module="files" />}
              {staffPage === 'workflows' && <WorkflowsPage notify={notify} staffMode currentUser={session.user} />}
              {staffPage === 'reports' && <ReportsPage staffMode />}
              {staffPage === 'masters' && <MastersPage notify={notify} />}
              {staffPage === 'inventory' && <InventoryPage notify={notify} />}
              {staffPage === 'sales' && <SalesPage notify={notify} />}
              {staffPage === 'orders' && <OrdersPage onNavigate={navigate} />}
              {staffPage === 'account' && (
                <AccountPage session={session} notify={notify} onSessionUpdated={handleSessionUpdated} />
              )}
            </>
          )}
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
        badges={commBadges}
      >
        {activePage === 'overview' && <DashboardPage onNavigate={navigate} />}
        {activePage === 'chat' && (
          <ChatPage
            notify={notify}
            currentUser={session.user}
            initialRoomId={routeParam}
            onClearRouteParam={clearRouteParam}
            onUnreadChange={(n) => setCommBadges((prev) => ({ ...prev, chat: n }))}
            onReadRefresh={refreshCommBadges}
          />
        )}
        {activePage === 'email' && (
          <EmailPage
            notify={notify}
            initialEmailId={routeParam}
            onClearRouteParam={clearRouteParam}
            onUnreadChange={refreshCommBadges}
          />
        )}
        {activePage === 'todo' && (
          <WorkspaceModulePage
            module="todo"
            notify={notify}
            currentUser={session.user}
            initialTaskId={routeParam}
            onClearRouteParam={clearRouteParam}
          />
        )}
        {activePage === 'calendar' && (
          <CalendarPage
            notify={notify}
            currentUser={session.user}
            initialEventId={routeParam}
            onClearRouteParam={clearRouteParam}
          />
        )}
        {activePage === 'masters' && <MastersPage notify={notify} />}
        {activePage === 'inventory' && <InventoryPage notify={notify} />}
        {activePage === 'sales' && <SalesPage notify={notify} />}
        {activePage === 'orders' && <OrdersPage onNavigate={navigate} />}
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
        {activePage === 'account' && (
          <AccountPage session={session} notify={notify} onSessionUpdated={handleSessionUpdated} />
        )}
      </DashboardLayout>
      <Toast toast={toast} onDismiss={() => setToast(null)} />
    </>
  )
}
