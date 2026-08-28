import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useState, useEffect, useCallback } from 'react'
import api from '../services/api.js'
import { getUser, clearAuth } from '../services/auth.js'
import { useLiveSocket } from '../services/ws.js'
import './Layout.css'

const NAV_ITEMS = [
  { section: 'OVERVIEW' },
  { to: '/', label: 'Dashboard', end: true, icon: 'dashboard' },
  { to: '/live', label: 'Live Surveillance', icon: 'monitor' },
  { section: 'MANAGEMENT' },
  { to: '/cameras', label: 'Cameras', icon: 'camera' },
  { to: '/personnel', label: 'Personnel', icon: 'people' },
  { to: '/register', label: 'Register Person', icon: 'person-add' },
  { to: '/vehicles', label: 'Vehicle Watchlist', icon: 'vehicle' },
  { section: 'SECURITY' },
  { to: '/alerts', label: 'Alerts', icon: 'alert' },
  { to: '/events', label: 'Events & Logs', icon: 'events' },
  { to: '/blockchain', label: 'Blockchain', icon: 'blockchain' },
  { section: 'SYSTEM' },
  { to: '/system', label: 'System Health', icon: 'system' },
]

function NavIcon({ name }) {
  const icons = {
    dashboard: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>,
    monitor: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/><circle cx="12" cy="10" r="2"/></svg>,
    camera: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M23 19a2 2 0 01-2 2H3a2 2 0 01-2-2V8a2 2 0 012-2h4l2-3h6l2 3h4a2 2 0 012 2z"/><circle cx="12" cy="13" r="4"/></svg>,
    people: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M17 21v-2a4 4 0 00-4-4H5a4 4 0 00-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 00-3-3.87"/><path d="M16 3.13a4 4 0 010 7.75"/></svg>,
    'person-add': <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M16 21v-2a4 4 0 00-4-4H5a4 4 0 00-4 4v2"/><circle cx="8.5" cy="7" r="4"/><line x1="20" y1="8" x2="20" y2="14"/><line x1="23" y1="11" x2="17" y2="11"/></svg>,
    vehicle: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="1" y="3" width="15" height="13" rx="2"/><polygon points="16 8 20 8 23 11 23 16 16 16 16 8"/><circle cx="5.5" cy="18.5" r="2.5"/><circle cx="18.5" cy="18.5" r="2.5"/></svg>,
    alert: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>,
    events: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>,
    blockchain: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="1" y="4" width="8" height="6" rx="1"/><rect x="15" y="4" width="8" height="6" rx="1"/><rect x="8" y="14" width="8" height="6" rx="1"/><line x1="9" y1="7" x2="15" y2="7"/><line x1="5" y1="10" x2="12" y2="14"/><line x1="19" y1="10" x2="12" y2="14"/></svg>,
    system: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="2" y="2" width="20" height="8" rx="2"/><rect x="2" y="14" width="20" height="8" rx="2"/><line x1="6" y1="6" x2="6.01" y2="6"/><line x1="6" y1="18" x2="6.01" y2="18"/></svg>,
  }
  return <span className="nav-icon">{icons[name]}</span>
}

export default function Layout() {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [systemStatus, setSystemStatus] = useState(null)
  const [alertCount, setAlertCount] = useState(0)
  const navigate = useNavigate()
  const user = getUser()

  const handleLogout = () => {
    clearAuth()
    navigate('/login')
  }

  const loadStatus = useCallback(async () => {
    try {
      const [statusRes, alertsRes] = await Promise.all([
        api.get('/api/system/status'),
        api.get('/api/alerts'),
      ])
      setSystemStatus(statusRes.data)
      setAlertCount(alertsRes.data?.length || 0)
    } catch { /* keep last known */ }
  }, [])

  useEffect(() => {
    loadStatus()
    const interval = setInterval(loadStatus, 10000)
    return () => clearInterval(interval)
  }, [loadStatus])

  useLiveSocket((msg) => {
    if (msg.type === 'system_status') setSystemStatus(msg.payload)
    if (msg.type === 'event') loadStatus()
  })

  const closeSidebar = () => setSidebarOpen(false)

  return (
    <div className="app-shell">
      <button className="mobile-menu-btn" onClick={() => setSidebarOpen(true)}>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="18" x2="21" y2="18"/>
        </svg>
      </button>

      <div className={`sidebar-overlay ${sidebarOpen ? 'visible' : ''}`} onClick={closeSidebar} />

      <aside className={`sidebar ${sidebarOpen ? 'open' : ''}`}>
        <div className="sidebar-header">
          <div className="brand">
            <div className="brand-icon">
              <svg viewBox="0 0 24 24"><path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5"/></svg>
            </div>
            <div className="brand-text">
              <span className="brand-mark">IBVAP</span>
              <span className="brand-sub">Border Surveillance</span>
            </div>
          </div>
        </div>

        {systemStatus && (
          <div className="sidebar-status">
            <div className="sidebar-status-row">
              <span className="sidebar-status-label">System</span>
              <span className="sidebar-status-value sidebar-status-online">ONLINE</span>
            </div>
            <div className="sidebar-status-row" style={{ marginTop: 6 }}>
              <span className="sidebar-status-label">CPU</span>
              <span className="sidebar-status-value">{systemStatus.cpu_percent}%</span>
            </div>
            <div className="sidebar-status-row" style={{ marginTop: 4 }}>
              <span className="sidebar-status-label">Cameras</span>
              <span className="sidebar-status-value">{systemStatus.active_cameras}/{systemStatus.total_cameras}</span>
            </div>
          </div>
        )}

        <nav className="sidebar-nav">
          {NAV_ITEMS.map((item, i) => {
            if (item.section) {
              return <div key={i} className="nav-section-label">{item.section}</div>
            }
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) => 'nav-link' + (isActive ? ' active' : '')}
                onClick={closeSidebar}
              >
                <NavIcon name={item.icon} />
                <span>{item.label}</span>
                {item.to === '/alerts' && alertCount > 0 && (
                  <span className="nav-badge">{alertCount}</span>
                )}
              </NavLink>
            )
          })}
        </nav>

        <div className="sidebar-footer">
          {user && (
            <div style={{ marginBottom: 12, padding: '10px 12px', borderRadius: 8, background: 'var(--bg-tertiary)', border: '1px solid var(--border-primary)' }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <div>
                  <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-primary)' }}>{user.full_name || user.username}</div>
                  <div style={{ fontSize: 10, color: 'var(--text-muted)', marginTop: 2 }}>{user.role}</div>
                </div>
                <button
                  onClick={handleLogout}
                  title="Logout"
                  style={{
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    width: 32, height: 32, borderRadius: 6, border: '1px solid var(--border-primary)',
                    background: 'transparent', cursor: 'pointer', color: 'var(--text-muted)',
                    transition: 'all 0.2s',
                  }}
                  onMouseEnter={(e) => { e.currentTarget.style.background = '#7f1d1d'; e.currentTarget.style.color = '#f87171'; e.currentTarget.style.borderColor = '#991b1b' }}
                  onMouseLeave={(e) => { e.currentTarget.style.background = 'transparent'; e.currentTarget.style.color = 'var(--text-muted)'; e.currentTarget.style.borderColor = 'var(--border-primary)' }}
                >
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/>
                  </svg>
                </button>
              </div>
            </div>
          )}
          <div style={{ fontSize: 10, color: 'var(--text-dim)', textAlign: 'center', letterSpacing: '0.5px' }}>
            IBVAP v1.0 — Intelligent Border<br/>Video Analytics Platform
          </div>
        </div>
      </aside>

      <main className="content">
        <Outlet />
      </main>
    </div>
  )
}
