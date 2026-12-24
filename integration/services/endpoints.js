import {api, fetchAll} from "./api"

export const authService = {
  me: () => api("/me"),
  login: (login_id, password) => api("/session", "POST", {login_id, password}),
  logout: () => api("/session", "DELETE"),
  changePassword: (old_password, new_password) => api("/me/password", "PATCH", {old_password, new_password}),
}

export const studentService = {
  summary: () => api("/student/summary"),
  services: () => fetchAll("/services"),
  tickets: (scope = "active") => fetchAll(`/tickets?scope=${scope}`),
  ticketDetail: (id) => api(`/tickets/${id}`),
  ticketMessages: (id) => fetchAll(`/tickets/${id}/messages`),
  createTicket: (payload, files = []) => {
    const form = new FormData()
    form.append("payload", JSON.stringify(payload))
    for (const file of files) {
      if (file?.name) form.append("file", file)
    }
    return api("/tickets", "POST", form)
  },
  cancelTicket: (id, version, reason = "") =>
    api(`/tickets/${id}/cancel`, "POST", reason ? {version, reason} : {version}),
  notifications: (unreadOnly = false) =>
    fetchAll(unreadOnly ? "/notifications?unread_only=true" : "/notifications"),
  markNotificationRead: (id) => api(`/notifications/${id}`, "PATCH", {read: true}),
}

export const adminService = {
  report: (from = "", to = "") => {
    const p = new URLSearchParams({format: "json"})
    if (from) p.set("from", from)
    if (to) p.set("to", to)
    return api(`/admin/reports?${p.toString()}`)
  },
  reportDownloadUrl: (format, from = "", to = "") => {
    const p = new URLSearchParams({format})
    if (from) p.set("from", from)
    if (to) p.set("to", to)
    return `/api/v1/admin/reports?${p.toString()}`
  },
  users: () => fetchAll("/admin/users"),
  createUser: (payload) => api("/admin/users", "POST", payload),
  updateUser: (id, payload) => api(`/admin/users/${id}`, "PATCH", payload),
  agents: () => fetchAll("/admin/agents"),
  createAgent: (payload) => api("/admin/agents", "POST", payload),
  updateAgent: (id, payload) => api(`/admin/agents/${id}`, "PATCH", payload),
  queue: () => api("/admin/queue"),
  changePriority: (ticketId, payload) => api(`/tickets/${ticketId}/priority`, "POST", payload),
  categories: () => fetchAll("/admin/categories"),
  createCategory: (payload) => api("/admin/categories", "POST", payload),
  updateCategory: (id, payload) => api(`/admin/categories/${id}`, "PATCH", payload),
  services: () => fetchAll("/admin/services"),
  updateService: (id, payload) => api(`/admin/services/${id}`, "PATCH", payload),
  knowledgeBase: () => fetchAll("/admin/knowledge-base"),
  createKnowledge: (payload) => api("/admin/knowledge-base", "POST", payload),
  updateKnowledge: (id, payload) => api(`/admin/knowledge-base/${id}`, "PATCH", payload),
  hours: () => fetchAll("/admin/operational-hours"),
  createHour: (payload) => api("/admin/operational-hours", "POST", payload),
  updateHour: (id, payload) => api(`/admin/operational-hours/${id}`, "PATCH", payload),
  logs: () => api("/admin/logs?per_page=100"),
  settings: () => api("/admin/settings"),
  updateSettings: (payload) => api("/admin/settings", "PATCH", payload),
  simulate: (payload = {max_concurrency: 3, enable_aging: true}) =>
    api("/admin/simulations", "POST", payload),
}

export const officerService = {
  tickets: (scope = "all") => fetchAll(`/officer/tickets?scope=${scope}`),
  accept: (id, version) => api(`/tickets/${id}/accept`, "POST", {version}),
  transfer: (id, version, officer_id, reason) =>
    api(`/tickets/${id}/transfer`, "POST", {version, officer_id, reason}),
  complete: (id, version, summary) => api(`/tickets/${id}/complete`, "POST", {version, summary}),
  sendMessage: (id, body) => api(`/tickets/${id}/messages`, "POST", {body}),
}
