import { useEffect, useState, useCallback } from 'react'
import { useParams, Link } from 'react-router-dom'
import api from '../services/api.js'

const NEXT_ACTIONS = {
  ALERT: ['ACKNOWLEDGED'],
  ACKNOWLEDGED: ['UNDER_INVESTIGATION', 'RESOLVED'],
  UNDER_INVESTIGATION: ['RESOLVED'],
  VERIFIED: ['ACKNOWLEDGED'],
}

function severityColor(sev) {
  return { LOW: 'var(--severity-low)', MEDIUM: 'var(--severity-medium)', HIGH: 'var(--severity-high)', CRITICAL: 'var(--severity-critical)' }[sev] || 'var(--text-muted)'
}

export default function EventDetails() {
  const { eventId } = useParams()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [acting, setActing] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const res = await api.get(`/api/events/${eventId}`)
      setData(res.data)
    } catch {
      setData(null)
    } finally {
      setLoading(false)
    }
  }, [eventId])

  useEffect(() => { load() }, [load])

  const applyAction = async (status) => {
    setActing(true)
    try {
      await api.post(`/api/events/${eventId}/action`, { status, actor: 'operator' })
      await load()
    } finally {
      setActing(false)
    }
  }

  if (loading) {
    return (
      <div>
        <div className="page-header"><div><h1>Loading Event...</h1></div></div>
        <div className="grid grid-cols-3" style={{ marginBottom: 16 }}>
          {[1,2,3].map(i => <div key={i} className="skeleton skeleton-card" />)}
        </div>
      </div>
    )
  }

  if (!data) {
    return (
      <div className="card">
        <div className="empty-state">
          <div className="empty-state-title">Event Not Found</div>
          <div className="empty-state-desc">The requested event does not exist or has been removed</div>
          <Link to="/events" className="btn btn-secondary" style={{ marginTop: 16 }}>Back to Events</Link>
        </div>
      </div>
    )
  }

  const { event, verifications, evidence, trajectory, timeline, audit_log: auditLog } = data
  const latestVerification = verifications[verifications.length - 1]
  const nextActions = NEXT_ACTIONS[event.status] || []
  const apiBase = api.defaults.baseURL

  return (
    <div className="animate-fade-in">
      {/* Header */}
      <div className="page-header">
        <div>
          <Link to="/events" style={{ fontSize: 12, color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: 4, marginBottom: 8 }}>
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><polyline points="15 18 9 12 15 6"/></svg>
            Back to Events
          </Link>
          <h1 style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: 20 }}>{event.event_id}</h1>
          <p>{event.camera_id} — {event.event_type?.replace(/_/g, ' ')}</p>
        </div>
        {nextActions.length > 0 && (
          <div style={{ display: 'flex', gap: 8 }}>
            {nextActions.map((action) => (
              <button key={action} className="btn btn-secondary btn-sm" disabled={acting} onClick={() => applyAction(action)}>
                Mark {action.replace(/_/g, ' ')}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Key Metrics */}
      <div className="grid grid-cols-3" style={{ marginBottom: 20 }}>
        <div className="card" style={{ borderTop: `3px solid ${severityColor(event.severity)}` }}>
          <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Risk Score</div>
          <div style={{ fontSize: 36, fontWeight: 700, color: severityColor(event.severity), marginTop: 4, fontFamily: "'JetBrains Mono', monospace" }}>
            {event.risk_score}
          </div>
          <span className={`badge badge-${event.severity.toLowerCase()}`} style={{ marginTop: 8 }}>{event.severity}</span>
        </div>

        <div className="card">
          <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Identity</div>
          <div style={{ fontSize: 18, fontWeight: 600, marginTop: 8, color: event.identity === 'unknown' ? 'var(--severity-critical)' : event.identity ? 'var(--status-online)' : 'var(--text-secondary)' }}>
            {event.identity || 'N/A'}
          </div>
          {event.plate_number && (
            <div style={{ fontSize: 13, color: 'var(--text-secondary)', marginTop: 6, fontFamily: "'JetBrains Mono', monospace" }}>
              Plate: {event.plate_number}
            </div>
          )}
          <div style={{ fontSize: 11, color: 'var(--text-dim)', marginTop: 6 }}>Category: {event.category}</div>
        </div>

        <div className="card">
          <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Status</div>
          <div style={{ fontSize: 16, fontWeight: 600, marginTop: 8, color: 'var(--text-primary)' }}>{event.status}</div>
          <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 6 }}>Track: {event.tracking_id}</div>
          <div style={{ fontSize: 11, color: 'var(--text-dim)', marginTop: 4 }}>
            Created: {new Date(event.created_at).toLocaleString()}
          </div>
        </div>
      </div>

      {/* Evidence, Verification, Timeline */}
      <div className="grid grid-cols-3" style={{ marginBottom: 20 }}>
        {/* Evidence */}
        <div className="card">
          <div className="card-header" style={{ marginBottom: 12 }}>
            <div className="card-title">Evidence</div>
          </div>
          {evidence?.snapshot_path ? (
            <img
              src={`${apiBase}/api/cameras/${event.camera_id}/snapshot`}
              alt="Evidence snapshot"
              style={{ width: '100%', borderRadius: 'var(--radius-md)', marginBottom: 12, border: '1px solid var(--border-primary)' }}
              onError={(e) => { e.target.style.display = 'none' }}
            />
          ) : null}
          <div style={{ fontSize: 12, color: 'var(--text-secondary)', display: 'flex', flexDirection: 'column', gap: 6 }}>
            {evidence?.snapshot_path && <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}><span style={{ color: 'var(--status-online)' }}>&#10003;</span> Snapshot captured</div>}
            {evidence?.clip_path && <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}><span style={{ color: 'var(--status-online)' }}>&#10003;</span> Event clip recorded</div>}
            {evidence?.trajectory_path && <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}><span style={{ color: 'var(--status-online)' }}>&#10003;</span> Trajectory ({trajectory.length} points)</div>}
            {evidence?.verification_report_path && <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}><span style={{ color: 'var(--status-online)' }}>&#10003;</span> Verification report</div>}
            {!evidence && <div style={{ color: 'var(--text-muted)' }}>No evidence captured yet — event still verifying</div>}
          </div>
        </div>

        {/* Verification Report */}
        <div className="card">
          <div className="card-header" style={{ marginBottom: 12 }}>
            <div className="card-title">Verification Report</div>
          </div>
          {latestVerification ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <VerificationRow label="Identity" value={latestVerification.identity_verification} isAlert={latestVerification.identity_verification === 'unknown'} />
              <VerificationRow label="Location" value={latestVerification.location_verification} isAlert={latestVerification.location_verification === 'restricted_zone'} />
              <VerificationRow label="Time" value={latestVerification.time_verification} isAlert={latestVerification.time_verification === 'night'} />
              <VerificationRow label="Loitering" value={latestVerification.loitering ? 'Yes' : 'No'} isAlert={latestVerification.loitering} />
              <VerificationRow label="Wrong Direction" value={latestVerification.wrong_direction ? 'Yes' : 'No'} isAlert={latestVerification.wrong_direction} />
              <VerificationRow label="Repeated Entry" value={latestVerification.repeated_entry ? 'Yes' : 'No'} isAlert={latestVerification.repeated_entry} />
              <VerificationRow label="Watchlist" value={latestVerification.watchlist_match ? 'MATCH' : 'No'} isAlert={latestVerification.watchlist_match} />
              <VerificationRow label="Evidence" value={latestVerification.evidence_sufficient ? 'Sufficient' : 'Insufficient'} isAlert={!latestVerification.evidence_sufficient} />
            </div>
          ) : (
            <div className="empty-state" style={{ padding: '20px 10px' }}>
              <div className="empty-state-desc">No verification completed yet</div>
            </div>
          )}
        </div>

        {/* Timeline */}
        <div className="card">
          <div className="card-header" style={{ marginBottom: 12 }}>
            <div className="card-title">Event Timeline</div>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 0 }}>
            {timeline.map((t, i) => (
              <div key={i} style={{ display: 'flex', gap: 12, paddingBottom: 14, position: 'relative' }}>
                {i < timeline.length - 1 && (
                  <div style={{ position: 'absolute', left: 5, top: 14, bottom: 0, width: 1, background: 'var(--border-primary)' }} />
                )}
                <div style={{ width: 11, height: 11, borderRadius: '50%', background: i === 0 ? 'var(--accent-primary)' : 'var(--border-secondary)', flexShrink: 0, marginTop: 2 }} />
                <div>
                  <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-primary)' }}>{t.status}</div>
                  <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 2 }}>
                    {new Date(t.at).toLocaleTimeString()} {t.note && <span>— {t.note}</span>}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Audit Trail */}
      <div className="card">
        <div className="card-header">
          <div className="card-title">Operator Actions / Audit Trail</div>
        </div>
        {auditLog.length === 0 ? (
          <div className="empty-state" style={{ padding: '24px 16px' }}>
            <div className="empty-state-desc">No operator actions recorded</div>
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table>
              <thead><tr><th>Actor</th><th>Action</th><th>Details</th><th>Timestamp</th></tr></thead>
              <tbody>
                {auditLog.map((a, i) => (
                  <tr key={i}>
                    <td style={{ fontWeight: 500, color: 'var(--text-primary)' }}>{a.actor}</td>
                    <td>{a.action}</td>
                    <td style={{ color: 'var(--text-muted)' }}>{a.details || '—'}</td>
                    <td style={{ fontSize: 12, color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>{new Date(a.at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}

function VerificationRow({ label, value, isAlert }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '6px 0', borderBottom: '1px solid var(--border-primary)' }}>
      <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>{label}</span>
      <span style={{ fontSize: 12, fontWeight: 600, color: isAlert ? 'var(--severity-critical)' : 'var(--text-secondary)' }}>
        {value}
      </span>
    </div>
  )
}
