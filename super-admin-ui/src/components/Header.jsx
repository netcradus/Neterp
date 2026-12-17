import { useMemo, useState } from 'react'

const sectors = [
  'E-Commerce', 'Retail', 'Finance & Accounting', 'Banking & Payments',
  'Sales & CRM', 'Purchasing & Procurement', 'Inventory & Warehouse',
  'Real Estate', 'Hospital / Healthcare', 'School / Education',
  'Restaurant / Food Service', 'Food Delivery', 'Travel & Tourism',
  'Booking & Reservations', 'Enterprise / Corporate', 'HR & Payroll',
  'Logistics & Transportation', 'Manufacturing', 'Construction',
  'Hospitality / Hotels',
]

const superPages = [
  ['Dashboard', 'sa:Dashboard'],
  ['Tenants', 'sa:Tenants'],
  ['Plans', 'sa:Plans'],
  ['Billing', 'sa:Billing'],
  ['Sector packs', 'sa:Sector packs'],
  ['Usage and storage', 'sa:Usage and storage'],
  ['Backups', 'sa:Backups'],
  ['Support requests', 'sa:Support requests'],
  ['Announcements', 'sa:Announcements'],
  ['Platform team', 'sa:Platform team'],
  ['System health', 'sa:System health'],
  ['Users', 'main:Users'],
  ['Email', 'main:Email'],
  ['Chat', 'main:Chat'],
  ['Notifications', 'app:Notifications'],
  ['Calendar', 'app:Calendar'],
  ['To Do', 'app:To Do'],
  ['Kanban Board', 'app:Kanban Board'],
  ['Task', 'app:Task'],
  ['Event', 'app:Event'],
  ['Files', 'app:Files'],
  ['Layout', 'app:Layout'],
  ['Workflow & Approvals', 'main:Workflow & Approvals'],
  ['Reports & exports', 'main:Reports & exports'],
  ['Roles & permissions', 'main:Roles & permissions'],
  ['Subscription & usage', 'main:Subscription & usage'],
  ['Settings', 'sa:Settings'],
  ['Help & User Guide', 'help:Guide'],
]

const tenantPages = [
  ['Dashboard', 'main:Dashboard'],
  ['Users', 'main:Users'],
  ['Attendance', 'main:Attendance'],
  ['Email', 'main:Email'],
  ['Kanban Board', 'app:Kanban Board'],
  ['Chat', 'main:Chat'],
  ['Notifications', 'app:Notifications'],
  ['Calendar', 'app:Calendar'],
  ['To Do', 'app:To Do'],
  ['Event', 'app:Event'],
  ['Files', 'app:Files'],
  ['Layout', 'app:Layout'],
  ['Workflow & Approvals', 'main:Workflow & Approvals'],
  ['Settings', 'main:Settings'],
  ['Help & User Guide', 'help:Guide'],
]

function Icon({ name }) {
  const paths = {
    search: <><circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" /></>,
    chat: <><path d="M21 11.5a8.5 8.5 0 0 1-12.3 7.6L3 21l1.9-5.7A8.5 8.5 0 1 1 21 11.5Z" /></>,
    bell: <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4" /></>,
    sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M2 12h2m16 0h2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4m0-14.2-1.4 1.4M6.3 17.7l-1.4 1.4" /></>,
    moon: <path d="M20.9 13A9 9 0 0 1 11 3.1 9 9 0 1 0 20.9 13Z" />,
    fullscreen: <><path d="M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5" /></>,
    plus: <><path d="M12 5v14M5 12h14" /></>,
    user: <><circle cx="12" cy="8" r="4" /><path d="M4 21a8 8 0 0 1 16 0" /></>,
    logout: <><path d="M10 17l5-5-5-5m5 5H3m9-9h7a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-7" /></>,
    chevron: <path d="m7 10 5 5 5-5" />,
  }

  return (
    <svg className="header-icon" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"
      strokeLinejoin="round" aria-hidden="true">
      {paths[name]}
    </svg>
  )
}

export default function Header({
  activePage,
  onNavigate,
  viewRole = 'super',
  onRoleChange,
  selectedSector = 'Travel & Tourism',
  onSectorChange,
}) {
  const [query, setQuery] = useState('')
  const [openMenu, setOpenMenu] = useState('')
  const [darkMode, setDarkMode] = useState(() => {
    const savedTheme = localStorage.getItem('netryx-super-admin-theme')
    const theme = savedTheme || 'dark'
    document.documentElement.dataset.theme = theme
    return theme === 'dark'
  })

  const roleLabel = viewRole === 'super'
    ? 'Super Admin'
    : viewRole === 'admin' ? 'Admin' : 'Member'

  const filteredPages = useMemo(() => {
    const pages = viewRole === 'super'
      ? superPages
      : tenantPages.filter(([label]) => viewRole === 'admin' || label !== 'Users')

    const value = query.trim().toLowerCase()
    return value
      ? pages.filter(([label]) => label.toLowerCase().includes(value))
      : []
  }, [query, viewRole])

  const navigate = (route) => {
    onNavigate?.(route)
    setQuery('')
    setOpenMenu('')
  }

  const toggleMenu = (name) => {
    setOpenMenu((current) => current === name ? '' : name)
  }

  const changeRole = (role) => {
    onRoleChange?.(role)
    setOpenMenu('')
    setQuery('')
  }

  const toggleTheme = () => {
    const next = !darkMode
    const theme = next ? 'dark' : 'light'
    document.documentElement.dataset.theme = theme
    localStorage.setItem('netryx-super-admin-theme', theme)
    setDarkMode(next)
  }

  const toggleFullscreen = () => {
    if (document.fullscreenElement) {
      document.exitFullscreen?.()
    } else {
      document.documentElement.requestFullscreen?.()
    }
  }

  return (
    <header className="topbar netryx-topbar">
      <div className="header-search-area">
        <div className="header-search">
          <Icon name="search" />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && filteredPages[0]) {
                navigate(filteredPages[0][1])
              }
              if (event.key === 'Escape') setQuery('')
            }}
            placeholder="Search menu..."
            aria-label="Search menu"
          />
          <kbd>Ctrl K</kbd>
        </div>

        {query.trim() && (
          <div className="header-search-results">
            {filteredPages.length ? filteredPages.map(([label, route]) => (
              <button type="button" key={route} onClick={() => navigate(route)}>
                {label}
              </button>
            )) : <span>No matching pages</span>}
          </div>
        )}
      </div>

      <div className="header-context">
        <div className="header-role-wrap">
          <button
            type="button"
            className="header-context-button"
            aria-expanded={openMenu === 'role'}
            onClick={() => toggleMenu('role')}
          >
            <span className="header-role-dot" />
            {roleLabel}
            <Icon name="chevron" />
          </button>

          {openMenu === 'role' && (
            <div className="header-dropdown role-dropdown">
              <strong>Switch interface preview</strong>
              {[
                ['super', 'Super Admin'],
                ['admin', 'Admin'],
                ['member', 'Member'],
              ].map(([value, label]) => (
                <button
                  type="button"
                  key={value}
                  className={viewRole === value ? 'selected' : ''}
                  onClick={() => changeRole(value)}
                >
                  <span>{label}</span>
                  {viewRole === value && <span aria-label="Current preview">✓</span>}
                </button>
              ))}
              <small>This changes the interface preview only. Frappe controls actual account permissions.</small>
            </div>
          )}
        </div>

        {viewRole === 'super' && (
          <label className="header-sector-select">
            <span>Sector</span>
            <select
              value={selectedSector}
              onChange={(event) => {
                onSectorChange?.(event.target.value)
                navigate(`sec:${event.target.value}:Dashboard`)
              }}
            >
              {sectors.map((item) => <option key={item}>{item}</option>)}
            </select>
          </label>
        )}
      </div>

      <div className="topbar-right header-actions">
        <div className="header-menu">
          <button
            type="button"
            className="header-icon-button"
            title="Quick Create"
            aria-label="Quick Create"
            onClick={() => toggleMenu('create')}
          >
            <Icon name="plus" />
          </button>
          {openMenu === 'create' && (
            <div className="header-dropdown">
              <strong>Quick Create</strong>
              <button type="button" onClick={() => navigate('app:Task')}>New task</button>
              <button type="button" onClick={() => navigate('app:Event')}>New event</button>
              <button type="button" onClick={() => navigate('main:Email')}>New email</button>
              {viewRole === 'super' && (
                <button type="button" onClick={() => navigate('sa:Tenants')}>New tenant</button>
              )}
              {viewRole === 'admin' && (
                <button type="button" onClick={() => navigate('main:Users')}>New user</button>
              )}
            </div>
          )}
        </div>

        <button
          type="button"
          className="header-icon-button"
          title="Chat"
          aria-label="Chat"
          onClick={() => navigate('main:Chat')}
        >
          <Icon name="chat" />
        </button>

        <div className="header-menu">
          <button
            type="button"
            className="header-icon-button notification-button"
            title="Notifications"
            aria-label="Notifications"
            onClick={() => toggleMenu('notifications')}
          >
            <Icon name="bell" />
          </button>
          {openMenu === 'notifications' && (
            <div className="header-dropdown">
              <strong>Notifications</strong>
              <p>No notifications are connected yet.</p>
              <button type="button" onClick={() => navigate('app:Notifications')}>
                Open notifications
              </button>
            </div>
          )}
        </div>

        <button
          type="button"
          className="header-icon-button"
          title="Toggle theme"
          aria-label="Toggle theme"
          onClick={toggleTheme}
        >
          <Icon name={darkMode ? 'moon' : 'sun'} />
        </button>

        <button
          type="button"
          className="header-icon-button"
          title="Fullscreen"
          aria-label="Fullscreen"
          onClick={toggleFullscreen}
        >
          <Icon name="fullscreen" />
        </button>

        <div className="header-menu">
          <button
            type="button"
            className="header-profile-button"
            aria-label="Profile menu"
            onClick={() => toggleMenu('profile')}
          >
            <span className="header-profile-avatar">
              {roleLabel.charAt(0)}
            </span>
            <span className="header-profile-label">{roleLabel}</span>
            <Icon name="chevron" />
          </button>
          {openMenu === 'profile' && (
            <div className="header-dropdown profile-dropdown">
              <strong>{roleLabel}</strong>
              <button type="button" onClick={() => navigate('profile:Me')}>
                <Icon name="user" /> Profile
              </button>
              <button type="button" onClick={() => navigate('security:Privacy')}>
                Security & Privacy
              </button>
              <button type="button" onClick={() => navigate(viewRole === 'super' ? 'sa:Settings' : 'main:Settings')}>
                App Settings
              </button>
              <button type="button" onClick={() => navigate('help:Guide')}>
                Help Guide
              </button>
              <div className="header-dropdown-divider" />
              <button
                type="button"
                className="header-logout"
                onClick={() => { window.location.href = '/api/method/logout' }}
              >
                <Icon name="logout" /> Sign Out
              </button>
            </div>
          )}
        </div>
      </div>

      <div className="header-page-context">
        <span>Netryx</span><span>/</span><strong>{activePage}</strong>
      </div>
    </header>
  )
}
