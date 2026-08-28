import { useEffect, useState, useCallback, useRef } from 'react'
import api from '../services/api.js'

export default function LiveDetection() {
  const [cameras, setCameras] = useState([])
  const [selectedCam, setSelectedCam] = useState('')
  const [camInfo, setCamInfo] = useState(null)
  const [tracks, setTracks] = useState([])
  const [autoRefresh, setAutoRefresh] = useState(true)
  const [frameUrl, setFrameUrl] = useState(null)
  const [fullscreen, setFullscreen] = useState(false)
  const timerRef = useRef(null)

  const loadCameras = useCallback(async () => {
    try {
      const res = await api.get('/api/system/cameras')
      const active = res.data.filter((c) => c.connected)
      setCameras(active)
      if (active.length > 0 && !selectedCam) {
        setSelectedCam(active[0].camera_id)
      }
    } catch { /* ignore */ }
  }, [selectedCam])

  const loadData = useCallback(async () => {
    if (!selectedCam) return
    try {
      const [camRes, trackRes] = await Promise.all([
        api.get('/api/system/cameras'),
        api.get(`/api/cameras/${selectedCam}/tracks`),
      ])
      const info = camRes.data.find((c) => c.camera_id === selectedCam)
      setCamInfo(info || null)
      setTracks(trackRes.data || [])
      setFrameUrl(`${api.defaults.baseURL}/api/cameras/${selectedCam}/annotated?t=${Date.now()}`)
    } catch { /* ignore */ }
  }, [selectedCam])

  useEffect(() => { loadCameras() }, [loadCameras])

  useEffect(() => {
    if (!selectedCam) return
    loadData()
    if (autoRefresh) {
      timerRef.current = setInterval(loadData, 2000)
      return () => clearInterval(timerRef.current)
    }
  }, [selectedCam, autoRefresh, loadData])

  const personTracks = tracks.filter((t) => t.category === 'person')
  const vehicleTracks = tracks.filter((t) => t.category === 'vehicle')

  return (
    <div className="animate-fade-in">
      <div className="page-header">
        <div>
          <div style={{ fontSize: 10, fontWeight: 600, letterSpacing: '2px', color: 'var(--accent-primary)', marginBottom: 2, textTransform: 'uppercase' }}>
            Real-Time Monitoring
          </div>
          <h1>Live Surveillance</h1>
          <p>Object detection, face recognition, and ANPR with real-time tracking</p>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          {autoRefresh && <div className="live-dot" />}
          <span style={{ fontSize: 12, color: autoRefresh ? 'var(--status-online)' : 'var(--text-muted)', fontWeight: 600 }}>
            {autoRefresh ? 'LIVE' : 'PAUSED'}
          </span>
        </div>
      </div>

      {/* Control Bar */}
      <div className="card" style={{ marginBottom: 20, padding: '14px 20px', display: 'flex', alignItems: 'center', gap: 20, flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <label style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Camera</label>
          <select
            value={selectedCam}
            onChange={(e) => setSelectedCam(e.target.value)}
            style={{
              padding: '8px 14px', background: 'var(--bg-primary)', border: '1px solid var(--border-primary)',
              borderRadius: 'var(--radius-md)', color: 'var(--text-primary)', fontSize: 13, minWidth: 180,
            }}
          >
            {cameras.length === 0 && <option value="">No active cameras</option>}
            {cameras.map((c) => (
              <option key={c.camera_id} value={c.camera_id}>{c.camera_id}</option>
            ))}
          </select>
        </div>

        <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, color: 'var(--text-secondary)', cursor: 'pointer' }}>
          <input
            type="checkbox" checked={autoRefresh} onChange={(e) => setAutoRefresh(e.target.checked)}
            style={{ accentColor: 'var(--accent-primary)' }}
          />
          Auto-refresh (2s)
        </label>

        <button className="btn btn-secondary btn-sm" onClick={loadData}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 11-2.12-9.36L23 10"/>
          </svg>
          Refresh
        </button>

        {selectedCam && (
          <button className="btn btn-ghost btn-sm" onClick={() => setFullscreen(!fullscreen)} style={{ marginLeft: 'auto' }}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <polyline points="15 3 21 3 21 9"/><polyline points="9 21 3 21 3 15"/>
              <line x1="21" y1="3" x2="14" y2="10"/><line x1="3" y1="21" x2="10" y2="14"/>
            </svg>
            {fullscreen ? 'Exit Focus' : 'Focus Mode'}
          </button>
        )}
      </div>

      {/* Metrics Bar */}
      {camInfo && (
        <div className="grid" style={{ gridTemplateColumns: 'repeat(5, 1fr)', marginBottom: 20 }}>
          <MetricTile label="FPS" value={camInfo.achieved_fps?.toFixed(1)} color="var(--accent-primary)" />
          <MetricTile label="Inference" value={`${camInfo.last_infer_ms?.toFixed(0)} ms`} />
          <MetricTile label="Frames" value={camInfo.frames_processed} />
          <MetricTile label="People" value={camInfo.people_count} color="var(--accent-blue)" />
          <MetricTile label="Vehicles" value={camInfo.vehicle_count} color="var(--status-warning)" />
        </div>
      )}

      {/* Live Feed */}
      {selectedCam ? (
        <div className="card" style={{ marginBottom: 20, padding: 0, overflow: 'hidden', position: 'relative' }}>
          <div style={{
            position: 'absolute', top: 12, left: 12, zIndex: 5, display: 'flex', alignItems: 'center', gap: 8,
            background: 'rgba(0,0,0,0.7)', padding: '6px 12px', borderRadius: 'var(--radius-md)', backdropFilter: 'blur(4px)',
          }}>
            <div className="live-dot" style={{ width: 6, height: 6 }} />
            <span style={{ fontSize: 11, fontWeight: 600, color: '#fff', letterSpacing: '0.5px' }}>{selectedCam}</span>
          </div>
          {frameUrl ? (
            <img
              src={frameUrl}
              alt="Live Detection Feed"
              style={{ width: '100%', display: 'block', maxHeight: fullscreen ? '80vh' : '50vh', objectFit: 'contain', background: '#000' }}
              onError={(e) => { e.target.style.opacity = '0.3' }}
            />
          ) : (
            <div style={{ height: 300, display: 'flex', alignItems: 'center', justifyContent: 'center', background: 'var(--bg-primary)' }}>
              <div style={{ textAlign: 'center', color: 'var(--text-muted)' }}>
                <div className="animate-pulse" style={{ fontSize: 13 }}>Connecting to feed...</div>
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="card">
          <div className="empty-state">
            <div className="empty-state-icon">
              <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                <rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/>
              </svg>
            </div>
            <div className="empty-state-title">No Active Camera</div>
            <div className="empty-state-desc">Connect a camera to begin live surveillance monitoring</div>
          </div>
        </div>
      )}

      {/* Active Tracks Table */}
      {tracks.length > 0 && (
        <div className="card" style={{ marginBottom: 20 }}>
          <div className="card-header">
            <div className="card-title">Active Tracks ({tracks.length})</div>
            <div style={{ display: 'flex', gap: 12 }}>
              <span className="badge badge-online">{personTracks.length} People</span>
              <span className="badge badge-warning">{vehicleTracks.length} Vehicles</span>
            </div>
          </div>
          <div style={{ overflowX: 'auto' }}>
            <table>
              <thead>
                <tr>
                  <th>Track ID</th>
                  <th>Type</th>
                  <th>Confidence</th>
                  <th>Duration</th>
                  <th>Identity</th>
                  <th>Plate</th>
                  <th>Direction</th>
                </tr>
              </thead>
              <tbody>
                {tracks.map((t) => (
                  <tr key={t.tracking_id}>
                    <td style={{ fontWeight: 600, color: 'var(--text-primary)', fontFamily: "'JetBrains Mono', monospace", fontSize: 12 }}>{t.tracking_id}</td>
                    <td><span className={`badge ${t.category === 'person' ? 'badge-online' : 'badge-warning'}`}>{t.category}</span></td>
                    <td style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: 12 }}>{t.score?.toFixed(3)}</td>
                    <td>{t.duration_sec?.toFixed(1)}s</td>
                    <td><IdentityCell identity={t.identity} score={t.identity_score} /></td>
                    <td><PlateCell plate={t.plate_number} confidence={t.plate_confidence} /></td>
                    <td style={{ color: t.direction_violation ? 'var(--severity-critical)' : 'var(--text-secondary)' }}>
                      {t.direction || '—'}
                      {t.direction_violation && <span style={{ marginLeft: 6, fontSize: 10 }}>VIOLATION</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Recognition & ANPR Panels */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 20 }}>
        <div className="card">
          <div className="card-header">
            <div className="card-title">Face Recognition</div>
            <span className="badge badge-online" style={{ fontSize: 10 }}>{personTracks.length} tracked</span>
          </div>
          {personTracks.length === 0 ? (
            <div className="empty-state" style={{ padding: '24px 16px' }}>
              <div className="empty-state-desc">No persons in frame</div>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {personTracks.map((t) => <PersonTrackItem key={t.tracking_id} track={t} />)}
            </div>
          )}
        </div>

        <div className="card">
          <div className="card-header">
            <div className="card-title">ANPR / License Plate</div>
            <span className="badge badge-warning" style={{ fontSize: 10 }}>{vehicleTracks.length} tracked</span>
          </div>
          {vehicleTracks.length === 0 ? (
            <div className="empty-state" style={{ padding: '24px 16px' }}>
              <div className="empty-state-desc">No vehicles detected</div>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {vehicleTracks.map((t) => <VehicleTrackItem key={t.tracking_id} track={t} />)}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

function MetricTile({ label, value, color }) {
  return (
    <div className="card" style={{ textAlign: 'center', padding: '14px 12px' }}>
      <div style={{ fontSize: 10, fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.5px' }}>{label}</div>
      <div style={{ fontSize: 22, fontWeight: 700, color: color || 'var(--text-primary)', marginTop: 4, fontFamily: "'JetBrains Mono', monospace" }}>{value ?? '—'}</div>
    </div>
  )
}

function IdentityCell({ identity, score }) {
  const idScore = score || 0
  if (identity && identity !== 'unknown') {
    return <span style={{ color: 'var(--status-online)', fontWeight: 600, fontSize: 12 }}>{identity} ({idScore.toFixed(2)})</span>
  }
  if (identity === 'unknown') {
    return <span style={{ color: 'var(--severity-critical)', fontWeight: 600, fontSize: 12 }}>UNKNOWN ({idScore.toFixed(2)})</span>
  }
  return <span style={{ color: 'var(--text-dim)', fontSize: 12 }}>—</span>
}

function PlateCell({ plate, confidence }) {
  if (plate) {
    return (
      <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: 12, fontWeight: 600, color: 'var(--status-online)' }}>
        {plate} <span style={{ color: 'var(--text-muted)', fontWeight: 400 }}>({(confidence || 0).toFixed(2)})</span>
      </span>
    )
  }
  return <span style={{ color: 'var(--text-dim)', fontSize: 12 }}>—</span>
}

function PersonTrackItem({ track }) {
  const { tracking_id, identity, identity_score, duration_sec } = track
  const score = identity_score || 0
  const dur = duration_sec || 0

  let statusColor, statusBg, statusText, icon
  if (identity && identity !== 'unknown') {
    statusColor = 'var(--status-online)'
    statusBg = 'var(--status-online-bg)'
    statusText = `VERIFIED — ${identity}`
    icon = '✓'
  } else if (identity === 'unknown') {
    statusColor = 'var(--severity-critical)'
    statusBg = 'var(--severity-critical-bg)'
    statusText = 'UNKNOWN PERSON'
    icon = '!'
  } else {
    statusColor = 'var(--text-muted)'
    statusBg = 'var(--bg-tertiary)'
    statusText = 'Processing...'
    icon = '...'
  }

  return (
    <div style={{ padding: '10px 12px', borderRadius: 'var(--radius-md)', background: statusBg, border: `1px solid ${statusColor}20` }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ width: 20, height: 20, borderRadius: '50%', background: `${statusColor}30`, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 10, color: statusColor, fontWeight: 700 }}>
            {icon}
          </span>
          <span style={{ fontSize: 12, fontWeight: 600, color: statusColor }}>{statusText}</span>
        </div>
        <span style={{ fontSize: 11, color: 'var(--text-muted)', fontFamily: "'JetBrains Mono', monospace" }}>{dur.toFixed(0)}s</span>
      </div>
      <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4, paddingLeft: 28 }}>
        Track {tracking_id} — Score: {score.toFixed(3)}
      </div>
    </div>
  )
}

function VehicleTrackItem({ track }) {
  const { tracking_id, plate_number, plate_confidence, duration_sec } = track
  const dur = duration_sec || 0

  if (plate_number) {
    return (
      <div style={{ padding: '10px 12px', borderRadius: 'var(--radius-md)', background: 'var(--status-online-bg)', border: '1px solid #06d6a020' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: 13, fontWeight: 700, color: 'var(--status-online)', background: 'var(--bg-primary)', padding: '3px 8px', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-primary)' }}>
              {plate_number}
            </span>
            <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>conf: {(plate_confidence || 0).toFixed(2)}</span>
          </div>
          <span style={{ fontSize: 11, color: 'var(--text-muted)', fontFamily: "'JetBrains Mono', monospace" }}>{dur.toFixed(0)}s</span>
        </div>
        <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4 }}>Track {tracking_id}</div>
      </div>
    )
  }

  return (
    <div style={{ padding: '10px 12px', borderRadius: 'var(--radius-md)', background: 'var(--bg-tertiary)' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>Track {tracking_id} — Reading plate...</span>
        <span style={{ fontSize: 11, color: 'var(--text-muted)', fontFamily: "'JetBrains Mono', monospace" }}>{dur.toFixed(0)}s</span>
      </div>
    </div>
  )
}
