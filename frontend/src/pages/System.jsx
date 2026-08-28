import { useEffect, useState, useCallback } from 'react'
import api from '../services/api.js'
import { useLiveSocket } from '../services/ws.js'

export default function System() {
  const [status, setStatus] = useState(null)
  const [queueRows, setQueueRows] = useState([])
  const [loading, setLoading] = useState(true)

  const load = useCallback(async () => {
    try {
      const [statusRes, queueRes] = await Promise.all([
        api.get('/api/system/status'),
        api.get('/api/system/queue-status'),
      ])
      setStatus(statusRes.data)
      setQueueRows(queueRes.data)
    } catch {
      // keep last known state
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
    const interval = setInterval(load, 3000)
    return () => clearInterval(interval)
  }, [load])

  useLiveSocket((msg) => {
    if (msg.type === 'system_status') setStatus(msg.payload)
    if (msg.type === 'queue_status') setQueueRows(msg.payload)
  })

  const cpuPercent = status?.cpu_percent ?? 0
  const ramPercent = status?.ram_percent ?? 0

  return (
    <div className="animate-fade-in">
      <div className="page-header">
        <div>
          <h1>System Health</h1>
          <p>CPU, RAM, AI latency, and adaptive queue monitoring</p>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <div className="live-dot" />
          <span style={{ fontSize: 12, fontWeight: 600, color: 'var(--status-online)' }}>MONITORING</span>
        </div>
      </div>

      {loading ? (
        <div className="grid grid-cols-4" style={{ marginBottom: 24 }}>
          {[1,2,3,4].map(i => <div key={i} className="skeleton skeleton-card" />)}
        </div>
      ) : (
        <>
          {/* Main Metrics */}
          <div className="grid grid-cols-4" style={{ marginBottom: 24 }}>
            <div className="stat-card">
              <div className="stat-label">CPU Usage</div>
              <div className="stat-value" style={{ color: cpuPercent > 80 ? 'var(--severity-critical)' : cpuPercent > 60 ? 'var(--severity-medium)' : 'var(--accent-primary)' }}>
                {status?.cpu_percent ?? '—'}%
              </div>
              <div style={{ marginTop: 8, height: 4, borderRadius: 2, background: 'var(--bg-tertiary)', overflow: 'hidden' }}>
                <div style={{ height: '100%', width: `${cpuPercent}%`, background: cpuPercent > 80 ? 'var(--severity-critical)' : 'var(--accent-primary)', borderRadius: 2, transition: 'width 0.5s ease' }} />
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-label">RAM Usage</div>
              <div className="stat-value" style={{ color: ramPercent > 80 ? 'var(--severity-critical)' : ramPercent > 60 ? 'var(--severity-medium)' : 'var(--accent-blue)' }}>
                {status?.ram_percent ?? '—'}%
              </div>
              <div style={{ marginTop: 8, height: 4, borderRadius: 2, background: 'var(--bg-tertiary)', overflow: 'hidden' }}>
                <div style={{ height: '100%', width: `${ramPercent}%`, background: ramPercent > 80 ? 'var(--severity-critical)' : 'var(--accent-blue)', borderRadius: 2, transition: 'width 0.5s ease' }} />
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-label">Active Cameras</div>
              <div className="stat-value accent">
                {status ? `${status.active_cameras}/${status.total_cameras}` : '—'}
              </div>
              <div className="stat-meta">connected feeds</div>
            </div>

            <div className="stat-card">
              <div className="stat-label">Avg Inference</div>
              <div className="stat-value" style={{ color: (status?.avg_latency_ms ?? 0) > 100 ? 'var(--severity-medium)' : 'var(--text-primary)' }}>
                {status?.avg_latency_ms ?? '—'} <span style={{ fontSize: 14, fontWeight: 400 }}>ms</span>
              </div>
              <div className="stat-meta">YOLO11n + pipeline</div>
            </div>
          </div>

          {/* Queue Stats */}
          <div className="grid grid-cols-4" style={{ marginBottom: 24 }}>
            <div className="stat-card">
              <div className="stat-label">Total Queue Depth</div>
              <div className="stat-value">{status?.queue_total_depth ?? '—'}</div>
              <div className="stat-meta">frames buffered</div>
            </div>
            <div className="stat-card">
              <div className="stat-label">Dropped Frames</div>
              <div className="stat-value" style={{ color: (status?.queue_total_dropped ?? 0) > 0 ? 'var(--severity-medium)' : 'var(--text-primary)' }}>
                {status?.queue_total_dropped ?? '—'}
              </div>
              <div className="stat-meta">queue overflow</div>
            </div>
          </div>

          {/* Per-Camera Queue Table */}
          <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
            <div style={{ padding: '16px 20px', borderBottom: '1px solid var(--border-primary)' }}>
              <div className="card-title">Per-Camera Adaptive Queue</div>
              <div className="card-subtitle" style={{ marginTop: 2 }}>Real-time CPU scheduler allocation — idle cameras cost almost nothing</div>
            </div>
            {queueRows.length === 0 ? (
              <div className="empty-state" style={{ padding: '32px 20px' }}>
                <div className="empty-state-desc">No active camera queues — connect a camera to see adaptive scheduling</div>
              </div>
            ) : (
              <div style={{ overflowX: 'auto' }}>
                <table>
                  <thead>
                    <tr>
                      <th>Camera</th>
                      <th>Queue Depth</th>
                      <th>Target FPS</th>
                      <th>Priority</th>
                      <th>Dropped</th>
                    </tr>
                  </thead>
                  <tbody>
                    {queueRows.map((r) => (
                      <tr key={r.camera_id}>
                        <td style={{ fontWeight: 600, color: 'var(--text-primary)', fontFamily: "'JetBrains Mono', monospace", fontSize: 12 }}>{r.camera_id}</td>
                        <td>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                            <span>{r.queue_depth} / {r.queue_max}</span>
                            <div style={{ width: 60, height: 4, borderRadius: 2, background: 'var(--bg-tertiary)', overflow: 'hidden' }}>
                              <div style={{ height: '100%', width: `${(r.queue_depth / r.queue_max) * 100}%`, background: 'var(--accent-primary)', borderRadius: 2 }} />
                            </div>
                          </div>
                        </td>
                        <td style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: 12, fontWeight: 600 }}>{r.target_fps ?? '—'} FPS</td>
                        <td><span className={`badge badge-${(r.priority || 'low').toLowerCase()}`}>{r.priority || '—'}</span></td>
                        <td style={{ color: r.dropped > 0 ? 'var(--severity-medium)' : 'var(--text-muted)' }}>{r.dropped}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  )
}
