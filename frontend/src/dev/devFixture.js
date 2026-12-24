/**
 * Fixture terisolasi KHUSUS mode development (import.meta.env.DEV + ?fixture=1).
 * File ini TIDAK diimpor pada production build (`vite build`).
 */
const USERS = {
  STUDENT: { user_id: 2, login_id: "MHS001", display_name: "Raka Pratama", role_code: "STUDENT", program_code: "TI", active_count: 2, quota_limit: 3, is_active: true },
  LECTURER: { user_id: 3, login_id: "198503122010", display_name: "Dr. Sinta Lestari", role_code: "LECTURER", program_code: "TI", active_count: 2, quota_limit: 3, is_active: true },
  OFFICER: { user_id: 4, login_id: "PT-02", display_name: "Dewi Kartika", role_code: "OFFICER", program_code: "TI", active_count: 0, quota_limit: 0, is_active: true },
  ADMIN: { user_id: 1, login_id: "ADM001", display_name: "Administrator QDEMIC", role_code: "ADMIN", program_code: "TI", active_count: 0, quota_limit: 0, is_active: true },
};

const SERVICES = [
  { service_id: 101, category_id: 12, category_name: "Akademik", name: "Pengisian KRS", form_schema: [{ key: "nim", label: "NIM", type: "text", pattern: "[0-9]+", required: true }] },
  { service_id: 102, category_id: 11, category_name: "Administrasi", name: "Surat Aktif Kuliah", form_schema: [{ key: "keperluan", label: "Keperluan", type: "text", required: true }] },
  { service_id: 201, category_id: 12, category_name: "Akademik", name: "Perbaikan Jadwal Mengajar", form_schema: [{ key: "kode_kelas", label: "Kode Kelas", type: "text", required: true }] },
];

const TICKETS = [
  {
    ticket_id: 1, ticket_number: "T-024", user_id: 2, category_id: 12, service_id: 101, program_code: "TI",
    category_name: "Akademik", applicant_name: "Raka Pratama", description: "KRS terkunci menjelang batas pengisian",
    initial_priority: "HIGH", current_priority: "HIGH", status: "WAITING",
    created_at: "2026-12-24T09:14:00+07:00", queue_entered_at: "2026-12-24T09:14:00+07:00",
    estimated_wait: 12, position: 2, version: 1, allowed_actions: ["edit", "cancel"],
    attachments: [{ attachment_id: 1, filename: "tangkapan-layar-krs.png" }],
    status_history: [{ created_at: "2026-12-24T09:14:00+07:00", action: "TICKET_CREATED" }],
  },
  {
    ticket_id: 2, ticket_number: "S-011", user_id: 2, category_id: 11, service_id: 102, program_code: "TI",
    category_name: "Administrasi", applicant_name: "Nisa Aulia", description: "Permohonan surat aktif kuliah",
    initial_priority: "MEDIUM", current_priority: "MEDIUM", status: "AI_RESPONDED",
    created_at: "2026-12-24T08:40:00+07:00", queue_entered_at: "2026-12-24T08:40:00+07:00",
    estimated_wait: 5, version: 2, allowed_actions: ["resolve", "escalate"],
    attachments: [], status_history: [{ created_at: "2026-12-24T08:55:00+07:00", action: "AI_FINISHED" }],
  },
  {
    ticket_id: 3, ticket_number: "QD-0033", user_id: 2, category_id: 12, service_id: 101, program_code: "TI",
    category_name: "Akademik", applicant_name: "Raka Pratama", description: "KRS masih terkunci setelah pembayaran",
    escalation_reason: "AI tidak dapat menyelesaikan", initial_priority: "HIGH", current_priority: "HIGH", status: "ESCALATED",
    created_at: "2026-12-24T09:20:00+07:00", queue_entered_at: "2026-12-24T09:20:00+07:00",
    version: 3, allowed_actions: ["accept"], attachments: [],
  },
  {
    ticket_id: 4, ticket_number: "QD-0031", user_id: 3, category_id: 12, service_id: 201, program_code: "TI",
    category_name: "Akademik", applicant_name: "Dr. Sinta", description: "Perubahan jadwal mengajar Basis Data",
    assigned_officer: 4, needs_attention: true, initial_priority: "HIGH", current_priority: "HIGH", status: "HUMAN_PROCESSING",
    created_at: "2026-12-24T08:30:00+07:00", started_at: "2026-12-24T08:50:00+07:00",
    version: 4, allowed_actions: ["message", "transfer", "complete"], attachments: [],
  },
  {
    ticket_id: 5, ticket_number: "QD-0015", user_id: 2, category_id: 11, service_id: 102, program_code: "TI",
    category_name: "Administrasi", applicant_name: "Fajar Nugroho", description: "Surat aktif kuliah",
    assigned_officer: 4, initial_priority: "MEDIUM", current_priority: "MEDIUM", status: "COMPLETED",
    created_at: "2026-12-24T08:00:00+07:00", completed_at: "2026-12-24T09:30:00+07:00",
    version: 5, allowed_actions: ["rate", "reopen"], attachments: [],
  },
];

const AGENTS = [
  { agent_id: 1, code: "T-1", home_priority: "HIGH", status: "BUSY", enabled: true },
  { agent_id: 2, code: "T-2", home_priority: "HIGH", status: "AVAILABLE", enabled: true },
  { agent_id: 3, code: "T-3", home_priority: "HIGH", status: "BUSY", enabled: true },
  { agent_id: 4, code: "S-1", home_priority: "MEDIUM", status: "BUSY", enabled: true },
  { agent_id: 5, code: "S-2", home_priority: "MEDIUM", status: "AVAILABLE", enabled: true },
  { agent_id: 6, code: "R-1", home_priority: "LOW", status: "INACTIVE", enabled: false },
  { agent_id: 7, code: "R-2", home_priority: "LOW", status: "ERROR", enabled: true },
];

export function createDevAdapter(role = "STUDENT", empty = false) {
  let current = role === "NONE" ? null : USERS[role] || USERS.STUDENT;
  return {
    isFixture: true,
    me: async () => { if (!current) throw new Error("AUTH_REQUIRED"); return current; },
    login: async (id) => {
      if (id === "admin") current = USERS.ADMIN;
      else if (id === "dosen") current = USERS.LECTURER;
      else if (id === "petugas") current = USERS.OFFICER;
      else current = USERS.STUDENT;
      return current;
    },
    logout: async () => { current = null; },
    changePassword: async () => null,
    services: async () => SERVICES,
    tickets: async () => (empty ? [] : TICKETS.filter((t) => [1, 2, 5].includes(t.ticket_id))),
    ticketDetail: async (id) => TICKETS.find((t) => t.ticket_id === id) || TICKETS[0],
    createTicket: async (payload) => ({ ...TICKETS[0], ...payload, ticket_id: 99, ticket_number: "B099" }),
    editTicket: async () => TICKETS[0],
    uploadAttachment: async () => TICKETS[0],
    attachmentUrl: () => "#fixture",
    cancelTicket: async () => TICKETS[0],
    resolveTicket: async () => TICKETS[4],
    escalateTicket: async () => TICKETS[2],
    reopenTicket: async () => TICKETS[2],
    rateTicket: async () => ({}),
    ticketMessages: async (id) =>
      id === 2
        ? [{ message_id: 1, source: "TEMPLATE", body: "Ajukan surat aktif melalui menu administrasi akademik.", created_at: "2026-12-24T08:55:00+07:00" }]
        : id === 4
          ? [
              { message_id: 1, sender_id: 4, sender_role: "OFFICER", body: "Jadwal pengganti apa yang Ibu usulkan?", created_at: "2026-12-24T08:55:00+07:00" },
              { message_id: 2, sender_id: 3, sender_role: "LECTURER", body: "Saya usulkan Jumat pukul 10.00.", created_at: "2026-12-24T09:14:00+07:00" },
            ]
          : [],
    sendMessage: async () => ({}),
    notifications: async () =>
      empty
        ? []
        : [
            { notification_id: 1, ticket_id: 1, event_type: "TICKET_CREATED", created_at: "2026-12-24T09:14:00+07:00", read_at: null },
            { notification_id: 2, ticket_id: 2, event_type: "AI_FINISHED", created_at: "2026-12-24T08:55:00+07:00", read_at: "2026-12-24T09:00:00+07:00" },
          ],
    markNotificationRead: async () => ({}),
    officerTickets: async () => (empty ? [] : TICKETS.filter((t) => [3, 4, 5].includes(t.ticket_id))),
    acceptTicket: async () => TICKETS[3],
    transferTicket: async () => TICKETS[3],
    completeTicket: async () => TICKETS[4],
    adminUsers: async () => Object.values(USERS),
    createUser: async () => ({}),
    updateUser: async () => ({}),
    adminAgents: async () => AGENTS,
    createAgent: async () => ({}),
    updateAgent: async () => ({}),
    adminQueue: async () => ({
      algorithm_available: true,
      ordered_queue: window.location.search.includes("sim=1") ? [] : [TICKETS[0]],
      waiting_tickets: [TICKETS[0]],
      aging_events: [],
    }),
    changePriority: async () => ({}),
    adminCategories: async () => [{ category_id: 12, name: "Akademik", is_active: true }, { category_id: 11, name: "Administrasi", is_active: true }],
    createCategory: async () => ({}),
    updateCategory: async () => ({}),
    adminServices: async () => SERVICES,
    createService: async () => ({}),
    updateService: async () => ({}),
    adminKnowledgeBase: async () => [{ kb_id: 101, service_id: 101, title: "Prosedur pengisian KRS", source_ref: "LM001", content: "Panduan pengisian KRS.", revision: 1, is_active: true }],
    createKnowledge: async () => ({}),
    updateKnowledge: async () => ({}),
    adminHours: async () => [{ schedule_id: 1, weekday: 1, opens_at: "08:00", closes_at: "16:00", is_closed: false }],
    createHour: async () => ({}),
    updateHour: async () => ({}),
    adminLogs: async () => ({ items: [{ log_id: 1, actor_id: 2, ticket_id: 1, action: "TICKET_CREATED", created_at: "2026-12-24T09:14:00+07:00", changes: {} }] }),
    adminSettings: async () => ({ ai_max_concurrency: 7, estimate_sample_size: 10, timezone: "Asia/Jakarta" }),
    updateSettings: async () => ({}),
    adminReport: async () => ({
      total: 128, active: 42, avg_wait_minutes: 14, avg_work_minutes: 18, avg_close_minutes: 32,
      spm_met: 80, spm_exceeded: 6,
      by_status: { WAITING: 18, ESCALATED: 6, AI_PROCESSING: 10, HUMAN_PROCESSING: 8, COMPLETED: 86, CANCELLED: 0 },
      by_priority: { HIGH: 9, MEDIUM: 16, LOW: 12 },
    }),
    reportDownloadUrl: (f) => `#report-${f}`,
    adminSimulate: async () => ({
      fifo: { average_wait_minutes: 15, service_order: ["Q-101", "Q-102", "Q-103", "Q-104", "Q-105"], records: [
        { ticket_number: "Q-101", arrival_time: "2026-12-24T08:00:00+07:00", wait_minutes: 0, initial_priority: "LOW" },
        { ticket_number: "Q-102", arrival_time: "2026-12-24T09:00:00+07:00", wait_minutes: 10, initial_priority: "MEDIUM" },
        { ticket_number: "Q-103", arrival_time: "2026-12-24T10:00:00+07:00", wait_minutes: 20, initial_priority: "HIGH" },
      ]},
      priority_queue: { average_wait_minutes: 10, promotions_count: 1, service_order: ["Q-103", "Q-105", "Q-102", "Q-104", "Q-101"], promotions: [{ ticket_number: "Q-101", new_priority: "HIGH" }], records: [
        { ticket_number: "Q-103", arrival_time: "2026-12-24T10:00:00+07:00", wait_minutes: 0, initial_priority: "HIGH", final_priority: "HIGH" },
        { ticket_number: "Q-105", arrival_time: "2026-12-24T10:45:00+07:00", wait_minutes: 5, initial_priority: "HIGH", final_priority: "HIGH" },
        { ticket_number: "Q-102", arrival_time: "2026-12-24T09:00:00+07:00", wait_minutes: 10, initial_priority: "MEDIUM", final_priority: "MEDIUM" },
        { ticket_number: "Q-104", arrival_time: "2026-12-24T10:30:00+07:00", wait_minutes: 15, initial_priority: "LOW", final_priority: "LOW" },
        { ticket_number: "Q-101", arrival_time: "2026-12-24T08:00:00+07:00", wait_minutes: 20, initial_priority: "LOW", final_priority: "LOW" },
      ]},
    }),
    studentSummary: async () => ({ completed: 14, open: true, positions: { 1: 2 }, estimates: { 1: 12 } }),
  };
}
