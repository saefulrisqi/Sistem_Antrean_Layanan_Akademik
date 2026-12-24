export const STATUS_LABELS = {
  WAITING: "Menunggu",
  AI_PROCESSING: "Diproses AI",
  AI_RESPONDED: "Dijawab AI",
  ESCALATED: "Dieskalasi",
  HUMAN_PROCESSING: "Ditangani Petugas",
  COMPLETED: "Selesai",
  CANCELLED: "Dibatalkan",
};

export const PRIORITY_LABELS = {
  HIGH: "Tinggi",
  MEDIUM: "Sedang",
  LOW: "Rendah",
};

export const PRIORITY_WEIGHT = {
  LOW: 1,
  MEDIUM: 2,
  HIGH: 3,
};

export const ROLE_LABELS = {
  STUDENT: "Mahasiswa",
  LECTURER: "Dosen",
  OFFICER: "Petugas",
  ADMIN: "Administrator",
};

export const EVENT_LABELS = {
  TICKET_CREATED: "Tiket dibuat",
  TICKET_EDITED: "Pengajuan diperbarui",
  TICKET_CANCELLED: "Tiket dibatalkan",
  AI_CLAIMED: "Diproses AI",
  AI_FINISHED: "AI menjawab",
  AI_ESCALATED: "Dieskalasi ke petugas",
  TICKET_ESCALATED: "Dieskalasi ke petugas",
  OFFICER_ASSIGNED: "Petugas ditawarkan",
  OFFICER_ACCEPTED: "Diambil petugas",
  TICKET_TRANSFERRED: "Tiket dialihkan",
  OFFICER_RELEASED: "Petugas dilepas",
  TICKET_RESOLVED: "Masalah diselesaikan pemohon",
  TICKET_COMPLETED: "Tiket selesai",
  TICKET_REOPENED: "Tiket dibuka kembali",
  PRIORITY_PROMOTED: "Prioritas meningkat (aging)",
  PRIORITY_CHANGED: "Prioritas diubah admin",
  MESSAGE_RECEIVED: "Pesan baru",
  ASSIGNMENT_OFFERED: "Tawaran tugas baru",
};

export const DAYS_ID = ["", "Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"];

export function statusTone(status) {
  if (status === "COMPLETED") return "green";
  if (status === "CANCELLED") return "red";
  if (status === "WAITING") return "amber";
  return "blue";
}

export function priorityTone(priority) {
  if (priority === "HIGH") return "red";
  if (priority === "MEDIUM") return "amber";
  return "green";
}

export function agentTone(status) {
  if (status === "AVAILABLE") return "green";
  if (status === "BUSY") return "amber";
  if (status === "ERROR") return "red";
  return "gray";
}

export function formatWib(value, opts = {}) {
  if (!value) return "-";
  try {
    return (
      new Date(value).toLocaleString("id-ID", {
        timeZone: "Asia/Jakarta",
        dateStyle: opts.dateStyle ?? "medium",
        timeStyle: opts.timeStyle ?? "short",
      }) + " WIB"
    );
  } catch {
    return String(value);
  }
}

export function formatTimeWib(value) {
  if (!value) return "-";
  try {
    return new Date(value).toLocaleTimeString("id-ID", {
      timeZone: "Asia/Jakarta",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return String(value);
  }
}

export function eventLabel(code) {
  return EVENT_LABELS[code] || STATUS_LABELS[code] || String(code || "").replaceAll("_", " ");
}

export function roleHomeRoute(role) {
  if (role === "ADMIN") return "admin-dashboard";
  if (role === "OFFICER") return "petugas-dashboard";
  return "dashboard";
}

export function parseHash(raw) {
  const clean = (raw || "").replace(/^#/, "").trim();
  const [route, param] = clean.split("/");
  return {
    raw: clean,
    route: route || "",
    id: param && /^\d+$/.test(param) ? Number(param) : null,
  };
}

export function initials(name) {
  const parts = String(name || "U").trim().split(/\s+/).filter(Boolean);
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
  return parts[0].slice(0, 2).toUpperCase();
}
