import { Routes, Route, Navigate } from 'react-router-dom'
import Layout from './components/Layout.jsx'
import Login from './pages/Login.jsx'
import Dashboard from './pages/Dashboard.jsx'
import LiveDetection from './pages/LiveDetection.jsx'
import Cameras from './pages/Cameras.jsx'
import RegisterPerson from './pages/RegisterPerson.jsx'
import Personnel from './pages/Personnel.jsx'
import Vehicles from './pages/Vehicles.jsx'
import Alerts from './pages/Alerts.jsx'
import EventLogs from './pages/EventLogs.jsx'
import EventDetails from './pages/EventDetails.jsx'
import BorderMap from './pages/BorderMap.jsx'
import System from './pages/System.jsx'
import Blockchain from './pages/Blockchain.jsx'
import { isAuthenticated } from './services/auth.js'

function ProtectedRoute({ children }) {
  if (!isAuthenticated()) {
    return <Navigate to="/login" replace />
  }
  return children
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<ProtectedRoute><Layout /></ProtectedRoute>}>
        <Route index element={<Dashboard />} />
        <Route path="live" element={<LiveDetection />} />
        <Route path="cameras" element={<Cameras />} />
        <Route path="register" element={<RegisterPerson />} />
        <Route path="personnel" element={<Personnel />} />
        <Route path="vehicles" element={<Vehicles />} />
        <Route path="alerts" element={<Alerts />} />
        <Route path="events" element={<EventLogs />} />
        <Route path="events/:eventId" element={<EventDetails />} />
        <Route path="border-map" element={<BorderMap />} />
        <Route path="blockchain" element={<Blockchain />} />
        <Route path="system" element={<System />} />
      </Route>
    </Routes>
  )
}
