export const STATUS_LABELS = {
  WAITING: "Menunggu",
  AI_PROCESSING: "Diproses AI",
  AI_RESPONDED: "Jawaban AI tersedia",
  ESCALATED: "Menunggu petugas",
  HUMAN_PROCESSING: "Ditangani petugas",
  COMPLETED: "Selesai",
  CANCELLED: "Dibatalkan",
}

export const PRIORITY_LABELS = {
  HIGH: "Prioritas Tinggi",
  MEDIUM: "Prioritas Sedang",
  LOW: "Prioritas Rendah",
}

export const PRIORITY_RANK = {HIGH: 1, MEDIUM: 2, LOW: 3}

export const EVENT_LABELS = {
  TICKET_CREATED: "Pengajuan Diterima",
  TICKET_EDITED: "Pengajuan Diperbarui",
  TICKET_CANCELLED: "Tiket Dibatalkan",
  AI_CLAIMED: "AI Mulai Memproses",
  AI_FINISHED: "Jawaban AI Tersedia",
  AI_ESCALATED: "Diteruskan ke Petugas",
  TICKET_ESCALATED: "Diteruskan ke Petugas",
  OFFICER_ASSIGNED: "Petugas Ditunjuk",
  OFFICER_ACCEPTED: "Ditangani Petugas",
  TICKET_TRANSFERRED: "Tiket Dialihkan",
  OFFICER_RELEASED: "Menunggu Pengganti",
  TICKET_RESOLVED: "Masalah Selesai",
  TICKET_COMPLETED: "Tiket Selesai",
  TICKET_REOPENED: "Tiket Dibuka Kembali",
  PRIORITY_PROMOTED: "Prioritas Meningkat",
  PRIORITY_CHANGED: "Prioritas Diubah",
  MESSAGE_RECEIVED: "Pesan Baru",
  ASSIGNMENT_OFFERED: "Penawaran Tugas",
}

export const DAYS_ID = ["", "Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]

export function formatWib(value) {
  if (!value) return "-"
  return new Date(value).toLocaleString("id-ID", {
    timeZone: "Asia/Jakarta",
    dateStyle: "medium",
    timeStyle: "short",
  }) + " WIB"
}

export function statusBadgeClass(status) {
  if (status === "COMPLETED") return "hijau"
  if (status === "CANCELLED") return "merah"
  if (status === "WAITING") return "kuning"
  return "biru"
}

export function priorityBadgeClass(priority) {
  if (priority === "HIGH") return "merah"
  if (priority === "MEDIUM") return "kuning"
  return "biru"
}

export function eventLabel(code) {
  return EVENT_LABELS[code] || STATUS_LABELS[code] || String(code || "").replaceAll("_", " ")
}

export function parseHashRoute(rawHash) {
  const clean = (rawHash || "").replace(/^#/, "")
  if (clean.startsWith("tiket/")) {
    const id = clean.slice(6)
    return {page: "tiket", ticketId: /^\d+$/.test(id) ? Number(id) : null}
  }
  return {page: clean, ticketId: null}
}
