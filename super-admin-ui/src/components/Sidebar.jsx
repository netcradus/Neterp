import { useState } from 'react'

const sectors = {
  'E-Commerce': ['Products', 'Customers', 'Orders', 'Payments', 'Returns', 'Inventory'],
  Retail: ['Products', 'Customers', 'Sales', 'Inventory', 'Purchases', 'Returns'],
  'Finance & Accounting': ['Accounts', 'Invoices', 'Expenses', 'Payments', 'Reports'],
  'Banking & Payments': ['Bank Accounts', 'Reconciliation', 'Payments'],
  'Sales & CRM': ['Leads', 'Opportunities', 'Customers', 'Sales', 'Activities & Follow-ups'],
  'Purchasing & Procurement': ['Suppliers', 'Purchase Requests', 'Purchase Orders', 'Goods Receipt', 'Payments'],
  'Inventory & Warehouse': ['Products', 'Warehouses', 'Stock', 'Receiving & Dispatch'],
  'Real Estate': ['Properties', 'Units', 'Tenants', 'Leases', 'Maintenance'],
  'Hospital / Healthcare': ['Patients', 'Doctors', 'Appointments', 'Admissions', 'Billing'],
  'School / Education': ['Students', 'Teachers', 'Classes', 'Attendance', 'Fees', 'Exams'],
  'Restaurant / Food Service': ['Menu', 'Tables', 'Orders', 'Kitchen', 'Billing'],
  'Food Delivery': ['Restaurants', 'Customers', 'Orders', 'Delivery', 'Delivery Partners'],
  'Travel & Tourism': ['Packages', 'Hotels', 'Transport', 'Bookings', 'Customers'],
  'Booking & Reservations': ['Services', 'Availability', 'Customers', 'Reservations', 'Payments'],
  'Enterprise / Corporate': ['Companies & Branches', 'Employees', 'Projects', 'Assets', 'Expenses'],
  'HR & Payroll': ['Employees', 'Attendance', 'Leave', 'Payroll'],
  'Logistics & Transportation': ['Shipments', 'Vehicles', 'Drivers', 'Routes', 'Tracking'],
  Manufacturing: ['Products', 'Bill of Materials', 'Production', 'Quality Control', 'Inventory'],
  Construction: ['Projects', 'Sites', 'Contractors', 'Materials', 'Expenses'],
  'Hospitality / Hotels': ['Rooms', 'Guests', 'Reservations', 'Housekeeping', 'Billing'],
}

const platformItems = [
  ['sa:Dashboard', 'Dashboard'],
  ['sa:Tenants', 'Tenants'],
  ['sa:Plans', 'Plans'],
  ['sa:Billing', 'Billing'],
]

const moreItems = [
  'Sector packs',
  'Usage and storage',
  'Backups',
  'Support requests',
  'Announcements',
  'Platform team',
  'System health',
]



const applications = [
  ['main:Chat', 'Chat'],
  ['app:Notifications', 'Notifications'],
  ['app:Calendar', 'Calendar'],
  ['app:To Do', 'To Do'],
  ['app:Event', 'Event'],
  ['app:Files', 'Files'],
  ['app:Layout', 'Layout'],
]

function NavIcon({ name }) {
  const paths = {
    dashboard: <><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/></>,
    users: <><circle cx="12" cy="7" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></>,
    chat: <path d="M21 11.5a8.5 8.5 0 0 1-12.3 7.6L3 21l1.9-5.7A8.5 8.5 0 1 1 21 11.5Z"/>,
    email: <><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/></>,
    calendar: <><rect x="3" y="4" width="18" height="17" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></>,
    tasks: <><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></>,
    tenant: <path d="M3 21h18M5 21V7l7-4 7 4v14M9 9h.01M15 9h.01M9 13h.01M15 13h.01M10 21v-4h4v4"/>,
    billing: <><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18M7 15h3"/></>,
    workflow: <><circle cx="6" cy="6" r="3"/><circle cx="18" cy="18" r="3"/><path d="M9 6h4a3 3 0 0 1 3 3v6a3 3 0 0 0 3 3"/></>,
    files: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h8"/></>,
    help: <><circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 4.4 1.6c-1.2 1.2-1.9 1.5-1.9 3.4M12 17.5h.01"/></>,
    default: <><circle cx="12" cy="12" r="8"/><path d="M12 8v8M8 12h8"/></>,
  }

  const key = /dashboard/i.test(name) ? 'dashboard'
    : /user|member/i.test(name) ? 'users'
    : /chat/i.test(name) ? 'chat'
    : /email/i.test(name) ? 'email'
    : /calendar|event/i.test(name) ? 'calendar'
    : /task|to do|kanban|attendance/i.test(name) ? 'tasks'
    : /tenant/i.test(name) ? 'tenant'
    : /billing|plan|subscription/i.test(name) ? 'billing'
    : /workflow|approval/i.test(name) ? 'workflow'
    : /file|report/i.test(name) ? 'files'
    : /help/i.test(name) ? 'help'
    : 'default'

  return (
    <span className="nav-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
        strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        {paths[key]}
      </svg>
    </span>
  )
}

function NavLink({ id, label, activePage, onNavigate }) {
  const active = activePage === id || activePage === label

  return (
    <button
      type="button"
      className={`legacy-nav-link ${active ? 'active' : ''}`}
      onClick={() => onNavigate(id)}
      title={label}
    >
      <NavIcon name={label} />
      <span className="nav-label">{label}</span>
    </button>
  )
}

function NavGroup({ label, open, onToggle, children }) {
  return (
    <div className={`legacy-nav-group ${open ? 'expanded' : ''}`}>
      <button type="button" className="legacy-nav-group-title" onClick={onToggle}>
        <NavIcon name={label} />
        <span className="nav-label">{label}</span>
        <span className="nav-chevron">›</span>
      </button>
      {open && <div className="legacy-nav-children">{children}</div>}
    </div>
  )
}

export default function Sidebar({
  activePage,
  onNavigate,
  viewRole = 'super',
  selectedSector = 'Travel & Tourism',
}) {
  const [moreOpen, setMoreOpen] = useState(false)
  const [applicationsOpen, setApplicationsOpen] = useState(false)
  const [openSector, setOpenSector] = useState('Travel & Tourism')
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)

  const roleTitle = viewRole === 'super'
    ? 'Super Admin'
    : viewRole === 'admin' ? 'Admin' : 'Member'

  const navigate = (id) => {
    onNavigate(id)
    setMobileOpen(false)
  }

  const renderApplications = () => (
    <NavGroup
      label="Applications"
      open={applicationsOpen}
      onToggle={() => setApplicationsOpen((value) => !value)}
    >
      {applications.map(([id, label]) => (
        <NavLink key={id} id={id} label={label}
          activePage={activePage} onNavigate={navigate}/>
      ))}
    </NavGroup>
  )

  const renderSelectedSector = () => (
    <>
      <div className="nav-caption">{selectedSector}</div>
      {['Dashboard', ...(sectors[selectedSector] || [])].map((module) => (
        <NavLink
          key={module}
          id={`sec:${selectedSector}:${module}`}
          label={module}
          activePage={activePage}
          onNavigate={navigate}
        />
      ))}
    </>
  )

  return (
    <>
      <button
        type="button"
        className={`sidebar-backdrop ${mobileOpen ? 'visible' : ''}`}
        aria-label="Close navigation"
        onClick={() => setMobileOpen(false)}
      />

      <aside className={`sidebar legacy-sidebar ${collapsed ? 'collapsed' : ''} ${mobileOpen ? 'mobile-open' : ''}`}>
        <div className="brand">
          <img src="/assets/netryx/images/netryx-icon-512.png" alt="Netryx"/>
          <span className="brand-name">Netryx</span>
          <button
            type="button"
            className="sidebar-toggle"
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            onClick={() => setCollapsed((value) => !value)}
          >
            {collapsed ? '›' : '‹'}
          </button>
        </div>

        <nav className="navigation legacy-navigation">
          {viewRole === 'super' ? (
            <>
              <div className="nav-caption">SUPER ADMIN</div>
              {platformItems.map(([id, label]) => (
                <NavLink key={id} id={id} label={label}
                  activePage={activePage} onNavigate={navigate}/>
              ))}



              <NavGroup label="More" open={moreOpen}
                onToggle={() => setMoreOpen((value) => !value)}>
                {moreItems.map((label) => (
                  <NavLink key={label} id={`sa:${label}`} label={label}
                    activePage={activePage} onNavigate={navigate}/>
                ))}
              </NavGroup>


              <div className="nav-caption">MAIN</div>
              <NavLink id="main:Dashboard" label="Dashboard"
                activePage={activePage} onNavigate={navigate}/>
              <NavLink id="main:Users" label="Users"
                activePage={activePage} onNavigate={navigate}/>
              <NavLink id="main:Email" label="Email"
                activePage={activePage} onNavigate={navigate}/>

              {renderApplications()}

              <NavLink id="main:Workflow & Approvals" label="Workflow & Approvals"
                activePage={activePage} onNavigate={navigate}/>
              <NavLink id="main:Reports & exports" label="Reports & exports"
                activePage={activePage} onNavigate={navigate}/>
              <NavLink id="main:Roles & permissions" label="Roles & permissions"
                activePage={activePage} onNavigate={navigate}/>
              <NavLink id="main:Subscription & usage" label="Subscription & usage"
                activePage={activePage} onNavigate={navigate}/>

              <div className="nav-caption">SECTORS</div>
              {Object.entries(sectors).map(([sector, modules]) => (
                <NavGroup key={sector} label={sector}
                  open={openSector === sector}
                  onToggle={() => setOpenSector((value) => value === sector ? '' : sector)}>
                  <NavLink id={`sec:${sector}:Dashboard`} label="Dashboard"
                    activePage={activePage} onNavigate={navigate}/>
                  {modules.map((module) => (
                    <NavLink key={module} id={`sec:${sector}:${module}`}
                      label={module} activePage={activePage} onNavigate={navigate}/>
                  ))}
                </NavGroup>
              ))}
            </>
          ) : (
            <>
              <div className="nav-caption">
                {viewRole === 'admin' ? 'ADMIN PANEL' : 'MEMBER PANEL'}
              </div>

              <NavLink id="main:Dashboard" label="Dashboard"
                activePage={activePage} onNavigate={navigate}/>

              {viewRole === 'admin' && (
                <NavLink id="main:Users" label="Users"
                  activePage={activePage} onNavigate={navigate}/>
              )}

              <NavLink id="main:Attendance" label="Attendance"
                activePage={activePage} onNavigate={navigate}/>
              <NavLink id="main:Email" label="Email"
                activePage={activePage} onNavigate={navigate}/>
              <NavLink id="app:Kanban Board" label="Kanban Board"
                activePage={activePage} onNavigate={navigate}/>

              {renderApplications()}

              <NavLink id="main:Workflow & Approvals" label="Workflow & Approvals"
                activePage={activePage} onNavigate={navigate}/>

              {renderSelectedSector()}

              {viewRole === 'admin' && (
                <>
                  <NavLink id="main:Roles & permissions" label="Roles & permissions"
                    activePage={activePage} onNavigate={navigate}/>
                  <NavLink id="main:Subscription & usage" label="Subscription & usage"
                    activePage={activePage} onNavigate={navigate}/>
                </>
              )}

              <NavLink id="main:Settings" label="Settings"
                activePage={activePage} onNavigate={navigate}/>
            </>
          )}

          <NavLink id="help:Guide" label="Help & User Guide"
            activePage={activePage} onNavigate={navigate}/>
        </nav>

        <div className="sidebar-bottom">
          <div className="admin-avatar">
            {viewRole === 'super' ? 'S' : viewRole === 'admin' ? 'A' : 'M'}
          </div>
          <div className="admin-info">
            <strong>Current session</strong>
            <span>{roleTitle} interface preview</span>
          </div>
        </div>
      </aside>

      <button
        type="button"
        className="mobile-sidebar-open"
        aria-label="Open navigation"
        onClick={() => setMobileOpen(true)}
      >
        ☰
      </button>
    </>
  )
}
