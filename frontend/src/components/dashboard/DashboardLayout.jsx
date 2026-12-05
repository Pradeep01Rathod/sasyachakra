import { useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bell,
  CalendarClock,
  CloudRain,
  Factory,
  Home,
  LayoutDashboard,
  Menu,
  RefreshCw,
  Satellite,
  Settings as SettingsIcon,
  ShieldAlert,
  Sprout,
  Tractor,
  Users,
  Wheat,
  X,
} from 'lucide-react'
import { DashboardProvider, useDashboard } from '../../hooks/useDashboardContext'
import AlertPanel from './AlertPanel'
import '../../styles/dashboard.css'

const WORKSPACE_LINKS = [
  { to: '/dashboard', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/dashboard/farmers', label: 'Farmers', icon: Users },
  { to: '/dashboard/fields', label: 'Agricultural Fields', icon: Wheat },
  { to: '/dashboard/fleet', label: 'Machinery Fleet', icon: Tractor },
  { to: '/dashboard/buyers', label: 'Biomass Buyers', icon: Factory },
  { to: '/dashboard/scheduling', label: 'Smart Scheduling', icon: CalendarClock },
  { to: '/dashboard/rescue', label: 'Deadline Rescue', icon: ShieldAlert },
]

const INTELLIGENCE_LINKS = [
  { to: '/dashboard/satellite', label: 'Satellite (FIRMS)', icon: Satellite },
  { to: '/dashboard/weather', label: 'Weather Risk', icon: CloudRain },
  { to: '/dashboard/harvest', label: 'Harvest Estimation', icon: Activity },
  { to: '/dashboard/analytics', label: 'Impact & Benchmarks', icon: BarChart3 },
  { to: '/dashboard/settings', label: 'System & Demo', icon: SettingsIcon },
]

const PAGE_TITLES = {
  '/dashboard': 'Operations Overview',
  '/dashboard/farmers': 'Farmer Management',
  '/dashboard/fields': 'Agricultural Field Management',
  '/dashboard/fleet': 'Machinery & Transport Fleet',
  '/dashboard/buyers': 'Biomass Buyers',
  '/dashboard/scheduling': 'Smart Collection Scheduling & Progress',
  '/dashboard/rescue': 'Automatic Deadline Rescue Engine',
  '/dashboard/satellite': 'NASA FIRMS Satellite Intelligence',
  '/dashboard/weather': 'Open-Meteo Weather Intelligence',
  '/dashboard/harvest': 'Harvest & Residue Estimation',
  '/dashboard/analytics': 'Impact Analytics & Benchmarks',
  '/dashboard/settings': 'System Status & Demo Controls',
}

function ShellInner() {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [alertsOpen, setAlertsOpen] = useState(false)
  const location = useLocation()
  const { connected, alerts, loading, lastRefreshed, refreshAll, summary } = useDashboard()

  const pageTitle = PAGE_TITLES[location.pathname] || 'Command Centre'
  const unresolvedCount = alerts.filter((a) => a.severity === 'danger' || a.severity === 'warning').length
  const hasIntervention = Boolean(summary?.intervention_required_plan)

  return (
    <div className="sc-shell">
      <div
        className={`sc-mobile-backdrop ${sidebarOpen ? 'open' : ''}`}
        onClick={() => setSidebarOpen(false)}
      />

      <aside className={`sc-sidebar ${sidebarOpen ? 'open' : ''}`} aria-label="Command Centre navigation">
        <div className="sc-sidebar-brand">
          <Link to="/" className="sc-brand-link" onClick={() => setSidebarOpen(false)}>
            <Sprout size={24} strokeWidth={1.8} style={{ color: '#95ad6a' }} />
            <div>
              <span className="sc-brand-title">Sasyachakra</span>
              <span className="sc-brand-sub">Command Centre</span>
            </div>
          </Link>
          <button
            type="button"
            className="sc-mobile-menu-btn"
            style={{ background: 'transparent', borderColor: 'rgba(255,255,255,0.2)', color: '#fff' }}
            onClick={() => setSidebarOpen(false)}
            aria-label="Close sidebar"
          >
            <X size={16} />
          </button>
        </div>

        <div className="sc-nav-group">
          <div className="sc-nav-group-label">Workspace</div>
          {WORKSPACE_LINKS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) => `sc-nav-item ${isActive ? 'active' : ''}`}
              onClick={() => setSidebarOpen(false)}
            >
              <item.icon size={16} />
              <span>{item.label}</span>
            </NavLink>
          ))}
        </div>

        <div className="sc-nav-group">
          <div className="sc-nav-group-label">Intelligence</div>
          {INTELLIGENCE_LINKS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) => `sc-nav-item ${isActive ? 'active' : ''}`}
              onClick={() => setSidebarOpen(false)}
            >
              <item.icon size={16} />
              <span>{item.label}</span>
            </NavLink>
          ))}
        </div>

        <div className="sc-sidebar-footer">
          <Link to="/" className="sc-btn sc-btn-sm" style={{ background: '#102b20', color: '#fafaf5', borderColor: 'rgba(195,210,201,0.25)' }}>
            <Home size={14} /> Return to Website
          </Link>
        </div>
      </aside>

      <div className="sc-main">
        <header className="sc-topbar">
          <div className="sc-topbar-left">
            <button
              type="button"
              className="sc-mobile-menu-btn"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation menu"
            >
              <Menu size={18} />
            </button>
            <div>
              <div className="sc-breadcrumb">
                Sasyachakra / Command Centre / {pageTitle}
              </div>
              <h1 className="sc-page-title">{pageTitle}</h1>
            </div>
          </div>

          <div className="sc-topbar-right">
            <span className={`sc-badge ${connected ? 'sc-badge-success' : 'sc-badge-danger'}`}>
              <span className={`sc-dot ${connected ? 'sc-dot-online' : 'sc-dot-offline'}`} />
              {connected === null ? 'Checking API...' : connected ? 'Backend Connected' : 'Backend Offline'}
            </span>

            <span className="sc-badge sc-badge-neutral" title="Synthetic demo records active in Supabase; simulation toggle available in Scheduling & Rescue">
              Local Demo Mode
            </span>

            {hasIntervention && (
              <Link to="/dashboard/rescue" className="sc-badge sc-badge-danger" style={{ textDecoration: 'none' }}>
                <AlertTriangle size={13} /> Intervention Needed
              </Link>
            )}

            <button
              type="button"
              className="sc-btn sc-btn-sm"
              onClick={() => setAlertsOpen(true)}
              aria-label="Open operational alerts"
            >
              <Bell size={15} />
              <span>Alerts ({unresolvedCount})</span>
            </button>

            <button
              type="button"
              className="sc-btn sc-btn-sm"
              onClick={refreshAll}
              disabled={loading}
              title={lastRefreshed ? `Last refreshed ${lastRefreshed.toLocaleTimeString()}` : 'Refresh operational data'}
            >
              <RefreshCw size={14} />
              <span>{loading ? 'Syncing...' : 'Refresh'}</span>
            </button>
          </div>
        </header>

        <main className="sc-workspace">
          {lastRefreshed && (
            <div style={{ fontSize: 11, color: 'var(--sc-muted)', textAlign: 'right', marginBottom: -10 }}>
              Last verified sync: {lastRefreshed.toLocaleTimeString()}
            </div>
          )}
          <Outlet />
        </main>
      </div>

      <AlertPanel open={alertsOpen} onClose={() => setAlertsOpen(false)} alerts={alerts} />
    </div>
  )
}

export default function DashboardLayout() {
  return (
    <DashboardProvider>
      <ShellInner />
    </DashboardProvider>
  )
}
