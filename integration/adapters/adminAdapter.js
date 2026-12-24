import {adminService} from "../services/endpoints"
import {DAYS_ID, eventLabel, formatWib, PRIORITY_RANK} from "./format"

const MENU_TITLES = {
  pengguna: "Pengguna",
  petugas: "Petugas",
  agen: "Agen AI",
  antrean: "Antrean",
  kategori: "Kategori",
  knowledge: "Knowledge Base",
  log: "Log Aktivitas",
  operasional: "Operasional",
  prioritas: "Prioritas",
  laporan: "Laporan",
  sistem: "Sistem",
}

export const ADMIN_MENU_ITEMS = [
  ["dashboard", "Dashboard"],
  ...Object.entries(MENU_TITLES),
  ["visualisasi", "Visualisasi Algoritma"],
]

export async function loadAdminTable(id) {
  switch (id) {
    case "pengguna": {
      const users = await adminService.users()
      return {
        judul: "Pengguna",
        kolom: ["Nama", "ID Login", "Prodi", "Role", "Status", "Aksi"],
        formKolomTambah: ["Nama", "ID Login", "Prodi", "Role", "Kata sandi awal"],
        baris: users.map((u) => [
          u.display_name, u.login_id, u.program_code, u.role_code,
          u.is_active ? "Aktif" : "Nonaktif",
          u.is_active ? "Ubah · Nonaktifkan" : "Ubah · Aktifkan",
        ]),
        records: users,
        catatan: ["Kata sandi awal wajib minimal 8 karakter pada penambahan akun baru."],
      }
    }
    case "petugas": {
      const officers = (await adminService.users()).filter((u) => u.role_code === "OFFICER")
      return {
        judul: "Petugas",
        kolom: ["Nama petugas", "ID Login", "Prodi", "Status", "Aksi"],
        formKolomTambah: ["Nama petugas", "ID Login", "Prodi", "Kata sandi awal"],
        baris: officers.map((u) => [
          u.display_name, u.login_id, u.program_code,
          u.is_active ? "Aktif" : "Nonaktif",
          u.is_active ? "Ubah · Nonaktifkan" : "Ubah · Aktifkan",
        ]),
        records: officers,
        catatan: [],
      }
    }
    case "agen": {
      const agents = await adminService.agents()
      return {
        judul: "Agen AI",
        kolom: ["Nama agen", "Spesialisasi", "Status", "Aktif", "Aksi"],
        baris: agents.map((a) => [
          a.code, a.home_priority, a.status, a.enabled ? "Ya" : "Tidak",
          a.enabled ? "Detail · Nonaktifkan" : "Detail · Aktifkan",
        ]),
        records: agents,
        catatan: [],
      }
    }
    case "antrean": {
      const queue = await adminService.queue()
      const items = queue.ordered_queue || []
      return {
        judul: "Antrean",
        kolom: ["Tiket", "Prodi", "Prioritas", "Status", "Estimasi", "Aksi"],
        baris: items.map((t) => [
          t.ticket_number, t.program_code, t.current_priority, t.status,
          t.estimated_wait != null ? `${t.estimated_wait} menit` : "-",
          "Ubah",
        ]),
        records: items,
        catatan: items.length ? [] : ["Tidak ada tiket WAITING saat ini."],
      }
    }
    case "kategori": {
      const [categories, services] = await Promise.all([adminService.categories(), adminService.services()])
      return {
        judul: "Kategori",
        kolom: ["Kategori", "Jenis layanan", "Status", "Aksi"],
        baris: categories.map((c) => {
          const names = services.filter((s) => s.category_id === c.category_id).map((s) => s.name)
          return [
            c.name, names.join(", ") || "-",
            c.is_active ? "Aktif" : "Nonaktif",
            c.is_active ? "Ubah · Nonaktifkan" : "Ubah · Aktifkan",
          ]
        }),
        records: categories,
        catatan: [],
      }
    }
    case "knowledge": {
      const kb = await adminService.knowledgeBase()
      return {
        judul: "Knowledge Base",
        kolom: ["Judul artikel", "Layanan", "Sumber", "Status", "Revisi", "Aksi"],
        baris: kb.map((k) => [
          k.title, `#${k.service_id}`, k.source_ref,
          k.is_active ? "Aktif" : "Nonaktif",
          `v${k.revision}`,
          k.is_active ? "Ubah · Nonaktifkan" : "Aktifkan",
        ]),
        records: kb,
        catatan: ["Setiap perubahan isi KB otomatis membuat revisi baru tanpa menghapus riwayat lama."],
      }
    }
    case "log": {
      const res = await adminService.logs()
      return {
        judul: "Log Aktivitas",
        kolom: ["Tanggal & waktu", "Aktor", "Jenis aktivitas", "Tiket", "Detail"],
        baris: res.items.map((l) => [
          formatWib(l.created_at), l.actor_id ? `#${l.actor_id}` : "Sistem",
          eventLabel(l.action), l.ticket_id ? `#${l.ticket_id}` : "-", "Detail",
        ]),
        records: res.items,
        catatan: [],
      }
    }
    case "operasional": {
      const hours = await adminService.hours()
      return {
        judul: "Operasional",
        kolom: ["Hari / Tanggal", "Nilai", "Status", "Aksi"],
        baris: hours.map((h) => [
          h.weekday ? DAYS_ID[h.weekday] : h.specific_date,
          h.is_closed ? "Tutup / Libur" : `${h.opens_at}-${h.closes_at} WIB`,
          h.is_closed ? "Tutup" : "Buka",
          "Ubah",
        ]),
        records: hours,
        catatan: ["Zona waktu tetap Asia/Jakarta (WIB)."],
      }
    }
    case "prioritas":
      return {
        judul: "Prioritas",
        kolom: ["Prioritas", "Bobot", "Keterangan"],
        baris: [
          ["HIGH", "3", "Prioritas tertinggi"],
          ["MEDIUM", "2", "Prioritas menengah"],
          ["LOW", "1", "Prioritas terendah"],
        ],
        records: [],
        catatan: [
          "Jika prioritas sama, tiket yang masuk lebih awal dilayani dulu (FIFO).",
          "Aging menaikkan prioritas satu tingkat setiap 180 menit operasional.",
        ],
      }
    case "laporan": {
      const rep = await adminService.report()
      return {
        judul: "Laporan",
        kolom: ["Indikator", "Nilai aktual", "Aksi"],
        baris: [
          ["Total tiket", String(rep.total), "PDF · Excel"],
          ["Tiket aktif / selesai", `${rep.active} / ${rep.by_status.COMPLETED}`, "PDF · Excel"],
          ["Rerata tunggu / kerja aktif", `${rep.avg_wait_minutes ?? "-"} / ${rep.avg_work_minutes ?? "-"} mnt`, "PDF · Excel"],
          ["SPM terpenuhi / lewat", `${rep.spm_met} / ${rep.spm_exceeded}`, "PDF · Excel"],
        ],
        records: [],
        catatan: ["Sumber: /api/v1/admin/reports (zona waktu Asia/Jakarta)."],
      }
    }
    case "sistem": {
      const s = await adminService.settings()
      return {
        judul: "Sistem",
        kolom: ["Pengaturan", "Nilai aktual", "Aksi"],
        baris: [
          ["ai_max_concurrency", String(s.ai_max_concurrency), "Ubah"],
          ["estimate_sample_size", String(s.estimate_sample_size), "Ubah"],
          ["timezone", s.timezone, "Detail"],
          ["Batas tiket aktif", "3 per akun (PRD)", "Detail"],
        ],
        records: [
          {key: "ai_max_concurrency", value: s.ai_max_concurrency},
          {key: "estimate_sample_size", value: s.estimate_sample_size},
          {key: "timezone", value: s.timezone},
          {key: "quota_limit", value: 3},
        ],
        catatan: [],
      }
    }
    default:
      return {judul: id, kolom: [], baris: [], records: [], catatan: []}
  }
}

export async function mutateAdminRow(id, jenis, record, values) {
  if (jenis === "PDF" || jenis === "Excel") {
    const fmt = jenis === "PDF" ? "pdf" : "xlsx"
    window.open(adminService.reportDownloadUrl(fmt), "_blank", "noopener")
    return
  }
  if (id === "pengguna" || id === "petugas") {
    if (jenis === "Tambah") {
      const pwIdx = id === "petugas" ? 3 : 4
      const password = String(values[pwIdx] || "").trim()
      if (password.length < 8) {
        throw new Error("Kata sandi awal wajib diisi minimal 8 karakter.")
      }
      await adminService.createUser({
        display_name: values[0].trim(),
        login_id: values[1].trim(),
        program_code: values[2].trim() || "DEMO",
        role_code: id === "petugas" ? "OFFICER" : (values[3]?.trim() || "STUDENT"),
        password,
      })
    } else if (jenis === "Aktifkan" || jenis === "Nonaktifkan") {
      await adminService.updateUser(record.user_id, {is_active: jenis === "Aktifkan"})
    } else if (jenis === "Ubah") {
      await adminService.updateUser(record.user_id, {
        display_name: values[0].trim(),
        program_code: values[2].trim(),
      })
    }
    return
  }
  if (id === "agen") {
    if (jenis === "Aktifkan" || jenis === "Nonaktifkan") {
      await adminService.updateAgent(record.agent_id, {
        status: jenis === "Aktifkan" ? "AVAILABLE" : "INACTIVE",
        enabled: jenis === "Aktifkan",
      })
    }
    return
  }
  if (id === "antrean" && jenis === "Ubah") {
    const nextPriority = values[2].trim().toUpperCase()
    await adminService.changePriority(record.ticket_id, {
      version: record.version,
      current_priority: nextPriority,
      reason: "ADMIN_REQUEST",
    })
    return
  }
  if (id === "kategori") {
    if (jenis === "Tambah") {
      await adminService.createCategory({name: values[0].trim()})
    } else if (jenis === "Aktifkan" || jenis === "Nonaktifkan") {
      await adminService.updateCategory(record.category_id, {is_active: jenis === "Aktifkan"})
    } else if (jenis === "Ubah") {
      await adminService.updateCategory(record.category_id, {name: values[0].trim()})
    }
    return
  }
  if (id === "knowledge") {
    if (jenis === "Tambah") {
      await adminService.createKnowledge({
        title: values[0].trim(),
        service_id: Number(String(values[1] || "").replace("#", "").trim()),
        source_ref: values[2].trim(),
        content: values[0].trim(),
      })
    } else if (jenis === "Aktifkan" || jenis === "Nonaktifkan") {
      await adminService.updateKnowledge(record.kb_id, {is_active: jenis === "Aktifkan"})
    } else if (jenis === "Ubah") {
      await adminService.updateKnowledge(record.kb_id, {title: values[0].trim()})
    }
    return
  }
  if (id === "operasional" && jenis === "Ubah") {
    const val = values[1].trim()
    if (val.toLowerCase().includes("tutup") || val.toLowerCase().includes("libur")) {
      await adminService.updateHour(record.schedule_id, {is_closed: true, opens_at: null, closes_at: null})
    } else {
      const [opens, closes] = val.replace(/\s*WIB/i, "").split("-").map((s) => s.trim())
      await adminService.updateHour(record.schedule_id, {is_closed: false, opens_at: opens, closes_at: closes})
    }
    return
  }
  if (id === "sistem" && jenis === "Ubah") {
    await adminService.updateSettings({[record.key]: Number(values[1])})
  }
}

export function mapVisualisasiStages(queue, sim) {
  const realWaiting = queue?.ordered_queue || []
  const priorityRecords = [...(sim?.priority_queue?.records || [])].sort(
    (a, b) => (PRIORITY_RANK[a.final_priority || a.initial_priority] || 9) - (PRIORITY_RANK[b.final_priority || b.initial_priority] || 9)
  )
  const fifoRecords = sim?.fifo?.records || []

  if (realWaiting.length > 0) {
    return [{
      judul: "Antrean Aktif Database (Binary Min-Heap)",
      tombol: "↺ Muat ulang antrean",
      urutan: realWaiting.map((t) => t.ticket_number).join(" → "),
      items: realWaiting.map((t, idx) => ({
        id: t.ticket_number,
        prio: t.current_priority,
        init: t.initial_priority,
        masuk: formatWib(t.queue_entered_at),
        tunggu: t.estimated_wait != null ? `${t.estimated_wait} mnt` : "-",
        idx,
      })),
    }]
  }

  return [
    {
      judul: "Simulasi Priority Queue (Binary Min-Heap)",
      tombol: "▶ Bandingkan FIFO",
      urutan: (sim?.priority_queue?.service_order || []).join(" → "),
      rerata: `${sim?.priority_queue?.average_wait_minutes ?? "-"} menit`,
      items: priorityRecords.map((r, idx) => ({
        id: r.ticket_number,
        prio: r.final_priority || r.initial_priority,
        init: r.initial_priority,
        masuk: formatWib(r.arrival_time),
        tunggu: `${r.wait_minutes ?? 0} mnt`,
        idx,
      })),
    },
    {
      judul: "Simulasi FIFO (LinkedQueue)",
      tombol: "↺ Kembali ke Priority Queue",
      urutan: (sim?.fifo?.service_order || []).join(" → "),
      rerata: `${sim?.fifo?.average_wait_minutes ?? "-"} menit`,
      items: fifoRecords.map((r, idx) => ({
        id: r.ticket_number,
        prio: r.initial_priority,
        init: r.initial_priority,
        masuk: formatWib(r.arrival_time),
        tunggu: `${r.wait_minutes ?? 0} mnt`,
        idx,
      })),
    },
  ]
}
