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

async function requestText(path, options = {}) {
  const res = await fetch(path, { ...options })
  if (!res.ok) throw new Error(res.statusText || `Request failed (${res.status})`)
  return res.text()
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
  testWebhook: (url = null, which = 'programs') =>
    request('/api/settings/test-webhook', {
      method: 'POST',
      body: JSON.stringify({ discord_webhook_url: url || null, recon_webhook_url: url || null, which }),
    }),

  // ---- Recon (recon-only attack-surface mapping) ----
  reconOverview: () => request('/api/recon/overview'),
  reconTargets: () => request('/api/recon/targets'),
  reconTarget: (id) => request(`/api/recon/targets/${id}`),
  createReconTarget: (payload) =>
    request('/api/recon/targets', { method: 'POST', body: JSON.stringify(payload) }),
  updateReconTarget: (id, payload) =>
    request(`/api/recon/targets/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteReconTarget: (id) => request(`/api/recon/targets/${id}`, { method: 'DELETE' }),
  setReconLimits: (id, payload) =>
    request(`/api/recon/targets/${id}/limits`, { method: 'PUT', body: JSON.stringify(payload) }),
  startReconScan: (id, payload = {}) =>
    request(`/api/recon/targets/${id}/scan`, { method: 'POST', body: JSON.stringify(payload) }),
  stopReconScan: () => request('/api/recon/scan/stop', { method: 'POST' }),
  reconStatus: () => request('/api/recon/scan/status'),
  reconSummary: (id) => request(`/api/recon/targets/${id}/summary`),
  reconRuns: (id) => request(`/api/recon/targets/${id}/runs`),

  reconEndpoints: (id, params = {}) => {
    const qs = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.set(k, v)
    })
    return request(`/api/recon/targets/${id}/endpoints?${qs.toString()}`)
  },
  reconParams: (id, params = {}) => {
    const qs = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.set(k, v)
    })
    return request(`/api/recon/targets/${id}/params?${qs.toString()}`)
  },
  reconFindings: (id) => request(`/api/recon/targets/${id}/findings`),
  reconSchemas: (id) => request(`/api/recon/targets/${id}/schemas`),
  reconBrief: (id, top = 25) => request(`/api/recon/targets/${id}/brief?top=${top}`),
  reconReport: (id, top = 25) => requestText(`/api/recon/targets/${id}/report?top=${top}`),
  setReconWebhook: (id, payload) =>
    request(`/api/recon/targets/${id}/webhook`, { method: 'PUT', body: JSON.stringify(payload) }),
  testReconWebhook: (id, url = null) =>
    request(`/api/recon/targets/${id}/test-webhook`, { method: 'POST', body: JSON.stringify({ discord_webhook_url: url || null }) }),
}
