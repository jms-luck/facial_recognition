import { useState, useRef, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { login, register, faceLogin, enrollFace, setAuth } from '../services/auth.js'
import api from '../services/api.js'

function WebcamCapture({ onCapture, onCancel, buttonLabel, description }) {
  const videoRef = useRef(null)
  const canvasRef = useRef(null)
  const streamRef = useRef(null)
  const [status, setStatus] = useState('idle')
  const [error, setError] = useState(null)

  const startCamera = useCallback(async () => {
    setError(null)
    setStatus('streaming')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: 640, height: 480, facingMode: 'user' },
      })
      streamRef.current = stream
      if (videoRef.current) {
        videoRef.current.srcObject = stream
      }
    } catch {
      setError('Camera access denied. Please allow camera permissions.')
      setStatus('idle')
    }
  }, [])

  const stopCamera = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop())
      streamRef.current = null
    }
  }, [])

  const capture = useCallback(() => {
    if (!videoRef.current || !canvasRef.current) return
    setStatus('captured')

    const canvas = canvasRef.current
    const video = videoRef.current
    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
    const ctx = canvas.getContext('2d')
    ctx.drawImage(video, 0, 0)

    stopCamera()

    canvas.toBlob((blob) => {
      onCapture(blob)
    }, 'image/jpeg', 0.9)
  }, [stopCamera, onCapture])

  return (
    <div>
      {description && (
        <div style={{ textAlign: 'center', marginBottom: 12 }}>
          <div style={{ fontSize: 11, color: '#6b7280' }}>{description}</div>
        </div>
      )}
      <div style={{
        position: 'relative', width: '100%', aspectRatio: '4/3',
        background: '#0b0f14', borderRadius: 8, overflow: 'hidden', marginBottom: 12,
        border: '1px solid #374151',
      }}>
        {status === 'idle' && (
          <div style={{
            display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
            height: '100%', color: '#6b7280', gap: 10,
          }}>
            <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
              <path d="M9 3H5a2 2 0 00-2 2v4m6-6h6m-6 0v0M15 3h4a2 2 0 012 2v4M3 15v4a2 2 0 002 2h4m12-6v4a2 2 0 01-2 2h-4" />
              <circle cx="12" cy="12" r="3" />
            </svg>
            <span style={{ fontSize: 11 }}>Click below to open camera</span>
          </div>
        )}
        <video
          ref={videoRef}
          autoPlay playsInline muted
          style={{
            width: '100%', height: '100%', objectFit: 'cover',
            display: status === 'streaming' ? 'block' : 'none',
            transform: 'scaleX(-1)',
          }}
        />
        {status === 'captured' && (
          <div style={{
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            height: '100%', color: '#10b981', gap: 8,
          }}>
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
              <polyline points="20 6 9 17 4 12"/>
            </svg>
            <span style={{ fontSize: 13, fontWeight: 600 }}>Face Captured</span>
          </div>
        )}
        {status === 'streaming' && (
          <div style={{
            position: 'absolute', bottom: 8, left: '50%', transform: 'translateX(-50%)',
            display: 'flex', gap: 6, alignItems: 'center',
            background: 'rgba(0,0,0,0.6)', padding: '4px 10px', borderRadius: 12,
          }}>
            <div style={{ width: 6, height: 6, borderRadius: '50%', background: '#ef4444', animation: 'pulse 1.5s infinite' }} />
            <span style={{ fontSize: 9, color: '#fff', fontWeight: 700 }}>LIVE</span>
          </div>
        )}
      </div>
      <canvas ref={canvasRef} style={{ display: 'none' }} />

      {error && (
        <div style={{
          marginBottom: 10, padding: '8px 12px', borderRadius: 6,
          background: '#3d1418', border: '1px solid #7f1d1d', color: '#f87171', fontSize: 11,
        }}>
          {error}
        </div>
      )}

      <div style={{ display: 'flex', gap: 8 }}>
        {status === 'idle' && (
          <button onClick={startCamera} style={{
            flex: 1, padding: '10px 0', borderRadius: 6, border: 'none',
            background: '#1e40af', color: '#fff', fontSize: 13, fontWeight: 600, cursor: 'pointer',
          }}>
            Open Camera
          </button>
        )}
        {status === 'streaming' && (
          <button onClick={capture} style={{
            flex: 1, padding: '10px 0', borderRadius: 6, border: 'none',
            background: '#059669', color: '#fff', fontSize: 13, fontWeight: 600, cursor: 'pointer',
          }}>
            {buttonLabel || 'Capture'}
          </button>
        )}
        {onCancel && (
          <button onClick={() => { stopCamera(); onCancel() }} style={{
            padding: '10px 16px', borderRadius: 6, border: '1px solid #374151',
            background: 'transparent', color: '#9ca3af', fontSize: 12, cursor: 'pointer',
          }}>
            Cancel
          </button>
        )}
      </div>
    </div>
  )
}

export default function Login() {
  const [mode, setMode] = useState('login') // login | register | register-face | face
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('')
  const [faceBlob, setFaceBlob] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
  const navigate = useNavigate()

  const handleLogin = async (e) => {
    e.preventDefault()
    setError(null)
    setLoading(true)
    try {
      await login(username, password)
      navigate('/')
    } catch (err) {
      setError(err.response?.data?.detail || 'Authentication failed')
    } finally {
      setLoading(false)
    }
  }

  const handleRegisterNext = (e) => {
    e.preventDefault()
    if (!username || !password || !fullName) return
    setError(null)
    setMode('register-face')
  }

  const handleRegisterWithFace = async (blob) => {
    const face = blob || faceBlob
    setError(null)
    setLoading(true)
    try {
      await register(username, password, fullName)
      await login(username, password)

      if (face) {
        try {
          await enrollFace(face)
        } catch {
          // face enroll failed but account was created — non-critical
        }
      }
      navigate('/')
    } catch (err) {
      setError(err.response?.data?.detail || 'Registration failed')
    } finally {
      setLoading(false)
    }
  }

  const handleFaceLogin = async (blob) => {
    setError(null)
    setLoading(true)
    try {
      await faceLogin(blob)
      navigate('/')
    } catch (err) {
      setError(err.response?.data?.detail || 'Face not recognized')
      setLoading(false)
    }
  }

  return (
    <div style={{
      minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center',
      background: '#0b0f14', padding: 20,
    }}>
      <div style={{
        width: 420, maxWidth: '100%', background: '#111827', borderRadius: 12,
        border: '1px solid #1f2937', padding: 32,
      }}>
        {/* Header */}
        <div style={{ textAlign: 'center', marginBottom: 28 }}>
          <div style={{ fontSize: 28, fontWeight: 700, color: '#60a5fa', marginBottom: 4 }}>IBVAP</div>
          <div style={{ fontSize: 12, color: '#6b7280', letterSpacing: '0.5px' }}>
            Intelligent Border Video Analytics Platform
          </div>
        </div>

        {/* ─── FACE LOGIN MODE ─── */}
        {mode === 'face' && (
          <>
            <div style={{ textAlign: 'center', marginBottom: 14 }}>
              <div style={{ fontSize: 15, fontWeight: 600, color: '#e5e7eb' }}>Face Login</div>
              <div style={{ fontSize: 11, color: '#6b7280', marginTop: 4 }}>
                Position your face in frame and capture to authenticate
              </div>
            </div>
            <WebcamCapture
              buttonLabel="Capture & Login"
              onCapture={handleFaceLogin}
              onCancel={() => { setMode('login'); setError(null) }}
            />
            {error && (
              <div style={{
                marginTop: 12, padding: '8px 12px', borderRadius: 6,
                background: '#3d1418', border: '1px solid #7f1d1d', color: '#f87171', fontSize: 12,
              }}>
                {error}
              </div>
            )}
            {loading && (
              <div style={{ textAlign: 'center', marginTop: 12, fontSize: 12, color: '#60a5fa' }}>
                Verifying face...
              </div>
            )}
          </>
        )}

        {/* ─── REGISTER FACE CAPTURE STEP ─── */}
        {mode === 'register-face' && (
          <>
            <div style={{ textAlign: 'center', marginBottom: 14 }}>
              <div style={{ fontSize: 15, fontWeight: 600, color: '#e5e7eb' }}>Register Your Face</div>
              <div style={{ fontSize: 11, color: '#6b7280', marginTop: 4 }}>
                Capture your face for biometric login. This enables face-based authentication.
              </div>
            </div>

            <div style={{
              padding: '10px 14px', borderRadius: 8, background: '#1e3a5f20', border: '1px solid #1e40af30',
              marginBottom: 14, fontSize: 11, color: '#93c5fd',
            }}>
              Registering as: <strong>{fullName}</strong> ({username})
            </div>

            <WebcamCapture
              buttonLabel="Capture Face"
              description="Look directly at the camera with good lighting"
              onCapture={(blob) => { setFaceBlob(blob); handleRegisterWithFace(blob) }}
              onCancel={null}
            />

            <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
              <button
                onClick={() => setMode('register')}
                style={{
                  flex: 1, padding: '10px 0', borderRadius: 6, border: '1px solid #374151',
                  background: 'transparent', color: '#9ca3af', fontSize: 12, cursor: 'pointer',
                }}
              >
                Back
              </button>
              <button
                onClick={() => { setFaceBlob(null); handleRegisterWithFace() }}
                disabled={loading}
                style={{
                  flex: 1, padding: '10px 0', borderRadius: 6, border: '1px solid #374151',
                  background: 'transparent', color: '#6b7280', fontSize: 12, cursor: 'pointer',
                }}
              >
                {loading ? 'Creating...' : 'Skip (no face)'}
              </button>
            </div>

            {error && (
              <div style={{
                marginTop: 12, padding: '8px 12px', borderRadius: 6,
                background: '#3d1418', border: '1px solid #7f1d1d', color: '#f87171', fontSize: 12,
              }}>
                {error}
              </div>
            )}
          </>
        )}

        {/* ─── LOGIN / REGISTER FORM ─── */}
        {(mode === 'login' || mode === 'register') && (
          <>
            {/* Tab toggle */}
            <div style={{ display: 'flex', marginBottom: 20, borderRadius: 8, overflow: 'hidden', border: '1px solid #1f2937' }}>
              <button
                onClick={() => { setMode('login'); setError(null) }}
                style={{
                  flex: 1, padding: '10px 0', border: 'none', cursor: 'pointer', fontSize: 13, fontWeight: 600,
                  background: mode === 'login' ? '#1e40af' : '#1f2937',
                  color: mode === 'login' ? '#fff' : '#6b7280',
                }}
              >
                Sign In
              </button>
              <button
                onClick={() => { setMode('register'); setError(null) }}
                style={{
                  flex: 1, padding: '10px 0', border: 'none', cursor: 'pointer', fontSize: 13, fontWeight: 600,
                  background: mode === 'register' ? '#1e40af' : '#1f2937',
                  color: mode === 'register' ? '#fff' : '#6b7280',
                }}
              >
                Register
              </button>
            </div>

            <form onSubmit={mode === 'login' ? handleLogin : handleRegisterNext}>
              {mode === 'register' && (
                <div style={{ marginBottom: 14 }}>
                  <label style={{ display: 'block', fontSize: 11, color: '#9ca3af', marginBottom: 4 }}>Full Name</label>
                  <input
                    type="text" value={fullName} onChange={(e) => setFullName(e.target.value)}
                    placeholder="John Doe" required
                    style={{
                      width: '100%', padding: '10px 12px', borderRadius: 6, border: '1px solid #374151',
                      background: '#0b0f14', color: '#e5e7eb', fontSize: 14,
                    }}
                  />
                </div>
              )}

              <div style={{ marginBottom: 14 }}>
                <label style={{ display: 'block', fontSize: 11, color: '#9ca3af', marginBottom: 4 }}>Username</label>
                <input
                  type="text" value={username} onChange={(e) => setUsername(e.target.value)}
                  placeholder="operator01" required autoComplete="username"
                  style={{
                    width: '100%', padding: '10px 12px', borderRadius: 6, border: '1px solid #374151',
                    background: '#0b0f14', color: '#e5e7eb', fontSize: 14,
                  }}
                />
              </div>

              <div style={{ marginBottom: 20 }}>
                <label style={{ display: 'block', fontSize: 11, color: '#9ca3af', marginBottom: 4 }}>Password</label>
                <input
                  type="password" value={password} onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••" required
                  autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                  style={{
                    width: '100%', padding: '10px 12px', borderRadius: 6, border: '1px solid #374151',
                    background: '#0b0f14', color: '#e5e7eb', fontSize: 14,
                  }}
                />
              </div>

              {error && (
                <div style={{
                  marginBottom: 14, padding: '8px 12px', borderRadius: 6,
                  background: '#3d1418', border: '1px solid #7f1d1d', color: '#f87171', fontSize: 12,
                }}>
                  {error}
                </div>
              )}

              <button
                type="submit" disabled={loading}
                style={{
                  width: '100%', padding: '12px 0', borderRadius: 6, border: 'none',
                  background: '#1e40af', color: '#fff', fontSize: 14, fontWeight: 600,
                  cursor: loading ? 'not-allowed' : 'pointer', opacity: loading ? 0.7 : 1,
                }}
              >
                {loading ? 'Please wait...' : mode === 'login' ? 'Sign In' : 'Next — Capture Face'}
              </button>
            </form>

            {mode === 'login' && (
              <button
                onClick={() => { setError(null); setMode('face') }}
                style={{
                  width: '100%', marginTop: 12, padding: '10px 0', borderRadius: 6,
                  border: '1px solid #374151', background: 'transparent',
                  color: '#9ca3af', fontSize: 13, cursor: 'pointer',
                  display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8,
                }}
              >
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M9 3H5a2 2 0 00-2 2v4m6-6h6m-6 0v0M15 3h4a2 2 0 012 2v4M3 15v4a2 2 0 002 2h4m12-6v4a2 2 0 01-2 2h-4" />
                  <circle cx="12" cy="12" r="3" />
                </svg>
                Login with Face
              </button>
            )}

            <div style={{ marginTop: 16, textAlign: 'center', fontSize: 11, color: '#4b5563' }}>
              {mode === 'login'
                ? 'First user to register becomes admin'
                : 'Your face will be captured for biometric login'}
            </div>
          </>
        )}
      </div>
    </div>
  )
}
