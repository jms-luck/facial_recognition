import { useEffect, useState, useCallback } from 'react'
import api from '../services/api.js'

const EMPTY_FORM = {
  person_id: '',
  name: '',
  role: '',
  badge_id: '',
  assigned_bop: '',
  access_level: 'standard',
  validity_start: '',
  validity_end: '',
}

function FilePreviewGrid({ files, onRemove }) {
  if (files.length === 0) return null
  return (
    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 8 }}>
      {files.map((f, i) => (
        <div key={i} style={{ position: 'relative' }}>
          <img
            src={URL.createObjectURL(f)}
            alt={`view ${i + 1}`}
            style={{ height: 80, width: 80, objectFit: 'cover', borderRadius: 'var(--radius-md)', border: '1px solid var(--border-primary)' }}
          />
          <button
            onClick={() => onRemove(i)}
            title="Remove"
            style={{
              position: 'absolute', top: -6, right: -6, width: 20, height: 20, borderRadius: '50%',
              background: 'var(--severity-critical)', color: '#fff', border: '2px solid var(--bg-secondary)', cursor: 'pointer', fontSize: 12, lineHeight: '16px', padding: 0,
            }}
          >
            &times;
          </button>
        </div>
      ))}
    </div>
  )
}

function AddPersonModal({ onClose, onCreated }) {
  const [form, setForm] = useState(EMPTY_FORM)
  const [files, setFiles] = useState([])
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)

  const update = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))

  const onFilesChange = (e) => {
    const picked = Array.from(e.target.files || [])
    setFiles((prev) => [...prev, ...picked])
    e.target.value = ''
  }

  const removeFile = (index) => setFiles((prev) => prev.filter((_, i) => i !== index))

  const submit = async () => {
    if (files.length === 0) {
      setError('At least one face photo is required')
      return
    }
    setSaving(true)
    setError(null)
    try {
      const body = new FormData()
      Object.entries(form).forEach(([k, v]) => body.append(k, v))
      files.forEach((f) => body.append('face_images', f))
      await api.post('/api/personnel/register', body, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      onCreated()
      onClose()
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to register person')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" style={{ width: 560 }} onClick={(e) => e.stopPropagation()}>
        <h2>Register Personnel</h2>
        <p style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: -12, marginBottom: 20 }}>
          Add authorized person with face photos for recognition
        </p>

        <div className="form-row">
          <div className="form-field">
            <label>Person ID</label>
            <input value={form.person_id} onChange={update('person_id')} placeholder="PER-001" />
          </div>
          <div className="form-field">
            <label>Full Name</label>
            <input value={form.name} onChange={update('name')} placeholder="Jane Doe" />
          </div>
        </div>

        <div className="form-row">
          <div className="form-field">
            <label>Role</label>
            <input value={form.role} onChange={update('role')} placeholder="Border Patrol Officer" />
          </div>
          <div className="form-field">
            <label>Badge ID</label>
            <input value={form.badge_id} onChange={update('badge_id')} placeholder="B-4471" />
          </div>
        </div>

        <div className="form-row">
          <div className="form-field">
            <label>Assigned BOP</label>
            <input value={form.assigned_bop} onChange={update('assigned_bop')} placeholder="BOP-01" />
          </div>
          <div className="form-field">
            <label>Access Level</label>
            <select value={form.access_level} onChange={update('access_level')}>
              <option value="standard">Standard</option>
              <option value="elevated">Elevated</option>
              <option value="admin">Admin</option>
            </select>
          </div>
        </div>

        <div className="form-row">
          <div className="form-field">
            <label>Validity Start</label>
            <input type="date" value={form.validity_start} onChange={update('validity_start')} />
          </div>
          <div className="form-field">
            <label>Validity End</label>
            <input type="date" value={form.validity_end} onChange={update('validity_end')} />
          </div>
        </div>

        <div className="form-field">
          <label>Face Photos (multiple angles recommended)</label>
          <input type="file" accept="image/*" multiple onChange={onFilesChange} />
          <FilePreviewGrid files={files} onRemove={removeFile} />
        </div>

        {error && <div className="status-line status-error">{error}</div>}

        <div className="modal-actions">
          <button className="btn btn-secondary" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" onClick={submit} disabled={saving || !form.person_id || !form.name || files.length === 0}>
            {saving ? 'Registering...' : `Register (${files.length} photo${files.length === 1 ? '' : 's'})`}
          </button>
        </div>
      </div>
    </div>
  )
}

function ManageFacesModal({ person, onClose, onChanged }) {
  const [detail, setDetail] = useState(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const apiBase = api.defaults.baseURL

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const res = await api.get(`/api/personnel/${person.person_id}`)
      setDetail(res.data)
    } catch {
      setDetail(null)
    } finally {
      setLoading(false)
    }
  }, [person.person_id])

  useEffect(() => { load() }, [load])

  const addViews = async (e) => {
    const picked = Array.from(e.target.files || [])
    e.target.value = ''
    if (picked.length === 0) return
    setBusy(true)
    setError(null)
    try {
      const body = new FormData()
      picked.forEach((f) => body.append('face_images', f))
      await api.post(`/api/personnel/${person.person_id}/faces`, body, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      await load()
      onChanged()
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to add view')
    } finally {
      setBusy(false)
    }
  }

  const removeView = async (faceId) => {
    setBusy(true)
    setError(null)
    try {
      await api.delete(`/api/personnel/${person.person_id}/faces/${faceId}`)
      await load()
      onChanged()
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to remove view')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" style={{ width: 560 }} onClick={(e) => e.stopPropagation()}>
        <h2>Registered Views — {person.name}</h2>
        <p style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: -12, marginBottom: 20 }}>
          Manage face registration views for improved recognition
        </p>

        {loading ? (
          <div style={{ display: 'flex', gap: 12 }}>
            {[1,2,3].map(i => <div key={i} className="skeleton" style={{ width: 100, height: 100, borderRadius: 'var(--radius-md)' }} />)}
          </div>
        ) : (
          <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
            {detail?.faces?.map((f) => (
              <div key={f.id} style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 6 }}>
                <img
                  src={`${apiBase}/api/personnel/${person.person_id}/faces/${f.id}/image`}
                  alt={`view ${f.id}`}
                  style={{ height: 100, width: 100, objectFit: 'cover', borderRadius: 'var(--radius-md)', border: '1px solid var(--border-primary)' }}
                />
                <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>
                  det: {f.det_score ? f.det_score.toFixed(2) : '—'}
                </div>
                <button className="btn btn-danger btn-sm" onClick={() => removeView(f.id)} disabled={busy} style={{ width: '100%', fontSize: 11 }}>
                  Remove
                </button>
              </div>
            ))}
            {(!detail?.faces || detail.faces.length === 0) && (
              <div className="empty-state" style={{ width: '100%', padding: '24px 16px' }}>
                <div className="empty-state-desc">No views registered</div>
              </div>
            )}
          </div>
        )}

        <div className="form-field" style={{ marginTop: 20 }}>
          <label>Add Additional Views</label>
          <input type="file" accept="image/*" multiple onChange={addViews} disabled={busy} />
        </div>

        {error && <div className="status-line status-error">{error}</div>}

        <div className="modal-actions">
          <button className="btn btn-secondary" onClick={onClose}>Close</button>
        </div>
      </div>
    </div>
  )
}

export default function Personnel() {
  const [people, setPeople] = useState([])
  const [loading, setLoading] = useState(true)
  const [showAdd, setShowAdd] = useState(false)
  const [managingPerson, setManagingPerson] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const res = await api.get('/api/personnel')
      setPeople(res.data)
    } catch {
      setPeople([])
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  return (
    <div className="animate-fade-in">
      <div className="page-header">
        <div>
          <h1>Personnel Registry</h1>
          <p>Authorized personnel with multi-view face recognition — {people.length} registered</p>
        </div>
        <button className="btn btn-primary" onClick={() => setShowAdd(true)}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
            <line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>
          </svg>
          Add Person
        </button>
      </div>

      {loading ? (
        <div className="card" style={{ padding: 0 }}>
          <div style={{ padding: 20, display: 'flex', flexDirection: 'column', gap: 12 }}>
            {[1,2,3].map(i => <div key={i} className="skeleton skeleton-text" style={{ width: '100%', height: 16 }} />)}
          </div>
        </div>
      ) : people.length === 0 ? (
        <div className="card">
          <div className="empty-state">
            <div className="empty-state-icon">
              <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                <path d="M17 21v-2a4 4 0 00-4-4H5a4 4 0 00-4 4v2"/><circle cx="9" cy="7" r="4"/>
                <line x1="20" y1="8" x2="20" y2="14"/><line x1="23" y1="11" x2="17" y2="11"/>
              </svg>
            </div>
            <div className="empty-state-title">No Personnel Registered</div>
            <div className="empty-state-desc">Register authorized personnel to enable face-based identity verification</div>
          </div>
        </div>
      ) : (
        <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
          <div style={{ overflowX: 'auto' }}>
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>ID</th>
                  <th>Role</th>
                  <th>Badge</th>
                  <th>BOP</th>
                  <th>Access</th>
                  <th>Face Views</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {people.map((p) => (
                  <tr key={p.person_id}>
                    <td style={{ fontWeight: 600, color: 'var(--text-primary)' }}>{p.name}</td>
                    <td style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: 12 }}>{p.person_id}</td>
                    <td>{p.role || '—'}</td>
                    <td>{p.badge_id || '—'}</td>
                    <td>{p.assigned_bop || '—'}</td>
                    <td><span className="badge badge-low">{p.access_level}</span></td>
                    <td>
                      <span style={{ fontWeight: 600, color: p.face_count > 0 ? 'var(--accent-primary)' : 'var(--text-muted)' }}>
                        {p.face_count}
                      </span>
                    </td>
                    <td>
                      <button className="btn btn-secondary btn-sm" onClick={() => setManagingPerson(p)}>
                        Manage Views
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {showAdd && <AddPersonModal onClose={() => setShowAdd(false)} onCreated={load} />}
      {managingPerson && <ManageFacesModal person={managingPerson} onClose={() => setManagingPerson(null)} onChanged={load} />}
    </div>
  )
}
