import { useEffect, useState, useCallback } from 'react'
import api from '../services/api.js'
import { useLiveSocket } from '../services/ws.js'
import FenceEditor from '../components/FenceEditor.jsx'

const EMPTY_FORM = {
  camera_name: '',
  camera_id: '',
  location: '',
  rtsp_url: '',
  username: '',
  password: '',
  resolution: '1920x1080',
  processing_fps: 5,
}

function StatusBadge({ status }) {
  const cls = status === 'online' ? 'badge-online' : status === 'offline' ? 'badge-offline' : 'badge-warning'
  const label = status === 'warning' ? 'no signal' : status
  return <span className={`badge ${cls}`}>{label}</span>
}

function AddCameraModal({ onClose, onCreated }) {
  const [form, setForm] = useState(EMPTY_FORM)
  const [testState, setTestState] = useState(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)

  const update = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))

  const testConnection = async () => {
    setTestState('pending')
    try {
      const res = await api.post('/api/cameras/test-connection', {
        rtsp_url: form.rtsp_url,
        username: form.username || null,
        password: form.password || null,
      })
      setTestState(res.data)
    } catch (err) {
      setTestState({ success: false, message: err.response?.data?.detail || 'Unable to connect' })
    }
  }

  const submit = async () => {
    setSaving(true)
    setError(null)
    try {
      await api.post('/api/cameras', form)
      onCreated()
      onClose()
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to add camera')
    } finally {
      setSaving(false)
    }
  }

  const canAdd = form.rtsp_url && form.camera_id && form.camera_name

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" style={{ width: 560 }} onClick={(e) => e.stopPropagation()}>
        <h2>Add Surveillance Camera</h2>
        <p style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: -12, marginBottom: 20 }}>
          Configure and test a new camera feed before activation
        </p>

        <div className="form-row">
          <div className="form-field">
            <label>Camera Name</label>
            <input value={form.camera_name} onChange={update('camera_name')} placeholder="BOP-01 North Gate" />
          </div>
          <div className="form-field">
            <label>Camera ID</label>
            <input value={form.camera_id} onChange={update('camera_id')} placeholder="BOP01-CAM01" />
          </div>
        </div>

        <div className="form-field">
          <label>Location</label>
          <input value={form.location} onChange={update('location')} placeholder="North Gate Checkpoint" />
        </div>

        <div className="form-field">
          <label>RTSP URL / Source</label>
          <input value={form.rtsp_url} onChange={update('rtsp_url')} placeholder="rtsp://192.168.1.10:554/stream1 or 0 for webcam" />
        </div>

        <div className="form-row">
          <div className="form-field">
            <label>Username (optional)</label>
            <input value={form.username} onChange={update('username')} placeholder="admin" />
          </div>
          <div className="form-field">
            <label>Password (optional)</label>
            <input type="password" value={form.password} onChange={update('password')} />
          </div>
        </div>

        <div className="form-row">
          <div className="form-field">
            <label>Resolution</label>
            <select value={form.resolution} onChange={update('resolution')}>
              <option value="1920x1080">1920 x 1080 (Full HD)</option>
              <option value="1280x720">1280 x 720 (HD)</option>
              <option value="640x480">640 x 480 (SD)</option>
            </select>
          </div>
          <div className="form-field">
            <label>Processing FPS</label>
            <input type="number" min={1} max={30} value={form.processing_fps} onChange={update('processing_fps')} />
          </div>
        </div>

        {testState && (
          <div className={`status-line ${testState === 'pending' ? 'status-pending' : testState.success ? 'status-success' : 'status-error'}`}>
            {testState === 'pending' ? 'Testing connection...' : testState.success ? `Connection successful — ${testState.message || 'Camera is reachable'}` : `Connection failed — ${testState.message || 'Unable to reach camera'}`}
          </div>
        )}
        {error && <div className="status-line status-error">{error}</div>}

        <div className="modal-actions">
          <button className="btn btn-secondary" onClick={onClose}>Cancel</button>
          <button className="btn btn-secondary" onClick={testConnection} disabled={!form.rtsp_url || testState === 'pending'}>
            Test Connection
          </button>
          <button className="btn btn-primary" onClick={submit} disabled={!canAdd || saving || !form.camera_id || !form.camera_name}>
            {saving ? 'Adding...' : 'Add Camera'}
          </button>
        </div>
      </div>
    </div>
  )
}

function CameraCard({ camera, live }) {
  const apiBase = api.defaults.baseURL || ''
  const [fenceOpen, setFenceOpen] = useState(false)
  const [snapshotFailed, setSnapshotFailed] = useState(false)

  const hasLiveData = live !== undefined
  const connected = hasLiveData ? live.connected : camera.status === 'online'
  const neverValidated = camera.status !== 'online'

  useEffect(() => {
    setSnapshotFailed(false)
  }, [connected])

  let badgeStatus, tileContent
  if (neverValidated) {
    badgeStatus = 'offline'
    tileContent = <TileMessage text="OFFLINE" />
  } else if (!connected || snapshotFailed) {
    badgeStatus = 'warning'
    tileContent = <TileMessage text="NO SIGNAL" detail="Camera passed initial test but isn't reachable now" />
  } else {
    tileContent = (
      <img
        src={`${apiBase}/api/cameras/${camera.camera_id}/snapshot?t=${Math.floor(Date.now() / 2000)}`}
        alt={`Live feed from ${camera.camera_name}`}
        style={{ width: '100%', height: '100%', objectFit: 'cover' }}
        onError={() => setSnapshotFailed(true)}
      />
    )
    badgeStatus = 'online'
  }

  return (
    <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
      {/* Camera Feed */}
      <div style={{ position: 'relative', aspectRatio: '16/9', background: 'var(--bg-primary)', overflow: 'hidden' }}>
        {tileContent}
        {/* Status overlay */}
        <div style={{ position: 'absolute', top: 10, left: 10, display: 'flex', alignItems: 'center', gap: 6 }}>
          <StatusBadge status={badgeStatus} />
        </div>
        {connected && (
          <div style={{
            position: 'absolute', top: 10, right: 10, display: 'flex', alignItems: 'center', gap: 4,
            background: 'rgba(0,0,0,0.6)', padding: '3px 8px', borderRadius: 'var(--radius-sm)',
          }}>
            <div style={{ width: 5, height: 5, borderRadius: '50%', background: 'var(--severity-critical)', animation: 'pulse 2s infinite' }} />
            <span style={{ fontSize: 9, fontWeight: 700, color: '#fff', letterSpacing: '0.5px' }}>REC</span>
          </div>
        )}
      </div>

      {/* Info */}
      <div style={{ padding: '14px 16px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 10 }}>
          <div>
            <div style={{ fontWeight: 600, fontSize: 14, color: 'var(--text-primary)' }}>{camera.camera_name}</div>
            <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 2 }}>{camera.camera_id} — {camera.location}</div>
          </div>
        </div>

        {/* Metrics Row */}
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, color: 'var(--text-secondary)', padding: '8px 0', borderTop: '1px solid var(--border-primary)', borderBottom: '1px solid var(--border-primary)', marginBottom: 12 }}>
          <span>People: <strong style={{ color: 'var(--accent-blue)' }}>{live?.people_count ?? '—'}</strong></span>
          <span>Vehicles: <strong style={{ color: 'var(--status-warning)' }}>{live?.vehicle_count ?? '—'}</strong></span>
          <span>FPS: <strong style={{ color: 'var(--accent-primary)' }}>{live?.achieved_fps?.toFixed(1) ?? '—'}</strong></span>
          <span>{live?.priority && <span className={`badge badge-${(live.priority || 'low').toLowerCase()}`} style={{ fontSize: 9, padding: '2px 6px' }}>{live.priority}</span>}</span>
        </div>

        <button className="btn btn-secondary btn-sm" style={{ width: '100%' }} onClick={() => setFenceOpen(true)}>
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"/><line x1="8" y1="2" x2="8" y2="18"/><line x1="16" y1="6" x2="16" y2="22"/>
          </svg>
          Configure Virtual Fence
        </button>
      </div>

      {fenceOpen && (
        <FenceEditor camera={camera} onClose={() => setFenceOpen(false)} onSaved={() => {}} />
      )}
    </div>
  )
}

function TileMessage({ text, detail }) {
  return (
    <div
      title={detail}
      style={{
        display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
        height: '100%', color: 'var(--text-muted)', fontSize: 12, textAlign: 'center', padding: '0 16px', gap: 4,
      }}
    >
      <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" style={{ opacity: 0.4 }}>
        <rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/>
      </svg>
      <span style={{ fontWeight: 600, letterSpacing: '0.5px' }}>{text}</span>
    </div>
  )
}

export default function Cameras() {
  const [cameras, setCameras] = useState([])
  const [liveByCamera, setLiveByCamera] = useState({})
  const [loading, setLoading] = useState(true)
  const [showAdd, setShowAdd] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const res = await api.get('/api/cameras')
      setCameras(res.data)
    } catch {
      setCameras([])
    } finally {
      setLoading(false)
    }
  }, [])

  const loadLive = useCallback(async () => {
    try {
      const res = await api.get('/api/system/cameras')
      const map = {}
      res.data.forEach((row) => { map[row.camera_id] = row })
      setLiveByCamera(map)
    } catch { /* keep last known */ }
  }, [])

  useEffect(() => { load() }, [load])
  useEffect(() => {
    loadLive()
    const interval = setInterval(loadLive, 3000)
    return () => clearInterval(interval)
  }, [loadLive])

  useLiveSocket((msg) => {
    if (msg.type === 'camera_status') {
      const map = {}
      msg.payload.forEach((row) => { map[row.camera_id] = row })
      setLiveByCamera(map)
    }
  })

  const onlineCameras = cameras.filter(c => c.status === 'online').length

  return (
    <div className="animate-fade-in">
      <div className="page-header">
        <div>
          <h1>Camera Management</h1>
          <p>{cameras.length} cameras configured — {onlineCameras} online</p>
        </div>
        <button className="btn btn-primary" onClick={() => setShowAdd(true)}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
            <line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>
          </svg>
          Add Camera
        </button>
      </div>

      {loading ? (
        <div className="grid grid-cols-3">
          {[1,2,3].map(i => <div key={i} className="skeleton" style={{ height: 280, borderRadius: 'var(--radius-lg)' }} />)}
        </div>
      ) : cameras.length === 0 ? (
        <div className="card">
          <div className="empty-state">
            <div className="empty-state-icon">
              <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                <path d="M23 19a2 2 0 01-2 2H3a2 2 0 01-2-2V8a2 2 0 012-2h4l2-3h6l2 3h4a2 2 0 012 2z"/><circle cx="12" cy="13" r="4"/>
              </svg>
            </div>
            <div className="empty-state-title">No Cameras Connected</div>
            <div className="empty-state-desc">Add your first surveillance camera to begin border monitoring</div>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-3">
          {cameras.map((cam) => (
            <CameraCard key={cam.camera_id} camera={cam} live={liveByCamera[cam.camera_id]} />
          ))}
        </div>
      )}

      {showAdd && <AddCameraModal onClose={() => setShowAdd(false)} onCreated={load} />}
    </div>
  )
}
