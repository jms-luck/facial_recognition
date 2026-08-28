import { useEffect, useState, useCallback } from 'react'
import api from '../services/api.js'

function StatusBadge({ valid }) {
  return (
    <span style={{
      display: 'inline-flex', alignItems: 'center', gap: 6, padding: '4px 12px',
      borderRadius: 20, fontSize: 12, fontWeight: 600,
      background: valid ? '#0d3320' : '#3d1418',
      color: valid ? '#4ade80' : '#f87171',
      border: `1px solid ${valid ? '#166534' : '#7f1d1d'}`,
    }}>
      <span style={{ width: 8, height: 8, borderRadius: '50%', background: valid ? '#4ade80' : '#f87171' }} />
      {valid ? 'CHAIN INTACT' : 'CHAIN BROKEN'}
    </span>
  )
}

function SeverityBadge({ severity }) {
  const colors = {
    CRITICAL: { bg: '#3d1418', color: '#f87171', border: '#7f1d1d' },
    HIGH: { bg: '#3d2414', color: '#fb923c', border: '#7c4a1d' },
    MEDIUM: { bg: '#3d3414', color: '#fbbf24', border: '#7c6a1d' },
    LOW: { bg: '#143d20', color: '#4ade80', border: '#166534' },
  }
  const c = colors[severity] || colors.LOW
  return (
    <span style={{
      padding: '2px 8px', borderRadius: 4, fontSize: 11, fontWeight: 600,
      background: c.bg, color: c.color, border: `1px solid ${c.border}`,
    }}>
      {severity}
    </span>
  )
}

function BlockCard({ block, onClick }) {
  const date = new Date(block.timestamp * 1000)
  const isGenesis = block.event_id === 'GENESIS'

  return (
    <div onClick={onClick} style={{
      background: '#111827', border: '1px solid #1f2937', borderRadius: 8,
      padding: 16, cursor: 'pointer', transition: 'border-color 0.2s',
    }}
      onMouseEnter={(e) => e.currentTarget.style.borderColor = '#3b82f6'}
      onMouseLeave={(e) => e.currentTarget.style.borderColor = '#1f2937'}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
        <span style={{ fontFamily: 'monospace', fontSize: 13, color: '#60a5fa' }}>
          Block #{block.index}
        </span>
        {!isGenesis && <SeverityBadge severity={block.severity} />}
        {isGenesis && <span style={{ fontSize: 11, color: '#6b7280' }}>GENESIS</span>}
      </div>

      <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 4, color: '#e5e7eb' }}>
        {isGenesis ? 'Chain Origin' : block.event_id}
      </div>

      <div style={{ fontSize: 11, color: '#6b7280', marginBottom: 8 }}>
        {date.toLocaleString()} · {block.camera_id}
        {!isGenesis && ` · ${block.event_type}`}
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11 }}>
        <span style={{ color: '#9ca3af' }}>
          {block.evidence_count} file{block.evidence_count !== 1 ? 's' : ''} sealed
        </span>
        <span style={{ fontFamily: 'monospace', color: '#4b5563' }}>
          {block.block_hash?.slice(0, 16)}…
        </span>
      </div>

      {/* Chain link visualization */}
      <div style={{ marginTop: 8, padding: '4px 0', borderTop: '1px solid #1f2937' }}>
        <div style={{ fontSize: 10, color: '#4b5563', fontFamily: 'monospace' }}>
          prev: {block.prev_hash?.slice(0, 24)}…
        </div>
      </div>
    </div>
  )
}

function BlockDetail({ block, onClose, onVerify }) {
  const [verifyResult, setVerifyResult] = useState(null)
  const [verifying, setVerifying] = useState(false)

  const verify = async () => {
    setVerifying(true)
    try {
      const res = await api.get(`/api/blockchain/verify/${block.event_id}`)
      setVerifyResult(res.data)
    } catch (err) {
      setVerifyResult({ error: err.response?.data?.detail || 'Verification failed' })
    } finally {
      setVerifying(false)
    }
  }

  const date = new Date(block.timestamp * 1000)

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" style={{ width: 700, maxHeight: '80vh', overflow: 'auto' }} onClick={(e) => e.stopPropagation()}>
        <h2 style={{ marginBottom: 4 }}>Block #{block.index}</h2>

        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginBottom: 16 }}>
          <Field label="Event ID" value={block.event_id} />
          <Field label="Camera" value={block.camera_id} />
          <Field label="Event Type" value={block.event_type} />
          <Field label="Severity" value={block.severity} />
          <Field label="Timestamp" value={date.toLocaleString()} />
          <Field label="Nonce (PoW)" value={block.nonce} />
        </div>

        <HashField label="Block Hash" value={block.block_hash} />
        <HashField label="Previous Hash" value={block.prev_hash} />
        <HashField label="Merkle Root" value={block.merkle_root} />

        {block.evidence_records && block.evidence_records.length > 0 && (
          <div style={{ marginTop: 16 }}>
            <h3 style={{ fontSize: 14, marginBottom: 8 }}>Sealed Evidence Files</h3>
            <div style={{ background: '#0b0f14', borderRadius: 6, padding: 12 }}>
              {block.evidence_records.map((rec, i) => (
                <div key={i} style={{
                  display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                  padding: '6px 0', borderBottom: i < block.evidence_records.length - 1 ? '1px solid #1f2937' : 'none',
                }}>
                  <span style={{ fontSize: 12, color: '#e5e7eb' }}>{rec.filename}</span>
                  <span style={{ fontSize: 10, fontFamily: 'monospace', color: '#6b7280' }}>
                    {rec.file_hash?.slice(0, 20)}… ({(rec.file_size / 1024).toFixed(1)} KB)
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Verify button */}
        {block.event_id !== 'GENESIS' && (
          <div style={{ marginTop: 16 }}>
            <button className="btn btn-primary" onClick={verify} disabled={verifying}>
              {verifying ? 'Verifying…' : 'Verify Evidence Integrity'}
            </button>

            {verifyResult && !verifyResult.error && (
              <div style={{
                marginTop: 12, padding: 12, borderRadius: 6,
                background: verifyResult.all_intact ? '#0d3320' : '#3d1418',
                border: `1px solid ${verifyResult.all_intact ? '#166534' : '#7f1d1d'}`,
              }}>
                <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 8, color: verifyResult.all_intact ? '#4ade80' : '#f87171' }}>
                  {verifyResult.all_intact ? '✓ All evidence files are intact' : '✗ Evidence tampering detected!'}
                </div>
                {verifyResult.files?.map((f, i) => (
                  <div key={i} style={{ fontSize: 11, padding: '3px 0', color: f.status === 'INTACT' ? '#86efac' : f.status === 'MISSING' ? '#fbbf24' : '#f87171' }}>
                    {f.status === 'INTACT' ? '✓' : f.status === 'MISSING' ? '?' : '✗'} {f.filename} — {f.status}
                  </div>
                ))}
              </div>
            )}
            {verifyResult?.error && (
              <div style={{ marginTop: 8, color: '#f87171', fontSize: 12 }}>{verifyResult.error}</div>
            )}
          </div>
        )}

        <div className="modal-actions" style={{ marginTop: 16 }}>
          <button className="btn btn-secondary" onClick={onClose}>Close</button>
        </div>
      </div>
    </div>
  )
}

function Field({ label, value }) {
  return (
    <div>
      <div style={{ fontSize: 11, color: '#6b7280', marginBottom: 2 }}>{label}</div>
      <div style={{ fontSize: 13, color: '#e5e7eb' }}>{value}</div>
    </div>
  )
}

function HashField({ label, value }) {
  return (
    <div style={{ marginBottom: 8 }}>
      <div style={{ fontSize: 11, color: '#6b7280', marginBottom: 2 }}>{label}</div>
      <div style={{
        fontSize: 11, fontFamily: 'monospace', color: '#60a5fa',
        background: '#0b0f14', padding: '6px 10px', borderRadius: 4, wordBreak: 'break-all',
      }}>
        {value}
      </div>
    </div>
  )
}

export default function Blockchain() {
  const [stats, setStats] = useState(null)
  const [blocks, setBlocks] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [selectedBlock, setSelectedBlock] = useState(null)
  const [sealing, setSealing] = useState(false)
  const [sealResult, setSealResult] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [statsRes, chainRes] = await Promise.all([
        api.get('/api/blockchain/stats'),
        api.get('/api/blockchain/chain?limit=100'),
      ])
      setStats(statsRes.data)
      setBlocks(chainRes.data.blocks)
      setTotal(chainRes.data.total)
    } catch {
      setStats(null)
      setBlocks([])
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const sealAll = async () => {
    setSealing(true)
    setSealResult(null)
    try {
      const res = await api.post('/api/blockchain/seal-all')
      setSealResult(res.data)
      load()
    } catch (err) {
      setSealResult({ error: err.response?.data?.detail || 'Failed to seal' })
    } finally {
      setSealing(false)
    }
  }

  const openBlock = async (block) => {
    try {
      const res = await api.get(`/api/blockchain/block/${block.index}`)
      setSelectedBlock(res.data)
    } catch {
      setSelectedBlock(block)
    }
  }

  if (loading) return <div className="empty-state">Loading blockchain…</div>

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Evidence Blockchain</h1>
          <p>Tamper-proof chain-of-custody for all event evidence</p>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          {stats && <StatusBadge valid={stats.chain_valid} />}
          <button className="btn btn-primary" onClick={sealAll} disabled={sealing}>
            {sealing ? 'Sealing…' : 'Seal All Unsealed'}
          </button>
        </div>
      </div>

      {sealResult && !sealResult.error && (
        <div className="card" style={{ marginBottom: 16, background: '#0d3320', border: '1px solid #166534' }}>
          <span style={{ color: '#4ade80' }}>
            ✓ Sealed {sealResult.sealed_count} new event{sealResult.sealed_count !== 1 ? 's' : ''} into the blockchain.
          </span>
        </div>
      )}

      {/* Stats cards */}
      {stats && (
        <div className="grid grid-cols-3" style={{ marginBottom: 24, gap: 12 }}>
          <StatCard label="Chain Length" value={stats.chain_length} sub="blocks" />
          <StatCard label="Events Sealed" value={stats.events_sealed} sub="evidence bundles" />
          <StatCard label="Difficulty" value={stats.difficulty} sub={`prefix ${'0'.repeat(stats.difficulty)}…`} />
        </div>
      )}

      {/* Severity breakdown */}
      {stats?.severity_breakdown && Object.keys(stats.severity_breakdown).length > 0 && (
        <div className="card" style={{ marginBottom: 16 }}>
          <h3 style={{ fontSize: 14, marginBottom: 8 }}>Sealed Events by Severity</h3>
          <div style={{ display: 'flex', gap: 16 }}>
            {Object.entries(stats.severity_breakdown).map(([sev, count]) => (
              <div key={sev} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <SeverityBadge severity={sev} />
                <span style={{ fontSize: 13 }}>{count}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Chain visualization */}
      <div className="card">
        <h3 style={{ fontSize: 14, marginBottom: 12 }}>
          Block Chain ({total} blocks)
        </h3>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))', gap: 12 }}>
          {blocks.map((block) => (
            <BlockCard key={block.index} block={block} onClick={() => openBlock(block)} />
          ))}
        </div>
        {blocks.length === 0 && (
          <div className="empty-state">
            No blocks yet. Click "Seal All Unsealed" to hash and seal existing evidence into the blockchain.
          </div>
        )}
      </div>

      {selectedBlock && (
        <BlockDetail block={selectedBlock} onClose={() => setSelectedBlock(null)} />
      )}
    </div>
  )
}

function StatCard({ label, value, sub }) {
  return (
    <div className="card" style={{ textAlign: 'center' }}>
      <div style={{ fontSize: 28, fontWeight: 700, color: '#60a5fa' }}>{value}</div>
      <div style={{ fontSize: 13, fontWeight: 600, color: '#e5e7eb' }}>{label}</div>
      <div style={{ fontSize: 11, color: '#6b7280' }}>{sub}</div>
    </div>
  )
}
