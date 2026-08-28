import api from './api.js'

const TOKEN_KEY = 'ibvap_token'
const USER_KEY = 'ibvap_user'

export function getToken() {
  return localStorage.getItem(TOKEN_KEY)
}

export function getUser() {
  const data = localStorage.getItem(USER_KEY)
  return data ? JSON.parse(data) : null
}

export function isAuthenticated() {
  return !!getToken()
}

export function setAuth(token, user) {
  localStorage.setItem(TOKEN_KEY, token)
  localStorage.setItem(USER_KEY, JSON.stringify(user))
  api.defaults.headers.common['Authorization'] = `Bearer ${token}`
}

export function clearAuth() {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
  delete api.defaults.headers.common['Authorization']
}

export async function login(username, password) {
  const res = await api.post('/api/auth/login', { username, password })
  const { access_token, ...user } = res.data
  setAuth(access_token, user)
  return user
}

export async function register(username, password, full_name, role = 'operator') {
  const res = await api.post('/api/auth/register', { username, password, full_name, role })
  return res.data
}

export async function getMe() {
  const res = await api.get('/api/auth/me')
  return res.data
}

export async function faceLogin(imageBlob) {
  const formData = new FormData()
  formData.append('file', imageBlob, 'face.jpg')
  const res = await api.post('/api/auth/face/login', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  const { access_token, ...user } = res.data
  setAuth(access_token, user)
  return user
}

export async function enrollFace(imageBlob) {
  const formData = new FormData()
  formData.append('file', imageBlob, 'face.jpg')
  const res = await api.post('/api/auth/face/enroll', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return res.data
}

// Initialize auth header from stored token on app load
const storedToken = getToken()
if (storedToken) {
  api.defaults.headers.common['Authorization'] = `Bearer ${storedToken}`
}

// Intercept 401 responses to auto-logout
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      clearAuth()
      if (window.location.pathname !== '/login') {
        window.location.href = '/login'
      }
    }
    return Promise.reject(error)
  }
)
