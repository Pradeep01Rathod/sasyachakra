import { Navigate } from 'react-router-dom'

/**
 * Legacy Operations.jsx replaced by the modular DashboardLayout and /dashboard/* pages.
 * Retained as a redirect wrapper for any external import compatibility.
 */
export default function Operations() {
  return <Navigate to="/dashboard" replace />
}
