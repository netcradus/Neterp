import { useEffect, useState } from 'react'

const packs = [
  ['E-Commerce', 'Shopping and online order management', 'Products, Customers, Orders, Payments, Returns, Inventory'],
  ['Retail', 'Store operations and sales management', 'Products, Customers, Sales, Inventory'],
  ['Finance & Accounting', 'Financial records and accounting workflows', 'Accounts, Invoices, Expenses, Payments, Reports'],
  ['Banking & Payments', 'Banking operations and reconciliation', 'Bank Accounts, Reconciliation, Payments'],
  ['Sales & CRM', 'Customer relationships and sales pipeline', 'Leads, Opportunities, Customers, Sales'],
  ['Purchasing & Procurement', 'Supplier and purchasing workflows', 'Suppliers, Purchase Requests, Purchase Orders, Goods Receipt, Payments'],
  ['Inventory & Warehouse', 'Stock and warehouse management', 'Products, Warehouses, Stock, Receiving & Dispatch'],
  ['Real Estate', 'Property and rental management', 'Properties, Units, Tenants, Leases, Maintenance'],
  ['Hospital / Healthcare', 'Healthcare and hospital operations', 'Patients, Doctors, Appointments, Admissions, Billing'],
  ['School / Education', 'Education and student management', 'Students, Teachers, Classes, Attendance, Fees, Exams'],
  ['Restaurant / Food Service', 'Restaurant and kitchen operations', 'Menu, Tables, Orders, Kitchen, Billing'],
  ['Food Delivery', 'Restaurant delivery operations', 'Restaurants, Customers, Orders, Delivery, Delivery Partners'],
  ['Travel & Tourism', 'Travel bookings and trip management', 'Packages, Hotels, Transport, Bookings, Customers'],
  ['Booking & Reservations', 'Service booking and reservation workflows', 'Services, Availability, Customers, Reservations, Payments'],
  ['Enterprise / Corporate', 'Multi-department business operations', 'Companies & Branches, Employees, Projects, Assets, Expenses'],
  ['HR & Payroll', 'Employee and payroll management', 'Employees, Attendance, Leave, Payroll'],
  ['Logistics & Transportation', 'Fleet and shipment management', 'Shipments, Vehicles, Drivers, Routes, Tracking'],
  ['Manufacturing', 'Production and quality management', 'Products, Bill of Materials, Production, Quality Control, Inventory'],
  ['Construction', 'Construction project operations', 'Projects, Sites, Contractors, Materials, Expenses'],
  ['Hospitality / Hotels', 'Hotel and guest management', 'Rooms, Guests, Reservations, Housekeeping, Billing'],
]

async function getTenants() {
  const response = await fetch('/api/method/netryx.super_admin_api.list_tenants', {
    credentials: 'include',
  })
  const result = await response.json()
  if (!response.ok || result.exc) throw new Error(result.message || 'Could not load tenants')
  const message = result.message
  return Array.isArray(message) ? message : message?.data || message?.tenants || []
}

export default function SectorPacks() {
  const [tenants, setTenants] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    getTenants()
      .then(setTenants)
      .catch((err) => setError(err.message || 'Could not load tenant information'))
      .finally(() => setLoading(false))
  }, [])

  const countFor = (sector) => tenants.filter((tenant) => {
    const sectors = tenant.sectors
    if (Array.isArray(sectors)) return sectors.some((item) =>
      (typeof item === 'string' ? item : item.sector || item.sector_name || item.name) === sector
    )
    if (typeof sectors === 'string') return sectors.split(',').map((s) => s.trim()).includes(sector)
    return false
  }).length

  return (
    <div className="platform-module-page">
      <div className="platform-module-heading">
        <div>
          <div className="platform-breadcrumb">Super Admin / Platform</div>
          <h1>Sector Packs</h1>
          <p>Explore the business modules available across Netryx sectors.</p>
        </div>
        <div className="platform-heading-stat">
          <strong>{packs.length}</strong>
          <span>Available sector packs</span>
        </div>
      </div>

      {error && <div className="platform-message error">{error}</div>}
      {loading && <div className="platform-message">Loading tenant usage…</div>}

      <div className="sector-pack-grid">
        {packs.map(([name, description, modules]) => {
          const moduleList = modules.split(', ')
          const tenantCount = countFor(name)
          return (
            <article className="sector-pack-card" key={name}>
              <div className="sector-pack-card-top">
                <div className="sector-pack-symbol">{name.slice(0, 1)}</div>
                <span className="sector-pack-module-count">{moduleList.length} modules</span>
              </div>
              <h3>{name}</h3>
              <p className="sector-pack-description">{description}</p>
              <div className="sector-pack-module-list">
                {moduleList.map((module) => <span key={module}>{module}</span>)}
              </div>
              <div className="sector-pack-card-footer">
                <span>Tenant usage</span>
                <strong>{loading ? '—' : tenantCount} {tenantCount === 1 ? 'tenant' : 'tenants'}</strong>
              </div>
            </article>
          )
        })}
      </div>
    </div>
  )
}
