
async function request(path, options = {}) {
  const response = await fetch(`/api${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
  })

  if (!response.ok) {
    const data = await response.json().catch(() => null)

    const message = typeof data?.detail === 'string'
      ? data.detail
      : `Request failed: HTTP ${response.status}`

    throw new Error(message)
  }

  if (response.status === 204) {
    return null
  }

  return response.json()
}

export const api = {
  health: () => request('/health'),

  farmers: () => request('/farmers?limit=500'),

  fields: () => request('/fields?limit=500'),

  resources: () => request('/resources?limit=500'),

  buyers: () => request('/buyers?limit=500'),

  satellite: () =>
    request('/satellite/live?days=3'),

  createField: (data) =>
    request('/fields', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  updateResourceStatus: (id, status) =>
    request(
      `/resources/${encodeURIComponent(id)}/status?new_status=${encodeURIComponent(status)}`,
      { method: 'PATCH' }
    ),
}
