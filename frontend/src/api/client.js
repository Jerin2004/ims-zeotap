const BASE = '/api/v1';

async function req(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...options.headers },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Request failed');
  }
  return res.json();
}

export const api = {
  // Dashboard
  getDashboard: () => req('/workitems/dashboard'),

  // Work Items
  getWorkItems: (params = {}) => {
    const qs = new URLSearchParams(params).toString();
    return req(`/workitems/${qs ? '?' + qs : ''}`);
  },
  getWorkItem: (id) => req(`/workitems/${id}`),
  getWorkItemSignals: (id, limit = 100) => req(`/workitems/${id}/signals?limit=${limit}`),
  transitionWorkItem: (id, body) => req(`/workitems/${id}/transition`, {
    method: 'PATCH',
    body: JSON.stringify(body),
  }),

  // Signals
  ingestSignal: (payload) => req('/signals/', { method: 'POST', body: JSON.stringify(payload) }),
  getSignals: (params = {}) => {
    const qs = new URLSearchParams(params).toString();
    return req(`/signals/${qs ? '?' + qs : ''}`);
  },

  // Health
  health: () => fetch('/health').then(r => r.json()),
};
