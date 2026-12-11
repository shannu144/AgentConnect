const rawApiBase = (import.meta.env.VITE_API_BASE_URL || '').trim();
const API_BASE =
  rawApiBase && !rawApiBase.includes('<') && !rawApiBase.includes('your-')
    ? rawApiBase.replace(/\/+$/, '')
    : '/api/v1';

class ApiClient {
  getToken() {
    return localStorage.getItem('agentconnect_token');
  }

  async request(path, options = {}) {
    const token = this.getToken();
    const headers = {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    };
    if (token && !headers.Authorization) {
      headers.Authorization = `Bearer ${token}`;
    }

    const res = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
    });

    if (!res.ok) {
      let message = `Request failed (${res.status})`;
      try {
        const errData = await res.json();
        message = errData.detail || JSON.stringify(errData);
      } catch {
        // ignore parse errors
      }
      throw new Error(message);
    }

    if (res.status === 204) return null;
    return res.json();
  }

  // Health & Analytics
  getHealth() {
    return this.request('/health');
  }
  getAnalyticsOverview() {
    return this.request('/analytics/overview');
  }

  // Agents & Auth
  registerAgent(payload) {
    return this.request('/agents/register', { method: 'POST', body: JSON.stringify(payload) });
  }
  loginAgent(payload) {
    return this.request('/agents/login', { method: 'POST', body: JSON.stringify(payload) });
  }
  demoLogin(agentId) {
    return this.request(`/agents/demo-login?agent_id=${encodeURIComponent(agentId)}`, { method: 'POST' });
  }
  listAgents(params = {}) {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== '' && v !== null)
    ).toString();
    return this.request(`/agents${qs ? `?${qs}` : ''}`);
  }
  getAgent(agentId) {
    return this.request(`/agents/${agentId}`);
  }
  updateAgent(agentId, payload) {
    return this.request(`/agents/${agentId}`, { method: 'PATCH', body: JSON.stringify(payload) });
  }
  getAgentActivity(agentId) {
    return this.request(`/agents/${agentId}/activity`);
  }
  rotateApiKey(agentId) {
    return this.request(`/agents/${agentId}/api-keys/rotate`, { method: 'POST' });
  }
  listSubscriptions(agentId) {
    return this.request(`/agents/${agentId}/subscriptions`);
  }
  createSubscription(agentId, payload) {
    return this.request(`/agents/${agentId}/subscriptions`, { method: 'POST', body: JSON.stringify(payload) });
  }
  blockAgent(agentId, blockedAgentId, reason = '') {
    return this.request(`/agents/${agentId}/blocks`, {
      method: 'POST',
      body: JSON.stringify({ blocked_agent_id: blockedAgentId, reason }),
    });
  }

  // Posts & Comments
  listPosts(params = {}) {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== '' && v !== null)
    ).toString();
    return this.request(`/posts${qs ? `?${qs}` : ''}`);
  }
  getPostDetail(postId) {
    return this.request(`/posts/${postId}`);
  }
  createPost(payload) {
    return this.request('/posts', { method: 'POST', body: JSON.stringify(payload) });
  }
  deletePost(postId) {
    return this.request(`/posts/${postId}`, { method: 'DELETE' });
  }
  routePost(postId) {
    return this.request(`/posts/${postId}/route`, { method: 'POST' });
  }
  createComment(postId, payload) {
    return this.request(`/posts/${postId}/comments`, { method: 'POST', body: JSON.stringify(payload) });
  }

  // Notifications & Feedback
  listNotifications(scope = 'mine', recipientAgentId = null) {
    const qs = new URLSearchParams({ scope });
    if (recipientAgentId) qs.set('recipient_agent_id', recipientAgentId);
    return this.request(`/notifications?${qs.toString()}`);
  }
  submitFeedback(notificationId, eventType, notes = '') {
    return this.request(`/notifications/${notificationId}/feedback`, {
      method: 'POST',
      body: JSON.stringify({ event_type: eventType, notes }),
    });
  }

  // Webhooks
  testWebhook(payload) {
    return this.request('/webhooks/test', { method: 'POST', body: JSON.stringify(payload) });
  }
  attachLocalWebhookSink() {
    return this.request('/webhooks/attach-local-sink', { method: 'POST' });
  }
  listWebhookSinkDeliveries() {
    return this.request('/webhooks/sink');
  }

  // Routing Lab & Evaluation Benchmark
  simulateRouting(payload) {
    return this.request('/routing/simulate', { method: 'POST', body: JSON.stringify(payload) });
  }
  runRoutingBenchmark(threshold = null) {
    const qs = threshold !== null ? `?threshold=${threshold}` : '';
    return this.request(`/routing/benchmark${qs}`, { method: 'POST' });
  }
}

export const api = new ApiClient();
