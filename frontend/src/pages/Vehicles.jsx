import { useEffect, useState, useCallback } from 'react'
import api from '../services/api.js'

const EMPTY_FORM = {
  plate_number: '',
  vehicle_type: '',
  description: '',
  watchlist_reason: '',
}

function AddWatchlistModal({ onClose, onCreated }) {
  const [form, setForm] = useState(EMPTY_FORM)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)

  const update = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))

  const submit = async () => {
    setSaving(true)
    setError(null)
    try {
      await api.post('/api/vehicles/watchlist', form)
      onCreated()
      onClose()
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to add to watchlist')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h2>Add to Vehicle Watchlist</h2>
        <p style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: -12, marginBottom: 20 }}>
          Flagged plates trigger security events when ANPR detects a match
        </p>

        <div className="form-field">
          <label>Plate Number</label>
          <input value={form.plate_number} onChange={update('plate_number')} placeholder="TN38AB1234" style={{ fontFamily: "'JetBrains Mono', monospace" }} />
        </div>

        <div className="form-row">
          <div className="form-field">
            <label>Vehicle Type</label>
            <input value={form.vehicle_type} onChange={update('vehicle_type')} placeholder="Sedan, SUV, Truck..." />
          </div>
          <div className="form-field">
            <label>Description</label>
            <input value={form.description} onChange={update('description')} placeholder="White sedan, tinted windows" />
          </div>
        </div>

        <div className="form-field">
          <label>Watchlist Reason</label>
          <input value={form.watchlist_reason} onChange={update('watchlist_reason')} placeholder="Reported stolen, suspected smuggling..." />
        </div>

        {error && <div className="status-line status-error">{error}</div>}

        <div className="modal-actions">
          <button className="btn btn-secondary" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" onClick={submit} disabled={saving || !form.plate_number || !form.watchlist_reason}>
            {saving ? 'Adding...' : 'Add to Watchlist'}
          </button>
        </div>
      </div>
    </div>
  )
}

export default function Vehicles() {
  const [entries, setEntries] = useState([])
  const [loading, setLoading] = useState(true)
  const [showAdd, setShowAdd] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const res = await api.get('/api/vehicles/watchlist')
      setEntries(res.data)
    } catch {
      setEntries([])
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const activeCount = entries.filter(e => e.status === 'active').length

  return (
    <div className="animate-fade-in">
      <div className="page-header">
        <div>
          <h1>Vehicle Watchlist</h1>
          <p>Flagged plates trigger ANPR alerts on detection — {entries.length} entries, {activeCount} active</p>
        </div>
        <button className="btn btn-primary" onClick={() => setShowAdd(true)}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
            <line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>
          </svg>
          Add to Watchlist
        </button>
      </div>

      {loading ? (
        <div className="card" style={{ padding: 0 }}>
          <div style={{ padding: 20, display: 'flex', flexDirection: 'column', gap: 12 }}>
            {[1,2,3].map(i => <div key={i} className="skeleton skeleton-text" style={{ width: '100%', height: 16 }} />)}
          </div>
        </div>
      ) : entries.length === 0 ? (
        <div className="card">
          <div className="empty-state">
            <div className="empty-state-icon">
              <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                <rect x="1" y="3" width="15" height="13" rx="2"/><polygon points="16 8 20 8 23 11 23 16 16 16 16 8"/>
                <circle cx="5.5" cy="18.5" r="2.5"/><circle cx="18.5" cy="18.5" r="2.5"/>
              </svg>
            </div>
            <div className="empty-state-title">No Vehicles on Watchlist</div>
            <div className="empty-state-desc">Add license plates to monitor for automatic detection and alerting</div>
          </div>
        </div>
      ) : (
        <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
          <div style={{ overflowX: 'auto' }}>
            <table>
              <thead>
                <tr>
                  <th>Plate Number</th>
                  <th>Vehicle Type</th>
                  <th>Description</th>
                  <th>Reason</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {entries.map((v) => (
                  <tr key={v.plate_number}>
                    <td style={{ fontFamily: "'JetBrains Mono', monospace", fontWeight: 700, fontSize: 13, color: 'var(--text-primary)', letterSpacing: '0.5px' }}>
                      {v.plate_number}
                    </td>
                    <td>{v.vehicle_type || '—'}</td>
                    <td style={{ color: 'var(--text-muted)', maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {v.description || '—'}
                    </td>
                    <td style={{ fontWeight: 500 }}>{v.watchlist_reason}</td>
                    <td>
                      <span className={`badge ${v.status === 'active' ? 'badge-critical' : 'badge-online'}`}>
                        {v.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {showAdd && <AddWatchlistModal onClose={() => setShowAdd(false)} onCreated={load} />}
    </div>
  )
}
