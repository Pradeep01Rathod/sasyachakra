import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api } from '../services/api'

const DashboardContext = createContext(null)

export function DashboardProvider({ children }) {
  const [connected, setConnected] = useState(null)
  const [healthInfo, setHealthInfo] = useState(null)
  const [summary, setSummary] = useState(null)
  const [risks, setRisks] = useState(null)
  const [resources, setResources] = useState(null)
  const [rescueEvents, setRescueEvents] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [lastRefreshed, setLastRefreshed] = useState(null)

  const refreshAll = useCallback(async () => {
    setLoading(true)
    setError('')
    const [hRes, sRes, rRes, resRes, evRes] = await Promise.allSettled([
      api.health(),
      api.dashboardSummary(),
      api.fieldRisks(),
      api.resources(),
      api.rescueEvents(false),
    ])

    if (hRes.status === 'fulfilled') {
      setConnected(true)
      setHealthInfo(hRes.value)
    } else {
      setConnected(false)
      setHealthInfo(null)
      setError(hRes.reason?.message || 'Backend server unreachable')
    }

    setSummary(sRes.status === 'fulfilled' ? sRes.value : null)
    setRisks(rRes.status === 'fulfilled' ? rRes.value : null)
    setResources(resRes.status === 'fulfilled' ? resRes.value : null)
    setRescueEvents(evRes.status === 'fulfilled' && Array.isArray(evRes.value) ? evRes.value : [])

    if (hRes.status === 'fulfilled') {
      setLastRefreshed(new Date())
    }
    setLoading(false)
  }, [])

  useEffect(() => {
    refreshAll()
  }, [refreshAll])

  const alerts = useMemo(() => {
    const list = []
    if (connected === false) {
      list.push({
        id: 'backend-offline',
        severity: 'danger',
        title: 'Backend API Disconnected',
        detail: error || 'Unable to reach FastAPI server on port 8000.',
        to: '/dashboard/settings',
      })
    }
    if (summary?.intervention_required_plan) {
      list.push({
        id: `plan-int-${summary.intervention_required_plan.id}`,
        severity: 'danger',
        title: 'Operational Plan Requires Human Intervention',
        detail: `Plan v${summary.intervention_required_plan.version} was invalidated by a disruption with no fully feasible automatic replacement.`,
        to: '/dashboard/rescue',
      })
    }
    if (summary?.latest_rescue?.human_intervention_required && summary?.counts?.unresolved_disruptions > 0) {
      list.push({
        id: `rescue-int-${summary.latest_rescue.id}`,
        severity: 'danger',
        title: 'Unresolved Fields After Deadline Rescue',
        detail: summary.latest_rescue.summary || 'One or more fields could not be rescued automatically.',
        to: '/dashboard/rescue',
      })
    }
    for (const f of risks?.fields || []) {
      if (f.risk_level === 'infeasible' || f.risk_level === 'critical') {
        list.push({
          id: `risk-${f.field_id}`,
          severity: f.risk_level === 'infeasible' ? 'danger' : 'warning',
          title: `${f.field_name}: ${f.risk_level.toUpperCase()} deadline risk`,
          detail: f.reasons?.[0] || `Slack: ${f.deadline_slack_hours ?? 'N/A'}h`,
          to: '/dashboard/fields',
        })
      }
    }
    for (const r of resources || []) {
      if (r.status !== 'available') {
        list.push({
          id: `res-${r.id}`,
          severity: 'warning',
          title: `${r.name} is ${r.status}`,
          detail: `Assigned ${r.resource_type} (${r.operator_name}) is not currently available.`,
          to: '/dashboard/fleet',
        })
      }
    }
    if (!summary?.external_freshness?.weather) {
      list.push({
        id: 'weather-stale',
        severity: 'info',
        title: 'Weather Forecast Not Synced',
        detail: 'Fetch live Open-Meteo forecast before running weather-aware scheduling.',
        to: '/dashboard/weather',
      })
    }
    if (!summary?.external_freshness?.satellite) {
      list.push({
        id: 'sat-stale',
        severity: 'info',
        title: 'NASA FIRMS Satellite Not Synced',
        detail: 'Synchronize VIIRS thermal observations for regional context.',
        to: '/dashboard/satellite',
      })
    }
    return list
  }, [connected, error, summary, risks, resources])

  const value = {
    connected,
    healthInfo,
    summary,
    risks,
    resources,
    rescueEvents,
    alerts,
    loading,
    error,
    lastRefreshed,
    refreshAll,
  }

  return <DashboardContext.Provider value={value}>{children}</DashboardContext.Provider>
}

export function useDashboard() {
  const ctx = useContext(DashboardContext)
  if (!ctx) {
    throw new Error('useDashboard must be used within DashboardProvider')
  }
  return ctx
}
