/**
 * Adapter HTTP default mengikuti 51 rute resmi di bendase/docs/backend/RUTE.md.
 * Dapat diganti/diinjeksi oleh Codex lewat <App adapter={...} />.
 */
let csrfToken = null;

async function request(path, method = "GET", data) {
  const options = {
    method,
    credentials: "same-origin",
    cache: "no-store",
    headers: {},
  };
  if (method !== "GET") {
    if (!csrfToken) {
      const tokenRes = await request("/csrf");
      csrfToken = tokenRes.csrf_token;
    }
    options.headers["X-CSRF-Token"] = csrfToken;
    if (data instanceof FormData) {
      options.body = data;
    } else if (data !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(data);
    }
  }
  const res = await fetch(`/api/v1${path}`, options);
  if (res.status === 204) {
    if (path === "/session" || path === "/me/password") csrfToken = null;
    return null;
  }
  const body = await res.json().catch(() => null);
  if (!res.ok || body === null) {
    const code = body?.error?.code;
    if (code === "CSRF_INVALID" || code === "AUTH_REQUIRED") csrfToken = null;
    const err = new Error(body?.error?.message || "Server tidak merespons dengan benar.");
    err.code = code || `HTTP_${res.status}`;
    err.status = res.status;
    throw err;
  }
  if (path === "/session") csrfToken = null;
  return body;
}

async function fetchAll(path) {
  const items = [];
  for (let page = 1; ; page += 1) {
    const sep = path.includes("?") ? "&" : "?";
    const result = await request(`${path}${sep}per_page=100&page=${page}`);
    items.push(...(result.items || []));
    if (!result.items?.length || items.length >= (result.total ?? items.length)) return items;
  }
}

export const apiAdapter = {
  isFixture: false,
  // Auth
  me: () => request("/me"),
  login: (login_id, password) => request("/session", "POST", { login_id, password }),
  logout: () => request("/session", "DELETE"),
  changePassword: (old_password, new_password) =>
    request("/me/password", "PATCH", { old_password, new_password }),
  // Services & Applicant
  services: () => fetchAll("/services"),
  tickets: (scope = "all") => fetchAll(`/tickets?scope=${encodeURIComponent(scope)}`),
  ticketDetail: (id) => request(`/tickets/${id}`),
  createTicket: (payload, files = []) => {
    if (files.length) {
      const form = new FormData();
      form.append("payload", JSON.stringify(payload));
      files.forEach((f) => form.append("file", f));
      return request("/tickets", "POST", form);
    }
    return request("/tickets", "POST", payload);
  },
  editTicket: (id, payload) => request(`/tickets/${id}`, "PATCH", payload),
  uploadAttachment: (id, version, file) => {
    const form = new FormData();
    form.append("version", String(version));
    form.append("file", file);
    return request(`/tickets/${id}/attachments`, "POST", form);
  },
  attachmentUrl: (attachmentId) => `/api/v1/attachments/${attachmentId}`,
  cancelTicket: (id, version, reason = "") =>
    request(`/tickets/${id}/cancel`, "POST", reason ? { version, reason } : { version }),
  resolveTicket: (id, version) => request(`/tickets/${id}/resolve`, "POST", { version }),
  escalateTicket: (id, version, reason = "") =>
    request(`/tickets/${id}/escalate`, "POST", reason ? { version, reason } : { version }),
  reopenTicket: (id, version, reason) =>
    request(`/tickets/${id}/reopen`, "POST", { version, reason }),
  rateTicket: (id, score, comment = "") =>
    request(`/tickets/${id}/rating`, "PUT", { score, comment }),
  ticketMessages: (id) => fetchAll(`/tickets/${id}/messages`),
  sendMessage: (id, body) => request(`/tickets/${id}/messages`, "POST", { body }),
  // Notifications
  notifications: (unreadOnly = false) =>
    fetchAll(unreadOnly ? "/notifications?unread_only=true" : "/notifications"),
  markNotificationRead: (id) => request(`/notifications/${id}`, "PATCH", { read: true }),
  // Officer
  officerTickets: (scope = "all") => fetchAll(`/officer/tickets?scope=${encodeURIComponent(scope)}`),
  acceptTicket: (id, version) => request(`/tickets/${id}/accept`, "POST", { version }),
  transferTicket: (id, version, officer_id, reason) =>
    request(`/tickets/${id}/transfer`, "POST", { version, officer_id, reason }),
  completeTicket: (id, version, summary) =>
    request(`/tickets/${id}/complete`, "POST", { version, summary }),
  // Admin
  adminUsers: () => fetchAll("/admin/users"),
  createUser: (payload) => request("/admin/users", "POST", payload),
  updateUser: (id, payload) => request(`/admin/users/${id}`, "PATCH", payload),
  adminAgents: () => fetchAll("/admin/agents"),
  createAgent: (payload) => request("/admin/agents", "POST", payload),
  updateAgent: (id, payload) => request(`/admin/agents/${id}`, "PATCH", payload),
  adminQueue: () => request("/admin/queue"),
  changePriority: (ticketId, payload) => request(`/tickets/${ticketId}/priority`, "POST", payload),
  adminCategories: () => fetchAll("/admin/categories"),
  createCategory: (payload) => request("/admin/categories", "POST", payload),
  updateCategory: (id, payload) => request(`/admin/categories/${id}`, "PATCH", payload),
  adminServices: () => fetchAll("/admin/services"),
  createService: (payload) => request("/admin/services", "POST", payload),
  updateService: (id, payload) => request(`/admin/services/${id}`, "PATCH", payload),
  adminKnowledgeBase: () => fetchAll("/admin/knowledge-base"),
  createKnowledge: (payload) => request("/admin/knowledge-base", "POST", payload),
  updateKnowledge: (id, payload) => request(`/admin/knowledge-base/${id}`, "PATCH", payload),
  adminHours: () => fetchAll("/admin/operational-hours"),
  createHour: (payload) => request("/admin/operational-hours", "POST", payload),
  updateHour: (id, payload) => request(`/admin/operational-hours/${id}`, "PATCH", payload),
  adminLogs: (params = {}) => {
    const q = new URLSearchParams({ per_page: "100", page: String(params.page || 1) });
    if (params.ticket_id) q.set("ticket_id", String(params.ticket_id));
    if (params.actor_id) q.set("actor_id", String(params.actor_id));
    if (params.from) q.set("from", params.from);
    if (params.to) q.set("to", params.to);
    return request(`/admin/logs?${q.toString()}`);
  },
  adminSettings: () => request("/admin/settings"),
  updateSettings: (payload) => request("/admin/settings", "PATCH", payload),
  adminReport: (from = "", to = "") => {
    const q = new URLSearchParams({ format: "json" });
    if (from) q.set("from", from);
    if (to) q.set("to", to);
    return request(`/admin/reports?${q.toString()}`);
  },
  reportDownloadUrl: (format, from = "", to = "") => {
    const q = new URLSearchParams({ format });
    if (from) q.set("from", from);
    if (to) q.set("to", to);
    return `/api/v1/admin/reports?${q.toString()}`;
  },
  adminSimulate: (payload = { max_concurrency: 3, enable_aging: true }) =>
    request("/admin/simulations", "POST", payload),
  // Opsional (bila backend menyediakan)
  studentSummary: () => request("/student/summary").catch(() => null),
};
