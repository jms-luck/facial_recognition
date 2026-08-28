import { useEffect, useState, useCallback } from 'react'
import { Link } from 'react-router-dom'
import api from '../services/api.js'
import { useLiveSocket } from '../services/ws.js'

function severityBadgeClass(sev) {
  return { LOW: 'badge-low', MEDIUM: 'badge-medium', HIGH: 'badge-high', CRITICAL: 'badge-critical' }[sev] || 'badge-low'
}

function StatCard({ label, value, accent, icon }) {
  return (
    <div className="stat-card">
      <div className="stat-label">{label}</div>
      <div className={`stat-value ${accent ? 'accent' : ''}`}>{value}</div>
      {icon && <div className="stat-meta">{icon}</div>}
    </div>
  )
}

function formatTime(date) {
  return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

export default function Dashboard() {
  const [status, setStatus] = useState(null)
  const [cameras, setCameras] = useState([])
  const [alerts, setAlerts] = useState([])
  const [events, setEvents] = useState([])
  const [currentTime, setCurrentTime] = useState(new Date())
  const [loading, setLoading] = useState(true)

  const [aira, setAira] = useState(null)

  const load = useCallback(async () => {
    try {
      const [statusRes, camerasRes, alertsRes, eventsRes, airaRes] = await Promise.all([
        api.get('/api/system/status'),
        api.get('/api/cameras'),
        api.get('/api/alerts'),
        api.get('/api/events'),
        api.get('/api/system/aira'),
      ])
      setStatus(statusRes.data)
      setCameras(camerasRes.data)
      setAlerts(alertsRes.data)
      setEvents(eventsRes.data?.slice(0, 8) || [])
      setAira(airaRes.data)
    } catch {
      // keep last known state
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
    const interval = setInterval(load, 5000)
    return () => clearInterval(interval)
  }, [load])

  useEffect(() => {
    const timer = setInterval(() => setCurrentTime(new Date()), 1000)
    return () => clearInterval(timer)
  }, [])

  useLiveSocket((msg) => {
    if (msg.type === 'event' || msg.type === 'system_status') load()
  })

  const onlineCameras = cameras.filter((c) => c.status === 'online').length
  const offlineCameras = cameras.length - onlineCameras
  const criticalAlerts = alerts.filter((a) => a.severity === 'CRITICAL').length
  const highAlerts = alerts.filter((a) => a.severity === 'HIGH').length

  if (loading) {
    return (
      <div>
        <div className="page-header"><div><h1>Dashboard</h1></div></div>
        <div className="grid grid-cols-4" style={{ marginBottom: 24 }}>
          {[1,2,3,4].map(i => <div key={i} className="skeleton skeleton-card" />)}
        </div>
        <div className="skeleton skeleton-card" style={{ height: 200 }} />
      </div>
    )
  }

  return (
    <div className="animate-fade-in">
      {/* Header Section */}
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', marginBottom: 28 }}>
        <div>
          <div style={{ fontSize: 10, fontWeight: 600, letterSpacing: '2px', color: 'var(--accent-primary)', marginBottom: 4, textTransform: 'uppercase' }}>
            Intelligent Border Surveillance
          </div>
          <h1 style={{ fontSize: 26, fontWeight: 700, margin: 0 }}>Command Center</h1>
          <p style={{ fontSize: 13, color: 'var(--text-muted)', marginTop: 4 }}>Real-time monitoring and threat assessment overview</p>
        </div>
        <div style={{ textAlign: 'right' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, justifyContent: 'flex-end' }}>
            <div className="live-dot" />
            <span style={{ fontSize: 12, fontWeight: 600, color: 'var(--status-online)' }}>SYSTEM ONLINE</span>
          </div>
          <div style={{ fontSize: 22, fontWeight: 600, fontFamily: "'JetBrains Mono', monospace", color: 'var(--text-primary)', marginTop: 4 }}>
            {formatTime(currentTime)}
          </div>
          <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
            {currentTime.toLocaleDateString([], { weekday: 'long', year: 'numeric', month: 'short', day: 'numeric' })}
          </div>
        </div>
      </div>

      {/* Critical Alert Banner */}
      {criticalAlerts > 0 && (
        <div style={{
          background: 'var(--severity-critical-bg)',
          border: '1px solid #ef444440',
          borderRadius: 'var(--radius-lg)',
          padding: '14px 20px',
          marginBottom: 20,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          animation: 'fadeIn 0.3s ease',
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="var(--severity-critical)" strokeWidth="2">
              <path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/>
              <line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>
            </svg>
            <span style={{ fontSize: 13, fontWeight: 600, color: 'var(--severity-critical)' }}>
              {criticalAlerts} CRITICAL ALERT{criticalAlerts > 1 ? 'S' : ''} REQUIRING IMMEDIATE ATTENTION
            </span>
          </div>
          <Link to="/alerts" className="btn btn-sm" style={{ background: 'var(--severity-critical)', color: '#fff', fontSize: 11 }}>
            View Alerts
          </Link>
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-4" style={{ marginBottom: 24 }}>
        <StatCard label="Total Cameras" value={cameras.length} />
        <StatCard label="Active Cameras" value={onlineCameras} accent />
        <StatCard label="Offline" value={offlineCameras} icon={offlineCameras > 0 ? 'Requires attention' : 'All operational'} />
        <StatCard label="Security Alerts" value={alerts.length} icon={criticalAlerts > 0 ? `${criticalAlerts} critical` : highAlerts > 0 ? `${highAlerts} high` : 'No threats'} />
      </div>

      <div className="grid grid-cols-4" style={{ marginBottom: 24 }}>
        <StatCard label="CPU Usage" value={`${status?.cpu_percent ?? '—'}%`} />
        <StatCard label="RAM Usage" value={`${status?.ram_percent ?? '—'}%`} />
        <StatCard label="Avg Latency" value={`${status?.avg_latency_ms ?? '—'} ms`} icon="AI inference" />
        <StatCard label="Events Today" value={events.length} />
      </div>

      {/* AIRA Priority Allocation */}
      {aira && (
        <div className="card" style={{ marginBottom: 24 }}>
          <div className="card-header">
            <div>
              <div className="card-title">AIRA — Adaptive Resource Allocation</div>
              <div className="card-subtitle">Dynamic AI FPS based on scene activity</div>
            </div>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 12 }}>
            {aira.levels.map((level) => {
              const colors = { LOW: '#10b981', MEDIUM: '#f59e0b', HIGH: '#f97316', CRITICAL: '#ef4444' }
              const bgColors = { LOW: '#10b98115', MEDIUM: '#f59e0b15', HIGH: '#f9731615', CRITICAL: '#ef444415' }
              return (
                <div key={level.priority} style={{
                  padding: '14px 16px', borderRadius: 10, background: bgColors[level.priority],
                  border: `1px solid ${colors[level.priority]}30`,
                }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
                    <div style={{ width: 10, height: 10, borderRadius: '50%', background: colors[level.priority] }} />
                    <span style={{ fontSize: 12, fontWeight: 700, color: colors[level.priority] }}>{level.priority}</span>
                  </div>
                  <div style={{ fontSize: 20, fontWeight: 700, color: 'var(--text-primary)', marginBottom: 4 }}>
                    {level.count}
                    <span style={{ fontSize: 11, fontWeight: 400, color: 'var(--text-muted)', marginLeft: 4 }}>cameras</span>
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--text-secondary)', marginBottom: 2 }}>
                    AI FPS: <strong>{level.fps_range}</strong>
                  </div>
                  <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>{level.analytics}</div>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {/* Recent Alerts & Events */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 20 }}>
        {/* Active Alerts */}
        <div className="card">
          <div className="card-header">
            <div>
              <div className="card-title">Active Alerts</div>
              <div className="card-subtitle">Real-time security notifications</div>
            </div>
            <Link to="/alerts" className="btn btn-ghost btn-sm">View All</Link>
          </div>
          {alerts.length === 0 ? (
            <div className="empty-state" style={{ padding: '32px 20px' }}>
              <div className="empty-state-icon">
                <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                  <path d="M22 11.08V12a10 10 0 11-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>
                </svg>
              </div>
              <div className="empty-state-desc">No active security alerts</div>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {alerts.slice(0, 5).map((a) => (
                <Link
                  key={a.event_id}
                  to={`/events/${a.event_id}`}
                  style={{
                    display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                    padding: '10px 12px', borderRadius: 'var(--radius-md)', background: 'var(--bg-tertiary)',
                    textDecoration: 'none', color: 'inherit', transition: 'background 150ms',
                  }}
                  onMouseOver={(e) => e.currentTarget.style.background = 'var(--bg-elevated)'}
                  onMouseOut={(e) => e.currentTarget.style.background = 'var(--bg-tertiary)'}
                >
                  <div>
                    <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-primary)' }}>{a.event_type?.replace(/_/g, ' ')}</div>
                    <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 2 }}>{a.camera_id}</div>
                  </div>
                  <span className={`badge ${severityBadgeClass(a.severity)}`}>{a.severity}</span>
                </Link>
              ))}
            </div>
          )}
        </div>

        {/* Recent Events */}
        <div className="card">
          <div className="card-header">
            <div>
              <div className="card-title">Recent Events</div>
              <div className="card-subtitle">Latest detection and verification activity</div>
            </div>
            <Link to="/events" className="btn btn-ghost btn-sm">View All</Link>
          </div>
          {events.length === 0 ? (
            <div className="empty-state" style={{ padding: '32px 20px' }}>
              <div className="empty-state-desc">No events recorded yet</div>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {events.slice(0, 5).map((e) => (
                <Link
                  key={e.event_id}
                  to={`/events/${e.event_id}`}
                  style={{
                    display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                    padding: '10px 12px', borderRadius: 'var(--radius-md)', background: 'var(--bg-tertiary)',
                    textDecoration: 'none', color: 'inherit', transition: 'background 150ms',
                  }}
                  onMouseOver={(e) => e.currentTarget.style.background = 'var(--bg-elevated)'}
                  onMouseOut={(e) => e.currentTarget.style.background = 'var(--bg-tertiary)'}
                >
                  <div>
                    <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-primary)' }}>{e.event_id}</div>
                    <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 2 }}>
                      {e.camera_id} — {e.event_type?.replace(/_/g, ' ')}
                    </div>
                  </div>
                  <div style={{ textAlign: 'right' }}>
                    <span className={`badge ${severityBadgeClass(e.severity)}`}>{e.risk_score}</span>
                    <div style={{ fontSize: 10, color: 'var(--text-dim)', marginTop: 3 }}>{e.status}</div>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
