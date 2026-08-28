import { useEffect, useState, useCallback } from 'react'
import { Link } from 'react-router-dom'
import api from '../services/api.js'
import { useLiveSocket } from '../services/ws.js'

const SEVERITIES = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
const STATUSES = ['DETECTED', 'VERIFYING', 'VERIFIED', 'ALERT', 'ACKNOWLEDGED', 'UNDER_INVESTIGATION', 'RESOLVED']

function severityBadgeClass(sev) {
  return { LOW: 'badge-low', MEDIUM: 'badge-medium', HIGH: 'badge-high', CRITICAL: 'badge-critical' }[sev] || 'badge-low'
}

function toCsv(events) {
  const header = ['Event ID', 'Camera', 'Type', 'Risk', 'Severity', 'Status', 'Identity', 'Plate', 'Created At']
  const rows = events.map((e) => [
    e.event_id, e.camera_id, e.event_type, e.risk_score, e.severity, e.status, e.identity || '', e.plate_number || '', e.created_at,
  ])
  return [header, ...rows].map((r) => r.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(',')).join('\n')
}

export default function EventLogs() {
  const [events, setEvents] = useState([])
  const [loading, setLoading] = useState(true)
  const [filters, setFilters] = useState({ camera_id: '', event_type: '', severity: '', status: '', q: '' })

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = {}
      Object.entries(filters).forEach(([k, v]) => { if (v) params[k] = v })
      const res = await api.get('/api/events', { params })
      setEvents(res.data)
    } catch {
      setEvents([])
    } finally {
      setLoading(false)
    }
  }, [filters])

  useEffect(() => { load() }, [load])

  useLiveSocket((msg) => {
    if (msg.type === 'event') load()
  })

  const exportCsv = () => {
    const csv = toCsv(events)
    const blob = new Blob([csv], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `ibvap-events-${Date.now()}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  const update = (field) => (e) => setFilters((f) => ({ ...f, [field]: e.target.value }))

  return (
    <div className="animate-fade-in">
      <div className="page-header">
        <div>
          <h1>Events & Logs</h1>
          <p>Complete event history with filtering, search, and export — {events.length} events</p>
        </div>
        <button className="btn btn-secondary" onClick={exportCsv} disabled={events.length === 0}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>
          </svg>
          Export CSV
        </button>
      </div>

      {/* Filters */}
      <div className="card" style={{ marginBottom: 20 }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: 12 }}>
          <div className="form-field" style={{ marginBottom: 0 }}>
            <label>Search</label>
            <input value={filters.q} onChange={update('q')} placeholder="Event ID, identity, plate..." />
          </div>
          <div className="form-field" style={{ marginBottom: 0 }}>
            <label>Camera</label>
            <input value={filters.camera_id} onChange={update('camera_id')} placeholder="Camera ID" />
          </div>
          <div className="form-field" style={{ marginBottom: 0 }}>
            <label>Severity</label>
            <select value={filters.severity} onChange={update('severity')}>
              <option value="">All Severities</option>
              {SEVERITIES.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </div>
          <div className="form-field" style={{ marginBottom: 0 }}>
            <label>Status</label>
            <select value={filters.status} onChange={update('status')}>
              <option value="">All Statuses</option>
              {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </div>
          <div className="form-field" style={{ marginBottom: 0 }}>
            <label>Event Type</label>
            <input value={filters.event_type} onChange={update('event_type')} placeholder="intrusion..." />
          </div>
        </div>
      </div>

      {/* Events Table */}
      {loading ? (
        <div className="card">
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {[1,2,3,4,5].map(i => <div key={i} className="skeleton skeleton-text" style={{ width: '100%', height: 16 }} />)}
          </div>
        </div>
      ) : events.length === 0 ? (
        <div className="card">
          <div className="empty-state">
            <div className="empty-state-icon">
              <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                <polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>
              </svg>
            </div>
            <div className="empty-state-title">No Events Found</div>
            <div className="empty-state-desc">No events match the selected filters</div>
          </div>
        </div>
      ) : (
        <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
          <div style={{ overflowX: 'auto' }}>
            <table>
              <thead>
                <tr>
                  <th>Event ID</th>
                  <th>Camera</th>
                  <th>Type</th>
                  <th>Identity</th>
                  <th>Risk</th>
                  <th>Status</th>
                  <th>Created</th>
                </tr>
              </thead>
              <tbody>
                {events.map((e) => (
                  <tr key={e.event_id}>
                    <td>
                      <Link to={`/events/${e.event_id}`} style={{ fontWeight: 600, color: 'var(--accent-primary)', fontFamily: "'JetBrains Mono', monospace", fontSize: 12 }}>
                        {e.event_id}
                      </Link>
                    </td>
                    <td style={{ fontSize: 12 }}>{e.camera_id}</td>
                    <td style={{ fontSize: 12 }}>{e.event_type?.replace(/_/g, ' ')}</td>
                    <td>
                      {e.identity ? (
                        <span style={{ fontSize: 12, color: e.identity === 'unknown' ? 'var(--severity-critical)' : 'var(--status-online)', fontWeight: 500 }}>
                          {e.identity}
                        </span>
                      ) : e.plate_number ? (
                        <span style={{ fontSize: 11, fontFamily: "'JetBrains Mono', monospace", color: 'var(--text-secondary)' }}>{e.plate_number}</span>
                      ) : (
                        <span style={{ color: 'var(--text-dim)', fontSize: 12 }}>—</span>
                      )}
                    </td>
                    <td><span className={`badge ${severityBadgeClass(e.severity)}`}>{e.risk_score} — {e.severity}</span></td>
                    <td>
                      <span style={{
                        fontSize: 11, fontWeight: 500, padding: '3px 8px', borderRadius: 'var(--radius-sm)',
                        background: 'var(--bg-tertiary)', color: 'var(--text-secondary)',
                      }}>
                        {e.status}
                      </span>
                    </td>
                    <td style={{ fontSize: 12, color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
                      {new Date(e.created_at).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
