import {eventLabel, formatWib, PRIORITY_LABELS, priorityBadgeClass, STATUS_LABELS, statusBadgeClass} from "./format"

export function mapServiceGroups(services = []) {
  const groups = {}
  for (const s of services) {
    const cat = s.category_name || `Kategori #${s.category_id}`
    if (!groups[cat]) groups[cat] = []
    groups[cat].push(s)
  }
  return groups
}

export function buildTicketPayload(service, formElement) {
  const data = new FormData(formElement)
  const formData = Object.create(null)
  const schema = service?.form_schema || []
  for (const field of schema) {
    if (field.type === "file") continue
    const raw = data.get(field.key)
    if (raw === null || raw === "") continue
    if (field.type === "integer" || field.type === "number") {
      formData[field.key] = Number(raw)
    } else if (field.type === "boolean" || field.type === "checkbox") {
      formData[field.key] = raw === "true"
    } else {
      formData[field.key] = raw
    }
  }
  const judul = String(data.get("judul") || "").trim()
  const rawDesc = String(data.get("description") || "").trim()
  const description = judul ? (rawDesc ? `${judul}\n${rawDesc}` : judul) : rawDesc
  const files = data.getAll("file").filter((f) => f && f.name)
  return {
    payload: {service_id: service.service_id, description, form_data: formData},
    files,
  }
}

export function enrichTicket(ticket, services = [], summary = null) {
  if (!ticket) return null
  const svc = services.find((s) => s.service_id === ticket.service_id)
  const key = String(ticket.ticket_id)
  const position = summary?.positions?.[key] ?? null
  const estimatedWait = ticket.estimated_wait ?? summary?.estimates?.[key] ?? null
  return {
    ...ticket,
    serviceName: svc?.name || `Layanan #${ticket.service_id}`,
    categoryName: svc?.category_name || `Kategori #${ticket.category_id}`,
    statusLabel: STATUS_LABELS[ticket.status] || ticket.status,
    statusTone: statusBadgeClass(ticket.status),
    priorityLabel: PRIORITY_LABELS[ticket.current_priority] || ticket.current_priority,
    priorityTone: priorityBadgeClass(ticket.current_priority),
    initialPriorityLabel: PRIORITY_LABELS[ticket.initial_priority] || ticket.initial_priority,
    createdLabel: formatWib(ticket.created_at),
    position,
    estimatedWait,
    canCancel: Array.isArray(ticket.allowed_actions) && ticket.allowed_actions.includes("cancel"),
    handlerLabel: ticket.assigned_agent
      ? `agen AI #${ticket.assigned_agent}`
      : ticket.assigned_officer
        ? `petugas #${ticket.assigned_officer}`
        : ticket.status === "WAITING"
          ? "menunggu agen AI"
          : ticket.status === "ESCALATED"
            ? "menunggu petugas"
            : "-",
    attachmentLabel: ticket.attachments?.length
      ? `${ticket.attachments.length} berkas terlampir`
      : "-",
    steps: buildSteps(ticket.status),
  }
}

function buildSteps(status) {
  if (status === "CANCELLED") {
    return ["✓ Pengajuan diterima", "● Dibatalkan pemohon"]
  }
  const doneAi = ["AI_RESPONDED", "ESCALATED", "HUMAN_PROCESSING", "COMPLETED"].includes(status)
  const doneMid = ["ESCALATED", "HUMAN_PROCESSING", "COMPLETED"].includes(status)
  return [
    "✓ Pengajuan diterima",
    `${status === "WAITING" ? "●" : "✓"} Menunggu agen AI`,
    `${status === "AI_PROCESSING" ? "●" : doneAi ? "✓" : "○"} Diproses AI`,
    `${status === "AI_RESPONDED" ? "●" : doneMid ? "✓" : "○"} ${STATUS_LABELS[status] === "Menunggu petugas" || STATUS_LABELS[status] === "Ditangani petugas" ? STATUS_LABELS[status] : "Jawaban / tindak lanjut"}`,
    `${status === "COMPLETED" ? "✓" : "○"} Selesai`,
  ]
}

export function mapNotifications(items = []) {
  return items.map((n) => ({
    ...n,
    judul: eventLabel(n.event_type),
    isi: `Tiket #${n.ticket_id}`,
    waktu: formatWib(n.created_at),
    status: n.read_at ? "Dibaca" : "Baru",
    warna: n.read_at ? "hijau" : "kuning",
  }))
}
