import { useState } from 'react'
import { Icon } from '../components/Icons'

const NAV_ITEMS = [
  { id: 'overview', label: 'Dashboard', icon: 'overview', section: 'Workspace' },
  { id: 'chat', label: 'Chat', icon: 'chat', section: 'Workspace' },
  { id: 'email', label: 'Email', icon: 'mail', section: 'Workspace' },
  { id: 'todo', label: 'To Do', icon: 'overview', section: 'Workspace' },
  { id: 'calendar', label: 'Calendar', icon: 'calendar', section: 'Workspace' },
  { id: 'files', label: 'Files', icon: 'reports', section: 'Workspace', staffOnly: true },
  { id: 'masters', label: 'Masters', icon: 'masters', section: 'ERP' },
  { id: 'inventory', label: 'Inventory & Stock', icon: 'inventory', section: 'ERP' },
  { id: 'sales', label: 'Sales', icon: 'masters', section: 'ERP' },
  { id: 'orders', label: 'Purchasing & Sales', icon: 'inventory', section: 'ERP' },
  { id: 'users', label: 'Users', icon: 'users', section: 'Workspace' },
  { id: 'roles', label: 'Roles & Permissions', icon: 'roles', section: 'Workspace' },
  { id: 'customization', label: 'Form Customization', icon: 'settings', section: 'Workspace' },
  { id: 'apps', label: 'Applications', icon: 'apps', section: 'Workspace' },
  { id: 'workflows', label: 'Workflows', icon: 'workflows', section: 'Workspace' },
  { id: 'notifications', label: 'Notifications', icon: 'bell', section: 'Workspace' },
  { id: 'reports', label: 'Reports & Audit', icon: 'reports', section: 'Workspace' },
  { id: 'account', label: 'My Account', icon: 'users', section: 'Workspace' },
  { id: 'subscription', label: 'Subscription', icon: 'subscription', section: 'Organization' },
  { id: 'settings', label: 'Tenant Settings', icon: 'settings', section: 'Organization' },
  { id: 'branding', label: 'Branding', icon: 'branding', section: 'Organization' },
]

export function DashboardLayout({
  activePage,
  onNavigate,
  session,
  branding,
  theme,
  onToggleTheme,
  onLogout,
  children,
  allowedPages = null,
  panelLabel = 'Tenant Admin',
  badges = {},
}) {
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const [navSearch, setNavSearch] = useState('')

  const orgName = branding?.business_name || session?.tenant?.name || 'Netryx Workspace'
  const logoSrc = branding?.logo || '/assets/netryx/images/netryx-icon-512.png'
  const userName = session?.full_name || session?.user || 'Tenant Admin'
  const roleLabel = session?.role_label || 'Tenant Admin'
  const initials = userName
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p.charAt(0).toUpperCase())
    .join('')

  const isStaffView = Boolean(allowedPages)
  const filteredNav = NAV_ITEMS.filter(
    (item) =>
      (!item.staffOnly || isStaffView) &&
      (!allowedPages || allowedPages.has(item.id)) &&
      item.label.toLowerCase().includes(navSearch.trim().toLowerCase()),
  )
  const canOpen = (id) => !allowedPages || allowedPages.has(id)
  const sections = ['Workspace', 'ERP', 'Organization']

  const handleSelect = (id) => {
    onNavigate(id)
    setMobileOpen(false)
  }

  return (
    <div className={`nx-shell${collapsed ? ' is-collapsed' : ''}`}>
      {mobileOpen ? (
        <div
          className="nx-sidebar-backdrop"
          onClick={() => setMobileOpen(false)}
          aria-hidden="true"
        />
      ) : null}

      <aside className={`nx-sidebar${mobileOpen ? ' is-mobile-open' : ''}`}>
        <div className="nx-brand">
          <img src={logoSrc} alt="" className="nx-brand-logo" />
          <div className="nx-brand-text">
            <strong>{orgName}</strong>
            <span>{panelLabel}</span>
          </div>
          <button
            type="button"
            className="nx-collapse-btn"
            onClick={() => setCollapsed((c) => !c)}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? '›' : '‹'}
          </button>
        </div>

        <nav className="nx-nav" aria-label={`${panelLabel} navigation`}>
          {sections.map((section) => {
            const items = filteredNav.filter((i) => i.section === section)
            if (!items.length) return null
            return (
              <div key={section} className="nx-nav-group">
                <div className="nx-nav-label">{section}</div>
                {items.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    className={`nx-nav-link${activePage === item.id ? ' is-active' : ''}`}
                    onClick={() => handleSelect(item.id)}
                  >
                    <span className="nx-nav-icon">
                      <Icon name={item.icon} size={18} />
                    </span>
                    <span className="nx-nav-text">{item.label}</span>
                    {badges?.[item.id] > 0 ? (
                      <span className="nx-nav-badge" style={{ marginLeft: 'auto' }}>
                        {badges[item.id] > 99 ? '99+' : badges[item.id]}
                      </span>
                    ) : null}
                  </button>
                ))}
              </div>
            )
          })}
        </nav>

        <div className="nx-sidebar-footer">
          <div className="nx-site-pill">
            <small>Tenant Site</small>
            <strong>{session?.tenant?.site || window.location.host}</strong>
          </div>
        </div>
      </aside>

      <div className="nx-main">
        <header className="nx-topbar">
          <div className="nx-topbar-left">
            <button
              type="button"
              className="nx-mobile-menu-btn"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
            >
              <Icon name="menu" size={20} />
            </button>
            <div className="nx-search-box">
              <Icon name="search" size={16} />
              <input
                type="search"
                value={navSearch}
                onChange={(e) => setNavSearch(e.target.value)}
                placeholder="Filter menu..."
                aria-label="Filter menu"
              />
            </div>
          </div>

          <div className="nx-topbar-right">
            <span className="nx-plan-chip">
              {session?.tenant?.plan || 'Standard'} Plan
            </span>

            {canOpen('notifications') ? (
              <button
                type="button"
                className="nx-icon-btn nx-bell-btn"
                onClick={() => handleSelect('notifications')}
                title="Notifications & Alerts"
                aria-label="Notifications"
                style={{ position: 'relative' }}
              >
                <Icon name="bell" size={18} />
                {session?.unread_notifications > 0 ? (
                  <span
                    style={{
                      position: 'absolute',
                      top: -4,
                      right: -4,
                      minWidth: 17,
                      height: 17,
                      borderRadius: 99,
                      background: 'var(--nx-primary)',
                      color: '#fff',
                      fontSize: 10,
                      fontWeight: 700,
                      display: 'inline-flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      padding: '0 4px',
                    }}
                  >
                    {session.unread_notifications > 99 ? '99+' : session.unread_notifications}
                  </span>
                ) : null}
              </button>
            ) : null}

            <button
              type="button"
              className="nx-icon-btn"
              onClick={onToggleTheme}
              title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
              aria-label="Toggle theme"
            >
              <Icon name={theme === 'dark' ? 'sun' : 'moon'} size={18} />
            </button>

            <button
              type="button"
              className="nx-user-chip"
              onClick={() => handleSelect('account')}
              title="Open My Account & Password settings"
              style={{ background: 'transparent', border: 'none', cursor: 'pointer', textAlign: 'left' }}
            >
              <span className="nx-avatar">{initials || 'TA'}</span>
              <div className="nx-user-meta">
                <strong>{userName}</strong>
                <small>{roleLabel}</small>
              </div>
            </button>

            <button
              type="button"
              className="nx-btn nx-btn-ghost"
              onClick={onLogout}
              title="Sign out"
            >
              <Icon name="logout" size={16} />
              <span className="nx-hide-sm">Sign Out</span>
            </button>
          </div>
        </header>

        <main className="nx-content">{children}</main>
      </div>
    </div>
  )
}
