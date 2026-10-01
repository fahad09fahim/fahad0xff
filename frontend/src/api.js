// Thin fetch wrapper around the Fahad0xFinder backend API.

async function request(path, options = {}) {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) {
    let detail = res.statusText
    try {
      const body = await res.json()
      detail = body.detail || detail
    } catch {
      /* ignore */
    }
    throw new Error(detail || `Request failed (${res.status})`)
  }
  return res.json()
}

export const api = {
  status: () => request('/api/status'),
  health: () => request('/api/health'),

  programs: (params = {}) => {
    const qs = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.set(k, v)
    })
    return request(`/api/programs?${qs.toString()}`)
  },
  program: (id) => request(`/api/programs/${id}`),
  platforms: () => request('/api/platforms'),
  analyze: (url) => request('/api/analyze', { method: 'POST', body: JSON.stringify({ url }) }),

  startDiscover: () => request('/api/discover', { method: 'POST' }),
  stopDiscover: () => request('/api/discover/stop', { method: 'POST' }),
  discoverStatus: () => request('/api/discover/status'),
  startVerify: (programIds = null) =>
    request('/api/verify', { method: 'POST', body: JSON.stringify({ program_ids: programIds }) }),

  runs: () => request('/api/runs'),
  changes: (limit = 200) => request(`/api/changes?limit=${limit}`),
  notifications: (limit = 200) => request(`/api/notifications?limit=${limit}`),
  review: () => request('/api/review'),
  reviewDecision: (id, decision, reason = '') =>
    request(`/api/review/${id}`, { method: 'POST', body: JSON.stringify({ decision, reason }) }),

  settings: () => request('/api/settings'),
  saveSettings: (payload) => request('/api/settings', { method: 'POST', body: JSON.stringify(payload) }),
  testWebhook: (url = null) =>
    request('/api/settings/test-webhook', { method: 'POST', body: JSON.stringify({ discord_webhook_url: url || null }) }),
}
