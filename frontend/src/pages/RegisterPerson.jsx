import { useState, useRef } from 'react'
import api from '../services/api.js'

const VIEW_LABELS = ['Front', 'Left Profile', 'Right Profile']

function ViewSlot({ index, label, file, onSelect, onRemove }) {
  const inputRef = useRef()

  return (
    <div className="view-slot">
      <div className="view-label">{label}</div>
      {file ? (
        <div className="view-preview-wrapper">
          <img src={URL.createObjectURL(file)} alt={label} className="view-preview-img" />
          <button className="view-remove-btn" onClick={() => onRemove(index)} title="Remove">&times;</button>
        </div>
      ) : (
        <div className="view-placeholder" onClick={() => inputRef.current?.click()}>
          <div className="view-placeholder-icon">+</div>
          <div className="view-placeholder-text">Upload {label}</div>
        </div>
      )}
      <input
        ref={inputRef}
        type="file"
        accept="image/*"
        style={{ display: 'none' }}
        onChange={(e) => {
          if (e.target.files?.[0]) onSelect(index, e.target.files[0])
          e.target.value = ''
        }}
      />
      {!file && (
        <button className="btn btn-secondary view-browse-btn" onClick={() => inputRef.current?.click()}>
          Browse
        </button>
      )}
    </div>
  )
}

export default function RegisterPerson() {
  const [form, setForm] = useState({
    person_id: '', name: '', role: '', badge_id: '',
    assigned_bop: '', access_level: 'standard', validity_start: '', validity_end: '',
  })
  const [views, setViews] = useState([null, null, null])
  const [saving, setSaving] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)

  const update = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))

  const setView = (index, file) => {
    setViews((prev) => { const copy = [...prev]; copy[index] = file; return copy })
  }

  const removeView = (index) => {
    setViews((prev) => { const copy = [...prev]; copy[index] = null; return copy })
  }

  const uploadedCount = views.filter(Boolean).length

  const reset = () => {
    setForm({ person_id: '', name: '', role: '', badge_id: '', assigned_bop: '', access_level: 'standard', validity_start: '', validity_end: '' })
    setViews([null, null, null])
    setResult(null)
    setError(null)
  }

  const submit = async () => {
    setError(null)
    setResult(null)
    if (!form.person_id.trim() || !form.name.trim()) { setError('Person ID and Name are required.'); return }
    if (uploadedCount === 0) { setError('Upload at least one face photo.'); return }

    setSaving(true)
    try {
      const body = new FormData()
      Object.entries(form).forEach(([k, v]) => { if (v) body.append(k, v) })
      views.forEach((file) => { if (file) body.append('face_images', file) })
      const res = await api.post('/api/personnel/register', body, {
        headers: { 'Content-Type': 'multipart/form-data' }, timeout: 30000,
      })
      setResult(res.data)
    } catch (err) {
      const detail = err.response?.data?.detail
      if (err.response?.status === 409) setError(`Person ID "${form.person_id}" already exists.`)
      else if (err.response?.status === 422) setError(`Face detection failed: ${detail || 'ensure each photo has a clearly visible face'}`)
      else setError(detail || 'Registration failed. Is the backend running?')
    } finally { setSaving(false) }
  }

  return (
    <div className="animate-fade-in">
      <div className="page-header">
        <div>
          <h1>Register Person</h1>
          <p>3-view face registration for optimal recognition accuracy</p>
        </div>
      </div>

      {result ? (
        <div className="card">
          <div className="status-line status-success" style={{ marginTop: 0, marginBottom: 20 }}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M22 11.08V12a10 10 0 11-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>
            </svg>
            Successfully registered <strong style={{ margin: '0 4px' }}>{result.name}</strong> ({result.person_id}) with {result.face_count} face embedding{result.face_count > 1 ? 's' : ''}
          </div>

          <div style={{ display: 'flex', gap: 14, flexWrap: 'wrap', marginBottom: 20 }}>
            {result.faces?.map((f, i) => (
              <div key={f.id} style={{ textAlign: 'center' }}>
                <img
                  src={`${api.defaults.baseURL}/api/personnel/${result.person_id}/faces/${f.id}/image`}
                  alt={`view ${i + 1}`}
                  style={{ height: 100, width: 100, objectFit: 'cover', borderRadius: 'var(--radius-md)', border: '2px solid var(--accent-primary)' }}
                />
                <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 6 }}>
                  {VIEW_LABELS[i] || `View ${i + 1}`}
                </div>
                <div style={{ fontSize: 10, color: 'var(--text-dim)' }}>
                  det: {f.det_score?.toFixed(2) || '—'}
                </div>
              </div>
            ))}
          </div>

          <button className="btn btn-primary" onClick={reset}>Register Another Person</button>
        </div>
      ) : (
        <div className="card">
          <h3 style={{ marginTop: 0, fontSize: 14, fontWeight: 600, color: 'var(--text-secondary)', marginBottom: 16 }}>Person Information</h3>
          <div className="form-row">
            <div className="form-field"><label>Person ID *</label><input value={form.person_id} onChange={update('person_id')} placeholder="BSF-001" /></div>
            <div className="form-field"><label>Full Name *</label><input value={form.name} onChange={update('name')} placeholder="Rajesh Kumar" /></div>
          </div>
          <div className="form-row">
            <div className="form-field"><label>Role</label><input value={form.role} onChange={update('role')} placeholder="Border Officer" /></div>
            <div className="form-field"><label>Badge ID</label><input value={form.badge_id} onChange={update('badge_id')} placeholder="B-1234" /></div>
          </div>
          <div className="form-row">
            <div className="form-field"><label>Assigned BOP</label><input value={form.assigned_bop} onChange={update('assigned_bop')} placeholder="BOP-01" /></div>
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
            <div className="form-field"><label>Validity Start</label><input type="date" value={form.validity_start} onChange={update('validity_start')} /></div>
            <div className="form-field"><label>Validity End</label><input type="date" value={form.validity_end} onChange={update('validity_end')} /></div>
          </div>

          <h3 style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-secondary)', marginTop: 28, marginBottom: 4 }}>
            Face Photos — 3 Views
            <span style={{ fontWeight: 400, color: 'var(--text-dim)', marginLeft: 8, fontSize: 12 }}>
              ({uploadedCount}/3 uploaded)
            </span>
          </h3>
          <p style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 14 }}>
            Upload front, left, and right profile photos for best recognition accuracy
          </p>
          <div className="view-grid">
            {VIEW_LABELS.map((label, i) => (
              <ViewSlot key={i} index={i} label={label} file={views[i]} onSelect={setView} onRemove={removeView} />
            ))}
          </div>

          {uploadedCount > 0 && uploadedCount < 3 && (
            <div className="status-line status-pending" style={{ marginTop: 16 }}>
              Tip: Upload all 3 views for optimal recognition. You can still register with fewer.
            </div>
          )}

          {error && <div className="status-line status-error" style={{ marginTop: 16 }}>{error}</div>}

          <div className="modal-actions" style={{ marginTop: 24 }}>
            <button className="btn btn-secondary" onClick={reset}>Reset</button>
            <button className="btn btn-primary" onClick={submit} disabled={saving || !form.person_id || !form.name || uploadedCount === 0}>
              {saving ? 'Registering...' : `Register (${uploadedCount} view${uploadedCount === 1 ? '' : 's'})`}
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
