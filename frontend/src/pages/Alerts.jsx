import { useEffect, useState, useCallback } from 'react'
import { Link } from 'react-router-dom'
import api from '../services/api.js'
import { useLiveSocket } from '../services/ws.js'

function severityBadgeClass(sev) {
  return { LOW: 'badge-low', MEDIUM: 'badge-medium', HIGH: 'badge-high', CRITICAL: 'badge-critical' }[sev] || 'badge-low'
}

function severityIcon(sev) {
  if (sev === 'CRITICAL') return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="var(--severity-critical)" strokeWidth="2">
      <path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/>
      <line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>
    </svg>
  )
  if (sev === 'HIGH') return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="var(--severity-high)" strokeWidth="2">
      <circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>
    </svg>
  )
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="var(--severity-medium)" strokeWidth="2">
      <circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>
    </svg>
  )
}

export default function Alerts() {
  const [alerts, setAlerts] = useState([])
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState('ALL')

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const res = await api.get('/api/alerts')
      setAlerts(res.data)
    } catch {
      setAlerts([])
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  useLiveSocket((msg) => {
    if (msg.type === 'event') load()
  })

  const filteredAlerts = filter === 'ALL' ? alerts : alerts.filter(a => a.severity === filter)
  const criticalCount = alerts.filter(a => a.severity === 'CRITICAL').length
  const highCount = alerts.filter(a => a.severity === 'HIGH').length
  const mediumCount = alerts.filter(a => a.severity === 'MEDIUM').length

  return (
    <div className="animate-fade-in">
      <div className="page-header">
        <div>
          <h1>Security Alerts</h1>
          <p>Active verified events at MEDIUM severity or higher — {alerts.length} total</p>
        </div>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-4" style={{ marginBottom: 24 }}>
        <div className="stat-card" style={{ borderTop: '2px solid var(--severity-critical)' }}>
          <div className="stat-label">Critical</div>
          <div className="stat-value" style={{ color: 'var(--severity-critical)' }}>{criticalCount}</div>
        </div>
        <div className="stat-card" style={{ borderTop: '2px solid var(--severity-high)' }}>
          <div className="stat-label">High</div>
          <div className="stat-value" style={{ color: 'var(--severity-high)' }}>{highCount}</div>
        </div>
        <div className="stat-card" style={{ borderTop: '2px solid var(--severity-medium)' }}>
          <div className="stat-label">Medium</div>
          <div className="stat-value" style={{ color: 'var(--severity-medium)' }}>{mediumCount}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Total Active</div>
          <div className="stat-value">{alerts.length}</div>
        </div>
      </div>

      {/* Filter Bar */}
      <div style={{ display: 'flex', gap: 8, marginBottom: 20 }}>
        {['ALL', 'CRITICAL', 'HIGH', 'MEDIUM'].map(f => (
          <button
            key={f}
            className={`btn btn-sm ${filter === f ? 'btn-primary' : 'btn-secondary'}`}
            onClick={() => setFilter(f)}
          >
            {f} {f !== 'ALL' && `(${alerts.filter(a => a.severity === f).length})`}
          </button>
        ))}
      </div>

      {/* Alert List */}
      {loading ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {[1,2,3].map(i => <div key={i} className="skeleton" style={{ height: 72, borderRadius: 'var(--radius-lg)' }} />)}
        </div>
      ) : filteredAlerts.length === 0 ? (
        <div className="card">
          <div className="empty-state">
            <div className="empty-state-icon">
              <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                <path d="M22 11.08V12a10 10 0 11-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>
              </svg>
            </div>
            <div className="empty-state-title">No Active Alerts</div>
            <div className="empty-state-desc">No security alerts match the current filter. The border is quiet.</div>
          </div>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          {filteredAlerts.map((a) => (
            <Link
              key={a.event_id}
              to={`/events/${a.event_id}`}
              className="card"
              style={{
                display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                padding: '16px 20px', textDecoration: 'none', color: 'inherit',
                borderLeft: `3px solid ${a.severity === 'CRITICAL' ? 'var(--severity-critical)' : a.severity === 'HIGH' ? 'var(--severity-high)' : 'var(--severity-medium)'}`,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
                {severityIcon(a.severity)}
                <div>
                  <div style={{ fontWeight: 600, fontSize: 14, color: 'var(--text-primary)' }}>
                    {a.event_type?.replace(/_/g, ' ')}
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 3, display: 'flex', gap: 12 }}>
                    <span>{a.camera_id}</span>
                    <span>{a.identity || 'Unknown identity'}</span>
                    {a.plate_number && <span>Plate: {a.plate_number}</span>}
                  </div>
                </div>
              </div>
              <div style={{ textAlign: 'right', flexShrink: 0 }}>
                <span className={`badge ${severityBadgeClass(a.severity)}`}>
                  {a.risk_score} — {a.severity}
                </span>
                <div style={{ fontSize: 11, color: 'var(--text-dim)', marginTop: 4 }}>{a.status}</div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
