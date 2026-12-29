import FinanceDashboard from './pages/FinanceDashboard'

import Announcements from './pages/Announcements'
import PlatformTeam from './pages/PlatformTeam'
import SystemHealth from './pages/SystemHealth'
import SupportRequests from './pages/SupportRequests'
import { useState } from 'react'
import Sidebar from './components/Sidebar'
import Header from './components/Header'
import Dashboard from './pages/Dashboard'
import Tenants from './pages/Tenants'
import Plans from './pages/Plans'
import Billing from './pages/Billing'
import SectorPacks from './pages/SectorPacks'
import ECommerceDashboard from './pages/ECommerceDashboard'
import ECommercePassbook from './pages/ECommercePassbook'
import ECommerceRevenueLedger from './pages/ECommerceRevenueLedger'
import ECommerceModulePage from './pages/ECommerceModulePage'
import ECommerceModuleBook from './pages/ECommerceModuleBook'
import RetailDashboard from './pages/RetailDashboard'
import RetailPassbook from './pages/RetailPassbook'
import RetailRevenueLedger from './pages/RetailRevenueLedger'
import EducationDashboard from './pages/EducationDashboard'
import HealthcareDashboard from './pages/HealthcareDashboard'
import RealEstateDashboard from './pages/RealEstateDashboard'
import InventoryDashboard from './pages/InventoryDashboard'
import ProcurementDashboard from './pages/ProcurementDashboard'
import SalesCRMDashboard from './pages/SalesCRMDashboard'
import BankingDashboard from './pages/BankingDashboard'
import UsageStorage from './pages/UsageStorage'
import Backups from './pages/Backups'

function getPageTitle(route) {
  if (route.startsWith('sec:')) {
    const [, sector, module] = route.split(':')
    return `${sector} / ${module}`
  }
  if (route.startsWith('sa:')) return route.slice(3)
  if (route.startsWith('main:')) return route.slice(5)
  if (route.startsWith('app:')) return route.slice(4)
  if (route === 'help:Guide') return 'Help & User Guide'
  return route
}

export default function App() {
  const [viewRole, setViewRole] = useState('super')
  const [activePage, setActivePage] = useState('sa:Dashboard')
  const [selectedSector, setSelectedSector] = useState('Travel & Tourism')

  const pageTitle = getPageTitle(activePage)
  const isSuperAdmin = viewRole === 'super'

  const changeRole = (role) => {
    setViewRole(role)
    setActivePage(role === 'super' ? 'sa:Dashboard' : 'main:Dashboard')
  }

  const navigate = (route) => {
    if (route.startsWith('sec:')) {
      const [, sector] = route.split(':')
      setSelectedSector(sector)
    }
    setActivePage(route)
  }

  return (
    <div className="app-shell">
      <Sidebar
        activePage={activePage}
        onNavigate={navigate}
        viewRole={viewRole}
        selectedSector={selectedSector}
      />

      <main className="main-area">
        <Header
          activePage={pageTitle}
          onNavigate={navigate}
          viewRole={viewRole}
          onRoleChange={changeRole}
          selectedSector={selectedSector}
          onSectorChange={setSelectedSector}
        />

        {isSuperAdmin && activePage === 'sec:Finance & Accounting:Dashboard' ? (
          <FinanceDashboard onNavigate={navigate} />
        ) : isSuperAdmin && activePage === 'sec:Banking & Payments:Dashboard' ? (
          <BankingDashboard onNavigate={navigate} />
        ) : isSuperAdmin && activePage === 'sec:Sales & CRM:Dashboard' ? (
          <SalesCRMDashboard onNavigate={navigate} />
        ) : isSuperAdmin && activePage === 'sec:Purchasing & Procurement:Dashboard' ? (
          <ProcurementDashboard onNavigate={navigate} />
        ) : isSuperAdmin && activePage === 'sec:Inventory & Warehouse:Dashboard' ? (
          <InventoryDashboard onNavigate={navigate} />
        ) : isSuperAdmin && activePage === 'sec:Real Estate:Dashboard' ? (
          <RealEstateDashboard onNavigate={navigate} />
        ) : isSuperAdmin && activePage === 'sec:Hospital / Healthcare:Dashboard' ? (
          <HealthcareDashboard onNavigate={navigate} />
        ) : isSuperAdmin && activePage === 'sec:School / Education:Dashboard' ? (
          <EducationDashboard onNavigate={navigate} />
        ) : isSuperAdmin && activePage === 'sec:Retail:Dashboard' ? (
          <RetailDashboard onNavigate={navigate} />
        ) : isSuperAdmin && activePage === 'sec:E-Commerce:Dashboard' ? (
          <ECommerceDashboard onNavigate={navigate} />
        ) : isSuperAdmin && activePage === 'sec:E-Commerce:Passbook' ? (
          <ECommercePassbook onNavigate={navigate} />
        ) : isSuperAdmin && activePage === 'sec:E-Commerce:RevenueLedger' ? (
          <ECommerceRevenueLedger onNavigate={navigate} />
        ) : isSuperAdmin && activePage === 'sec:Retail:Passbook' ? (
          <RetailPassbook onNavigate={navigate} />
        ) : isSuperAdmin && activePage === 'sec:Retail:RevenueLedger' ? (
          <RetailRevenueLedger onNavigate={navigate} />
        ) : isSuperAdmin && /^sec:Retail:(Products|Customers|Sales|Inventory|Purchases|Returns)Book$/.test(activePage) ? (
          <ECommerceModuleBook
            module={activePage.split(':')[2].replace(/Book$/, '')}
            sector="Retail"
            onNavigate={navigate}
          />
        ) : isSuperAdmin && /^sec:Retail:(Products|Customers|Sales|Inventory|Purchases|Returns)$/.test(activePage) ? (
          <ECommerceModulePage
            module={activePage.split(':')[2]}
            sector="Retail"
            onNavigate={navigate}
          />
        ) : isSuperAdmin && /^sec:E-Commerce:(Products|Customers|Orders|Payments|Returns|Inventory)Book$/.test(activePage) ? (
          <ECommerceModuleBook
            module={activePage.split(':')[2].replace(/Book$/, '')}
            onNavigate={navigate}
          />
        ) : isSuperAdmin && /^sec:E-Commerce:(Products|Customers|Orders|Payments|Returns|Inventory)$/.test(activePage) ? (
          <ECommerceModulePage
            module={activePage.split(':')[2]}
            onNavigate={navigate}
          />
        ) : isSuperAdmin && /^sec:Sales & CRM:(Leads|Opportunities|Customers|Sales|Activities & Follow-ups)Book$/.test(activePage) ? (
          <ECommerceModuleBook
            module={activePage.split(':')[2].replace(/Book$/, '')}
            sector="Sales & CRM"
            onNavigate={navigate}
          />
        ) : isSuperAdmin && /^sec:Sales & CRM:(Leads|Opportunities|Customers|Sales|Activities & Follow-ups)$/.test(activePage) ? (
          <ECommerceModulePage
            module={activePage.split(':')[2]}
            sector="Sales & CRM"
            onNavigate={navigate}
          />
        ) : isSuperAdmin && activePage === 'sa:Dashboard' ? (
          <Dashboard onNavigate={navigate} />
        ) : isSuperAdmin && activePage === 'sa:Tenants' ? (
          <div className="page-content">
            <Tenants />
          </div>
        ) : isSuperAdmin && activePage === 'sa:Plans' ? (
          <div className="page-content sa-plans-content">
            <Plans />
          </div>
        ) : isSuperAdmin && activePage === 'sa:Billing' ? (
          <div className="page-content billing-page-content">
            <Billing />
          </div>
        ) : isSuperAdmin && activePage === 'sa:Sector packs' ? (
          <div className="page-content">
            <SectorPacks />
          </div>
        ) : isSuperAdmin && activePage === 'sa:Usage and storage' ? (
          <div className="page-content">
            <UsageStorage />
          </div>
        ) : isSuperAdmin && activePage === 'sa:Backups' ? (
          <div className="page-content">
            <Backups />
          </div>
        ) : isSuperAdmin && activePage === 'sa:Support requests' ? (
          <div className="page-content">
            <SupportRequests />
          </div>
        ) : isSuperAdmin && activePage === 'sa:Announcements' ? (
          <div className="page-content">
            <Announcements />
          </div>
        ) : isSuperAdmin && activePage === 'sa:Platform team' ? (
          <div className="page-content">
            <PlatformTeam />
          </div>
        ) : isSuperAdmin && activePage === 'sa:System health' ? (
          <div className="page-content">
            <SystemHealth />
          </div>
        ) : (
          <div className="page-content">
            <section className="panel coming-soon">
              <h2>{pageTitle}</h2>
              <p className="muted">
                {isSuperAdmin
                  ? 'This Super Admin module is being migrated. Its original layout and available functionality will be restored in the next steps.'
                  : `You are previewing the ${viewRole === 'admin' ? 'Admin' : 'Member'} interface. This is a visual preview only; actual access is controlled by your Frappe login and permissions.`}
              </p>
            </section>
          </div>
        )}
      </main>
    </div>
  )
}
