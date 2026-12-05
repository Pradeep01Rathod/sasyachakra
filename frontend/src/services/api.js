const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api'

export class ApiError extends Error {
  constructor(message, status, payload = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.payload = payload
  }
}

function formatErrorDetail(data, status) {
  if (!data) {
    return `Request failed: HTTP ${status}`
  }
  if (typeof data.detail === 'string') {
    return data.detail
  }
  if (Array.isArray(data.detail)) {
    return data.detail
      .map((item) => {
        const loc = Array.isArray(item.loc) ? item.loc.slice(1).join('.') : ''
        return loc ? `${loc}: ${item.msg}` : item.msg
      })
      .join('; ')
  }
  return `Request failed: HTTP ${status}`
}

async function request(path, options = {}) {
  const { timeoutMs = 20000, signal: externalSignal, ...fetchOptions } = options
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)

  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort()
    } else {
      externalSignal.addEventListener('abort', () => controller.abort(), { once: true })
    }
  }

  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...fetchOptions,
      signal: controller.signal,
      headers: {
        'Content-Type': 'application/json',
        ...fetchOptions.headers,
      },
    })

    if (!response.ok) {
      const data = await response.json().catch(() => null)
      throw new ApiError(formatErrorDetail(data, response.status), response.status, data)
    }

    if (response.status === 204) {
      return null
    }

    return response.json()
  } catch (err) {
    if (err instanceof ApiError) {
      throw err
    }
    if (err.name === 'AbortError') {
      throw new ApiError('Request timed out or was cancelled', 408)
    }
    throw new ApiError(
      err.message || 'Network connection failed. Verify FastAPI server is running.',
      0
    )
  } finally {
    clearTimeout(timer)
  }
}

export const api = {
  // System
  health: (opts) => request('/health', opts),
  dashboardSummary: (opts) => request('/dashboard/summary', opts),

  // Farmers
  farmers: (search = '') =>
    request(`/farmers?limit=500${search ? `&search=${encodeURIComponent(search)}` : ''}`),
  createFarmer: (data) =>
    request('/farmers', { method: 'POST', body: JSON.stringify(data) }),
  updateFarmer: (id, data) =>
    request(`/farmers/${encodeURIComponent(id)}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  deleteFarmer: (id) =>
    request(`/farmers/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  farmerFields: (id) =>
    request(`/farmers/${encodeURIComponent(id)}/fields`),

  // Agricultural Fields
  fields: () => request('/fields?limit=500'),
  createField: (data) =>
    request('/fields', { method: 'POST', body: JSON.stringify(data) }),
  updateField: (id, data) =>
    request(`/fields/${encodeURIComponent(id)}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  deleteField: (id) =>
    request(`/fields/${encodeURIComponent(id)}`, { method: 'DELETE' }),

  // Machinery & Trucks
  resources: () => request('/resources?limit=500'),
  createResource: (data) =>
    request('/resources', { method: 'POST', body: JSON.stringify(data) }),
  updateResource: (id, data) =>
    request(`/resources/${encodeURIComponent(id)}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  updateResourceStatus: (id, status, autoRescue = true) =>
    request(`/resources/${encodeURIComponent(id)}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status, auto_rescue: autoRescue }),
    }),
  deleteResource: (id) =>
    request(`/resources/${encodeURIComponent(id)}`, { method: 'DELETE' }),

  // Biomass Buyers
  buyers: () => request('/buyers?limit=500'),
  createBuyer: (data) =>
    request('/buyers', { method: 'POST', body: JSON.stringify(data) }),
  updateBuyer: (id, data) =>
    request(`/buyers/${encodeURIComponent(id)}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  updateBuyerStatus: (id, status, autoRescue = true) =>
    request(`/buyers/${encodeURIComponent(id)}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status, auto_rescue: autoRescue }),
    }),
  deleteBuyer: (id) =>
    request(`/buyers/${encodeURIComponent(id)}`, { method: 'DELETE' }),

  // Satellite Intelligence (NASA FIRMS)
  satelliteLive: (days = 3, source = 'VIIRS_NOAA20_NRT', confidence = '') =>
    request(
      `/satellite/live?days=${days}&source=${encodeURIComponent(source)}${
        confidence ? `&confidence=${encodeURIComponent(confidence)}` : ''
      }`,
      { timeoutMs: 45000 }
    ),
  satelliteSync: (days = 3, source = 'VIIRS_NOAA20_NRT') =>
    request(`/satellite/sync?days=${days}&source=${encodeURIComponent(source)}`, {
      method: 'POST',
      timeoutMs: 45000,
    }),
  satelliteHotspots: (limit = 250) => request(`/satellite/hotspots?limit=${limit}`),
  satelliteSummary: () => request('/satellite/summary'),
  satelliteSyncRuns: () => request('/satellite/sync-runs?limit=15'),

  // Weather Intelligence
  weatherForecast: (lat = 30.285, lon = 75.87, horizonHours = 24, forceRefresh = false) =>
    request(
      `/weather/forecast?latitude=${lat}&longitude=${lon}&horizon_hours=${horizonHours}&force_refresh=${forceRefresh}`
    ),

  // Geospatial Routing
  routingMatrix: (payload) =>
    request('/routing/matrix', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Harvest Estimation
  harvestEstimate: (payload) =>
    request('/harvest/estimate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  harvestEstimates: (fieldId = '') =>
    request(`/harvest/estimates${fieldId ? `?field_id=${encodeURIComponent(fieldId)}` : ''}`),

  // Operational Risk
  fieldRisks: () => request('/risk/fields'),

  // MILP Optimization
  generatePlan: (payload = {}) =>
    request('/optimization/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
      timeoutMs: 45000,
    }),
  plans: (includeSimulations = true) =>
    request(`/optimization/plans?include_simulations=${includeSimulations}`),
  planDetail: (id) => request(`/optimization/plans/${encodeURIComponent(id)}`),
  activatePlan: (id, expectedInputRevision = null) =>
    request(`/optimization/plans/${encodeURIComponent(id)}/activate`, {
      method: 'POST',
      body: JSON.stringify({ expected_input_revision: expectedInputRevision }),
    }),

  // Operational Progress Tracking
  operationalTasks: (planId = '') =>
    request(`/operations/tasks${planId ? `?plan_id=${encodeURIComponent(planId)}` : ''}`),
  operationalTaskDetail: (id) =>
    request(`/operations/tasks/${encodeURIComponent(id)}`),
  startTask: (id, payload = {}) =>
    request(`/operations/tasks/${encodeURIComponent(id)}/start`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  recordBaling: (id, payload) =>
    request(`/operations/tasks/${encodeURIComponent(id)}/record-baling`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  recordPickup: (tripId, payload = {}) =>
    request(`/operations/trips/${encodeURIComponent(tripId)}/pickup`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  recordDelivery: (tripId, payload = {}) =>
    request(`/operations/trips/${encodeURIComponent(tripId)}/deliver`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  progressEvents: (planId = '') =>
    request(`/operations/progress-events${planId ? `?plan_id=${encodeURIComponent(planId)}` : ''}`),

  // Automatic Deadline Rescue
  reportDisruption: (payload) =>
    request('/rescue/disruptions', {
      method: 'POST',
      body: JSON.stringify(payload),
      timeoutMs: 45000,
    }),
  rescueEvents: (includeSimulations = true) =>
    request(`/rescue/events?include_simulations=${includeSimulations}`),
  rescueEventDetail: (id) =>
    request(`/rescue/events/${encodeURIComponent(id)}`),

  // Analytics & Benchmarks
  impactAnalytics: (planId = '') =>
    request(`/analytics/impact${planId ? `?plan_id=${encodeURIComponent(planId)}` : ''}`),
  runBenchmark: (horizonHours = 24) =>
    request('/analytics/benchmark', {
      method: 'POST',
      body: JSON.stringify({ horizon_hours: horizonHours }),
      timeoutMs: 45000,
    }),
}
