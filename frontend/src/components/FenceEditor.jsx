import { useRef, useState, useEffect, useCallback } from 'react'
import api from '../services/api.js'

const NUM_ZONES = 3
const ZONE_COLORS = ['#00ff00', '#3b82f6', '#f97316']
const ZONE_NAMES = ['Zone-1', 'Zone-2', 'Zone-3']
const FENCE_WIRE_COUNT = 4

function perspectiveHeight(y, containerHeight) {
  const depthRatio = y / containerHeight
  return 80 * (0.3 + 0.7 * depthRatio)
}

function Fence3DOverlay({ zones, containerWidth, containerHeight, activeZone, currentPoints }) {
  if (!containerWidth || !containerHeight) return null

  const renderZoneFence = (points, color, opacity = 1) => {
    if (points.length < 2) return null

    const pxPoints = points.map(([x, y]) => [x * containerWidth, y * containerHeight])
    const topPoints = pxPoints.map(([px, py]) => {
      const h = perspectiveHeight(py, containerHeight)
      return [px, py - h]
    })

    const elements = []
    const n = pxPoints.length
    const isClosed = n >= 3

    // Ground fill
    if (isClosed) {
      const groundPath = pxPoints.map(([x, y], i) => `${i === 0 ? 'M' : 'L'}${x},${y}`).join(' ') + ' Z'
      elements.push(
        <path key="ground" d={groundPath} fill={color} fillOpacity={0.12 * opacity} stroke={color}
          strokeWidth={2} strokeOpacity={opacity} />
      )
    }

    // Wall panels + wires + mesh
    const limit = isClosed ? n : n - 1
    for (let i = 0; i < limit; i++) {
      const j = (i + 1) % n
      const [bx1, by1] = pxPoints[i]
      const [bx2, by2] = pxPoints[j]
      const [tx1, ty1] = topPoints[i]
      const [tx2, ty2] = topPoints[j]

      // Wall panel
      const wallPath = `M${bx1},${by1} L${bx2},${by2} L${tx2},${ty2} L${tx1},${ty1} Z`
      elements.push(
        <path key={`wall-${i}`} d={wallPath} fill={color} fillOpacity={0.06 * opacity} />
      )

      // Horizontal wires
      for (let w = 1; w <= FENCE_WIRE_COUNT; w++) {
        const t = w / (FENCE_WIRE_COUNT + 1)
        const wx1 = bx1 + t * (tx1 - bx1)
        const wy1 = by1 + t * (ty1 - by1)
        const wx2 = bx2 + t * (tx2 - bx2)
        const wy2 = by2 + t * (ty2 - by2)
        elements.push(
          <line key={`wire-${i}-${w}`} x1={wx1} y1={wy1} x2={wx2} y2={wy2}
            stroke={color} strokeWidth={0.7} strokeOpacity={0.6 * opacity} />
        )
      }

      // Top rail
      elements.push(
        <line key={`rail-${i}`} x1={tx1} y1={ty1} x2={tx2} y2={ty2}
          stroke={color} strokeWidth={2} strokeOpacity={opacity} />
      )

      // Diamond mesh
      const segLen = Math.sqrt((bx2 - bx1) ** 2 + (by2 - by1) ** 2)
      const numDiamonds = Math.max(2, Math.floor(segLen / 35))
      for (let d = 0; d < numDiamonds; d++) {
        const t1 = d / numDiamonds
        const t2 = (d + 1) / numDiamonds
        elements.push(
          <line key={`mesh-a-${i}-${d}`}
            x1={bx1 + t1 * (bx2 - bx1)} y1={by1 + t1 * (by2 - by1)}
            x2={tx1 + t2 * (tx2 - tx1)} y2={ty1 + t2 * (ty2 - ty1)}
            stroke={color} strokeWidth={0.5} strokeOpacity={0.25 * opacity} />,
          <line key={`mesh-b-${i}-${d}`}
            x1={bx1 + t2 * (bx2 - bx1)} y1={by1 + t2 * (by2 - by1)}
            x2={tx1 + t1 * (tx2 - tx1)} y2={ty1 + t1 * (ty2 - ty1)}
            stroke={color} strokeWidth={0.5} strokeOpacity={0.25 * opacity} />
        )
      }
    }

    // Vertical posts with ground anchors
    for (let i = 0; i < n; i++) {
      const [bx, by] = pxPoints[i]
      const [tx, ty] = topPoints[i]
      const depthScale = 0.6 + 0.4 * (by / containerHeight)

      // Ground shadow
      elements.push(
        <ellipse key={`shadow-${i}`} cx={bx + 4} cy={by + 3}
          rx={10 * depthScale} ry={5 * depthScale}
          fill="#000" fillOpacity={0.4 * opacity} />
      )
      // Base plate
      elements.push(
        <ellipse key={`base-${i}`} cx={bx} cy={by}
          rx={7 * depthScale} ry={3.5 * depthScale}
          fill={color} fillOpacity={0.8 * opacity} stroke="#fff" strokeWidth={0.5} strokeOpacity={0.5 * opacity} />
      )
      // Post
      elements.push(
        <line key={`post-${i}`} x1={bx} y1={by} x2={tx} y2={ty}
          stroke={color} strokeWidth={3} strokeOpacity={opacity} />
      )
      // Post cap
      elements.push(
        <circle key={`cap-${i}`} cx={tx} cy={ty} r={3}
          fill="#fff" fillOpacity={0.9 * opacity} stroke={color} strokeWidth={1} strokeOpacity={opacity} />
      )
    }

    // Intermediate posts
    for (let i = 0; i < limit; i++) {
      const j = (i + 1) % n
      const [bx1, by1] = pxPoints[i]
      const [bx2, by2] = pxPoints[j]
      const segLen = Math.sqrt((bx2 - bx1) ** 2 + (by2 - by1) ** 2)
      const numMid = Math.max(1, Math.floor(segLen / 60))
      for (let p = 1; p <= numMid; p++) {
        const t = p / (numMid + 1)
        const mx = bx1 + t * (bx2 - bx1)
        const my = by1 + t * (by2 - by1)
        const mh = perspectiveHeight(my, containerHeight)
        const mtx = mx
        const mty = my - mh
        elements.push(
          <line key={`mid-${i}-${p}`} x1={mx} y1={my} x2={mtx} y2={mty}
            stroke={color} strokeWidth={2} strokeOpacity={0.7 * opacity} />,
          <circle key={`mid-cap-${i}-${p}`} cx={mtx} cy={mty} r={2}
            fill={color} fillOpacity={0.7 * opacity} />
        )
      }
    }

    // Ground shadow projection
    if (isClosed) {
      for (let i = 0; i < n; i++) {
        const j = (i + 1) % n
        const [bx1, by1] = pxPoints[i]
        const [bx2, by2] = pxPoints[j]
        const h1 = topPoints[i][1] - by1
        const h2 = topPoints[j][1] - by2
        const sx1 = bx1 + Math.abs(h1) * 0.3
        const sy1 = by1 + Math.abs(h1) * 0.12
        const sx2 = bx2 + Math.abs(h2) * 0.3
        const sy2 = by2 + Math.abs(h2) * 0.12
        const shadowPath = `M${bx1},${by1} L${bx2},${by2} L${sx2},${sy2} L${sx1},${sy1} Z`
        elements.push(
          <path key={`gshadow-${i}`} d={shadowPath} fill="#000" fillOpacity={0.15 * opacity} />
        )
      }
    }

    return elements
  }

  return (
    <svg style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none' }}>
      {zones.map((zone, idx) => (
        <g key={idx} style={{ opacity: idx === activeZone ? 1 : 0.5 }}>
          {renderZoneFence(zone.points, zone.color)}
        </g>
      ))}
      {currentPoints.length > 0 && (
        <g>
          {renderZoneFence(currentPoints, ZONE_COLORS[activeZone] || '#00ff00')}
          {currentPoints.map(([x, y], i) => (
            <circle key={`cur-${i}`}
              cx={x * containerWidth} cy={y * containerHeight} r={6}
              fill={ZONE_COLORS[activeZone]} stroke="#fff" strokeWidth={1.5}
              style={{ cursor: 'pointer', pointerEvents: 'all' }} />
          ))}
        </g>
      )}
    </svg>
  )
}

export default function FenceEditor({ camera, onClose, onSaved }) {
  const containerRef = useRef(null)
  const [zones, setZones] = useState([])
  const [activeZone, setActiveZone] = useState(0)
  const [currentPoints, setCurrentPoints] = useState([])
  const [saving, setSaving] = useState(false)
  const [containerSize, setContainerSize] = useState({ w: 0, h: 0 })
  const [imgError, setImgError] = useState(false)
  const apiBase = api.defaults.baseURL || ''

  // Load existing fence data
  useEffect(() => {
    const loadFence = async () => {
      try {
        const res = await api.get(`/api/cameras/${camera.camera_id}/fence`)
        if (res.data.zones && res.data.zones.length > 0) {
          setZones(res.data.zones)
          setActiveZone(res.data.zones.length < NUM_ZONES ? res.data.zones.length : 0)
        }
      } catch {
        // Try parsing legacy format from camera object
        try {
          const pts = camera.virtual_fence ? JSON.parse(camera.virtual_fence) : []
          if (pts.length > 0) {
            if (typeof pts[0] === 'object' && !Array.isArray(pts[0])) {
              setZones(pts)
            } else {
              setZones([{ name: 'Zone-1', color: '#00ff00', points: pts }])
              setActiveZone(1)
            }
          }
        } catch { /* empty */ }
      }
    }
    loadFence()
  }, [camera])

  // Track container size for coordinate conversion
  useEffect(() => {
    const updateSize = () => {
      if (containerRef.current) {
        const rect = containerRef.current.getBoundingClientRect()
        setContainerSize({ w: rect.width, h: rect.height })
      }
    }
    updateSize()
    const timer = setTimeout(updateSize, 200)
    window.addEventListener('resize', updateSize)
    return () => { window.removeEventListener('resize', updateSize); clearTimeout(timer) }
  }, [imgError])

  const handleImageLoad = useCallback(() => {
    if (containerRef.current) {
      const rect = containerRef.current.getBoundingClientRect()
      setContainerSize({ w: rect.width, h: rect.height })
    }
  }, [])

  const addPoint = (e) => {
    if (activeZone >= NUM_ZONES && zones.length >= NUM_ZONES) return
    const rect = containerRef.current.getBoundingClientRect()
    const x = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width))
    const y = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height))
    setCurrentPoints((p) => [...p, [x, y]])
  }

  const closeCurrentZone = () => {
    if (currentPoints.length < 3) return
    const newZone = {
      name: ZONE_NAMES[zones.length] || `Zone-${zones.length + 1}`,
      color: ZONE_COLORS[zones.length] || '#ffffff',
      points: currentPoints,
    }
    setZones((z) => [...z, newZone])
    setCurrentPoints([])
    setActiveZone(zones.length + 1)
  }

  const undoPoint = () => setCurrentPoints((p) => p.slice(0, -1))

  const clearCurrent = () => setCurrentPoints([])

  const removeZone = (idx) => {
    setZones((z) => z.filter((_, i) => i !== idx))
    setCurrentPoints([])
    setActiveZone(Math.max(0, idx))
  }

  const resetAll = () => {
    setZones([])
    setCurrentPoints([])
    setActiveZone(0)
  }

  const save = async () => {
    setSaving(true)
    try {
      const allZones = [...zones]
      if (currentPoints.length >= 3) {
        allZones.push({
          name: ZONE_NAMES[allZones.length] || `Zone-${allZones.length + 1}`,
          color: ZONE_COLORS[allZones.length] || '#ffffff',
          points: currentPoints,
        })
      }
      await api.put(`/api/cameras/${camera.camera_id}/fence`, allZones)
      onSaved?.()
      onClose()
    } finally {
      setSaving(false)
    }
  }

  const totalZones = zones.length + (currentPoints.length >= 3 ? 1 : 0)
  const canDraw = zones.length < NUM_ZONES

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" style={{ width: 840, maxWidth: '95vw' }} onClick={(e) => e.stopPropagation()}>
        <h2 style={{ marginBottom: 4 }}>3D Virtual Fence — {camera.camera_name}</h2>
        <p style={{ fontSize: 12, color: '#7d8b99', marginTop: 0, marginBottom: 12 }}>
          Draw up to {NUM_ZONES} fence zones. Click to place vertices, then "Close Zone" to finish each polygon.
        </p>

        {/* Zone status bar */}
        <div style={{ display: 'flex', gap: 8, marginBottom: 10 }}>
          {Array.from({ length: NUM_ZONES }).map((_, i) => {
            const zone = zones[i]
            const isActive = i === activeZone || (i === zones.length && canDraw)
            return (
              <div key={i} style={{
                flex: 1, padding: '6px 10px', borderRadius: 6,
                border: `2px solid ${ZONE_COLORS[i]}`,
                background: zone ? `${ZONE_COLORS[i]}22` : isActive ? `${ZONE_COLORS[i]}11` : '#1a1f2e',
                opacity: zone || isActive ? 1 : 0.4,
                display: 'flex', alignItems: 'center', justifyContent: 'space-between',
              }}>
                <span style={{ fontSize: 12, fontWeight: 600, color: ZONE_COLORS[i] }}>
                  {ZONE_NAMES[i]}
                </span>
                {zone ? (
                  <button onClick={() => removeZone(i)}
                    style={{ background: 'none', border: 'none', color: '#ff6b6b', cursor: 'pointer', fontSize: 14, padding: 0 }}>
                    ✕
                  </button>
                ) : isActive ? (
                  <span style={{ fontSize: 10, color: '#7d8b99' }}>drawing...</span>
                ) : (
                  <span style={{ fontSize: 10, color: '#4a5568' }}>empty</span>
                )}
              </div>
            )
          })}
        </div>

        {/* Camera feed + 3D fence overlay */}
        <div ref={containerRef}
          style={{ position: 'relative', width: '100%', lineHeight: 0, cursor: canDraw ? 'crosshair' : 'default', borderRadius: 6, overflow: 'hidden', minHeight: 360, background: '#0b0f14' }}
          onClick={canDraw ? addPoint : undefined}>
          {!imgError ? (
            <img
              src={`${apiBase}/api/cameras/${camera.camera_id}/snapshot?t=${Date.now()}`}
              alt="camera feed"
              style={{ width: '100%', display: 'block' }}
              draggable={false}
              onLoad={handleImageLoad}
              onError={() => setImgError(true)}
            />
          ) : (
            <div style={{
              width: '100%', aspectRatio: '16/9', display: 'flex', flexDirection: 'column',
              alignItems: 'center', justifyContent: 'center', background: '#111827',
              border: '1px dashed #374151', borderRadius: 6,
            }}>
              <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="#6b7280" strokeWidth="1.5">
                <rect x="2" y="3" width="20" height="14" rx="2"/>
                <line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/>
              </svg>
              <span style={{ color: '#6b7280', fontSize: 12, marginTop: 8 }}>
                Camera offline — draw fence on placeholder
              </span>
              <span style={{ color: '#4b5563', fontSize: 11, marginTop: 4 }}>
                Click anywhere to place fence points
              </span>
            </div>
          )}
          <Fence3DOverlay
            zones={zones}
            containerWidth={containerSize.w}
            containerHeight={containerSize.h}
            activeZone={activeZone}
            currentPoints={currentPoints}
          />
        </div>

        {/* Controls */}
        <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 12, flexWrap: 'wrap', gap: 8 }}>
          <div style={{ display: 'flex', gap: 8 }}>
            <button className="btn btn-secondary" onClick={undoPoint} disabled={currentPoints.length === 0}>
              Undo
            </button>
            <button className="btn btn-secondary" onClick={clearCurrent} disabled={currentPoints.length === 0}>
              Clear Zone
            </button>
            <button className="btn btn-secondary" onClick={closeCurrentZone} disabled={currentPoints.length < 3}
              style={currentPoints.length >= 3 ? { borderColor: ZONE_COLORS[zones.length], color: ZONE_COLORS[zones.length] } : {}}>
              Close Zone ({currentPoints.length} pts)
            </button>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button className="btn btn-secondary" onClick={resetAll} disabled={zones.length === 0 && currentPoints.length === 0}>
              Reset All
            </button>
            <button className="btn btn-secondary" onClick={onClose}>Cancel</button>
            <button className="btn btn-primary" onClick={save} disabled={saving || totalZones === 0}>
              {saving ? 'Saving…' : `Save ${totalZones} Zone${totalZones !== 1 ? 's' : ''}`}
            </button>
          </div>
        </div>

        {/* Instructions */}
        <div style={{ marginTop: 10, fontSize: 11, color: '#5a6577', lineHeight: 1.5 }}>
          <strong>Controls:</strong> Click on the image to place fence vertices. Each zone needs at least 3 points.
          The fence renders in 3D perspective — posts are taller near the camera (bottom) and shorter farther away (top).
          Ground anchors and shadows make the fence appear physically attached to the surface.
        </div>
      </div>
    </div>
  )
}
