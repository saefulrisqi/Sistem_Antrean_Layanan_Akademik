import { useCallback, useEffect, useState } from "react";
import { usePortal } from "../../contracts/PortalContext";
import {
  agentTone,
  DAYS_ID,
  eventLabel,
  formatWib,
  PRIORITY_LABELS,
  priorityTone,
  ROLE_LABELS,
  STATUS_LABELS,
  statusTone,
} from "../../utils/format";
import { Icons } from "../../components/ui/Icons";
import { Badge, ConfirmModal, Drawer, Modal, StatCard, StateNotice } from "../../components/ui/Primitives";
import AppShell from "../../components/navigation/AppShell";
import ProfilePage from "../shared/ProfilePage";
import VisualisasiPage from "./VisualisasiPage";

const MENU = [
  { key: "admin-dashboard", route: "admin-dashboard", label: "Dashboard", icon: Icons.Dashboard },
  { key: "admin-pengguna", route: "admin-pengguna", label: "Pengguna", icon: Icons.Users },
  { key: "admin-petugas", route: "admin-petugas", label: "Petugas", icon: Icons.Staff },
  { key: "admin-agen", route: "admin-agen", label: "Agen AI", icon: Icons.Bot },
  { key: "admin-antrean", route: "admin-antrean", label: "Antrean", icon: Icons.Queue },
  { key: "admin-knowledge", route: "admin-knowledge", label: "Knowledge Base", icon: Icons.Book },
  { key: "admin-laporan", route: "admin-laporan", label: "Laporan", icon: Icons.Chart },
  { key: "admin-log", route: "admin-log", label: "Log Aktivitas", icon: Icons.History },
  { key: "admin-pengaturan", route: "admin-pengaturan", label: "Pengaturan", icon: Icons.Settings },
];

export default function AdminPortal({ route }) {
  const { adapter, navigate, notify } = usePortal();
  const [settingsTab, setSettingsTab] = useState("kategori");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");

  const [report, setReport] = useState(null);
  const [users, setUsers] = useState([]);
  const [agents, setAgents] = useState([]);
  const [queue, setQueue] = useState(null);
  const [categories, setCategories] = useState([]);
  const [services, setServices] = useState([]);
  const [kb, setKb] = useState([]);
  const [logs, setLogs] = useState([]);
  const [hours, setHours] = useState([]);
  const [settings, setSettings] = useState(null);

  const [drawer, setDrawer] = useState(null);
  const [modal, setModal] = useState(null);
  const [busy, setBusy] = useState(false);

  const pageKey =
    route === "admin-visualisasi"
      ? "admin-antrean"
      : MENU.some((m) => m.key === route)
        ? route
        : route === "admin-profil"
          ? "admin-profil"
          : "admin-dashboard";

  const loadCurrent = useCallback(async () => {
    setError("");
    setLoading(true);
    try {
      if (route === "admin-visualisasi" || route === "admin-profil") {
        setLoading(false);
        return;
      }
      if (pageKey === "admin-dashboard") {
        const [r, a, q] = await Promise.all([
          adapter.adminReport(fromDate, toDate),
          adapter.adminAgents(),
          adapter.adminQueue(),
        ]);
        setReport(r);
        setAgents(a);
        setQueue(q);
      } else if (pageKey === "admin-pengguna" || pageKey === "admin-petugas") {
        setUsers(await adapter.adminUsers());
      } else if (pageKey === "admin-agen") {
        setAgents(await adapter.adminAgents());
      } else if (pageKey === "admin-antrean") {
        const [q, svcs] = await Promise.all([adapter.adminQueue(), adapter.adminServices()]);
        setQueue(q);
        setServices(svcs);
      } else if (pageKey === "admin-knowledge") {
        const [k, svcs] = await Promise.all([adapter.adminKnowledgeBase(), adapter.adminServices()]);
        setKb(k);
        setServices(svcs);
      } else if (pageKey === "admin-laporan") {
        setReport(await adapter.adminReport(fromDate, toDate));
      } else if (pageKey === "admin-log") {
        const res = await adapter.adminLogs({ from: fromDate, to: toDate });
        setLogs(res.items || []);
      } else if (pageKey === "admin-pengaturan") {
        const [c, s, h, st] = await Promise.all([
          adapter.adminCategories(),
          adapter.adminServices(),
          adapter.adminHours(),
          adapter.adminSettings(),
        ]);
        setCategories(c);
        setServices(s);
        setHours(h);
        setSettings(st);
      }
    } catch (err) {
      setError(err.message || "Gagal memuat data administrator.");
    } finally {
      setLoading(false);
    }
  }, [adapter, pageKey, route, fromDate, toDate]);

  useEffect(() => {
    loadCurrent();
  }, [loadCurrent]);

  async function runSave(fn, msg) {
    setBusy(true);
    setError("");
    try {
      await fn();
      setModal(null);
      setDrawer(null);
      notify(msg, "success");
      await loadCurrent();
    } catch (err) {
      setError(err.message || "Operasi gagal disimpan.");
    } finally {
      setBusy(false);
    }
  }

  const titleMap = {
    "admin-dashboard": "Dashboard Admin",
    "admin-pengguna": "Pengguna",
    "admin-petugas": "Petugas",
    "admin-agen": "Agen AI",
    "admin-antrean": route === "admin-visualisasi" ? "Visualisasi Algoritma" : "Manajemen Antrean",
    "admin-knowledge": "Knowledge Base",
    "admin-laporan": "Laporan",
    "admin-log": "Log Aktivitas",
    "admin-pengaturan": {
      kategori: "Kategori",
      prioritas: "Prioritas",
      operasional: "Operasional",
      sistem: "Sistem",
    }[settingsTab],
    "admin-profil": "Profil",
  };

  let body;
  if (route === "admin-profil") {
    body = <ProfilePage onBack={() => navigate("admin-dashboard")} />;
  } else if (route === "admin-visualisasi") {
    body = <VisualisasiPage onBack={() => navigate("admin-antrean")} />;
  } else if (loading) {
    body = <StateNotice title="Memuat data..." message="Mengambil data aktual dari server." />;
  } else if (error && !modal) {
    body = (
      <StateNotice
        tone="error"
        message={error}
        action={<button type="button" className="btn outline sm" onClick={loadCurrent}>Coba lagi</button>}
      />
    );
  } else if (pageKey === "admin-dashboard") {
    const byStatus = report?.by_status || {};
    const proc = (byStatus.AI_PROCESSING || 0) + (byStatus.HUMAN_PROCESSING || 0);
    const wait = (byStatus.WAITING || 0) + (byStatus.ESCALATED || 0);
    const avail = agents.filter((a) => a.enabled && a.status === "AVAILABLE").length;
    const high = report?.by_priority?.HIGH || 0;
    const med = report?.by_priority?.MEDIUM || 0;
    const low = report?.by_priority?.LOW || 0;
    const maxP = Math.max(1, high, med, low);
    const recent = queue?.ordered_queue || [];
    body = (
      <>
        <div className="page-head">
          <div>
            <h1>Dashboard Admin</h1>
            <p className="muted">Data aktual database (Asia/Jakarta)</p>
          </div>
        </div>
        <div className="stats-grid cols-2">
          <StatCard label="Total tiket" value={report?.total ?? 0} />
          <StatCard label="Diproses" value={proc} />
          <StatCard label="Tiket menunggu" value={wait} />
          <StatCard label="Tiket selesai" value={byStatus.COMPLETED ?? 0} />
        </div>

        <section className="card">
          <h3>Status agen AI • {avail} dari {agents.length} tersedia</h3>
          <div className="row-wrap">
            {agents.map((a) => (
              <Badge key={a.agent_id} tone={agentTone(a.status)}>
                {a.code} {a.status}
              </Badge>
            ))}
          </div>
        </section>

        <section className="card">
          <h3>Distribusi tiket aktif</h3>
          {[
            ["Tinggi", high],
            ["Sedang", med],
            ["Rendah", low],
          ].map(([label, val]) => (
            <div className="dist-row" key={label}>
              <span>{label} {val}</span>
              <div className="dist-track">
                <div className="dist-fill" style={{ width: `${Math.round((val / maxP) * 100)}%` }} />
              </div>
            </div>
          ))}
        </section>

        <section className="card table-card section-gap">
          <div style={{ padding: "18px 20px 10px" }}><h3>Antrean terbaru</h3></div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Tiket</th><th>Prodi</th><th>Prioritas</th><th>Status</th></tr>
              </thead>
              <tbody>
                {recent.length === 0 ? (
                  <tr><td colSpan={4} className="muted">Belum ada tiket menunggu.</td></tr>
                ) : (
                  recent.slice(0, 8).map((t) => (
                    <tr key={t.ticket_id}>
                      <td><strong>{t.ticket_number}</strong></td>
                      <td>{t.program_code}</td>
                      <td><Badge tone={priorityTone(t.current_priority)}>{PRIORITY_LABELS[t.current_priority] || t.current_priority}</Badge></td>
                      <td><Badge tone={statusTone(t.status)}>{STATUS_LABELS[t.status] || t.status}</Badge></td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      </>
    );
  } else if (pageKey === "admin-pengguna" || pageKey === "admin-petugas") {
    const isOfficerPage = pageKey === "admin-petugas";
    const list = users.filter((u) => {
      const q = search.trim().toLowerCase();
      const matchRole = isOfficerPage ? u.role_code === "OFFICER" : !roleFilter || u.role_code === roleFilter;
      return matchRole && (!q || `${u.display_name} ${u.login_id} ${u.program_code}`.toLowerCase().includes(q));
    });
    body = (
      <>
        <div className="page-head">
          <div>
            <h1>{isOfficerPage ? "Petugas" : "Pengguna"}</h1>
            <p className="muted">Kelola akun dan hak akses sistem.</p>
          </div>
          <button
            type="button"
            className="btn primary"
            onClick={() =>
              setModal({
                kind: "user-add",
                role_code: isOfficerPage ? "OFFICER" : "STUDENT",
                display_name: "",
                login_id: "",
                program_code: "",
                password: "",
              })
            }
          >
            + Tambah {isOfficerPage ? "Petugas" : "Pengguna"}
          </button>
        </div>
        <div className="toolbar">
          <input className="field-input" placeholder="Cari nama, ID login, atau prodi..." value={search} onChange={(e) => setSearch(e.target.value)} />
          {!isOfficerPage && (
            <select className="field-input" aria-label="Filter role" value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)}>
              <option value="">Semua role</option>
              {Object.entries(ROLE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          )}
        </div>
        <div className="card table-card">
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Nama</th>
                  <th>ID Login</th>
                  <th>Prodi</th>
                  {!isOfficerPage && <th>Role</th>}
                  <th>Status</th>
                  <th>Aksi</th>
                </tr>
              </thead>
              <tbody>
                {list.length === 0 ? (
                  <tr><td colSpan={isOfficerPage ? 5 : 6} className="muted">Tidak ada akun ditemukan.</td></tr>
                ) : (
                  list.map((u) => (
                    <tr key={u.user_id}>
                      <td><strong>{u.display_name}</strong></td>
                      <td>{u.login_id}</td>
                      <td>{u.program_code}</td>
                      {!isOfficerPage && <td>{ROLE_LABELS[u.role_code] || u.role_code}</td>}
                      <td><Badge tone={u.is_active ? "green" : "gray"}>{u.is_active ? "Aktif" : "Nonaktif"}</Badge></td>
                      <td className="table-actions">
                        <button
                          type="button"
                          className="link-btn"
                          onClick={() =>
                            setModal({
                              kind: "user-edit",
                              record: u,
                              display_name: u.display_name,
                              program_code: u.program_code,
                              password: "",
                            })
                          }
                        >
                          Ubah
                        </button>
                        <button
                          type="button"
                          className={`link-btn ${u.is_active ? "danger" : ""}`}
                          onClick={() => setModal({ kind: "user-toggle", record: u })}
                        >
                          {u.is_active ? "Nonaktifkan" : "Aktifkan"}
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </>
    );
  } else if (pageKey === "admin-agen") {
    const filtered = agents.filter((a) => {
      const q = search.trim().toLowerCase();
      return !q || `${a.code} ${a.home_priority} ${a.status}`.toLowerCase().includes(q);
    });
    body = (
      <>
        <div className="page-head">
          <div>
            <h1>Agen AI</h1>
            <p className="muted">Kelola kapasitas dan ketersediaan agen pemroses otomatis.</p>
          </div>
          <button
            type="button"
            className="btn primary"
            onClick={() => setModal({ kind: "agent-add", code: "", home_priority: "LOW" })}
          >
            + Tambah Agen
          </button>
        </div>
        <div className="toolbar">
          <input className="field-input" placeholder="Cari nama agen atau status..." value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <div className="card table-card">
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Nama agen</th><th>Spesialisasi</th><th>Status</th><th>Aktif</th><th>Aksi</th></tr>
              </thead>
              <tbody>
                {filtered.map((a) => (
                  <tr key={a.agent_id}>
                    <td><strong>{a.code}</strong></td>
                    <td><Badge tone={priorityTone(a.home_priority)}>{PRIORITY_LABELS[a.home_priority] || a.home_priority}</Badge></td>
                    <td><Badge tone={agentTone(a.status)}>{a.status}</Badge></td>
                    <td>{a.enabled ? "Ya" : "Tidak"}</td>
                    <td className="table-actions">
                      <button type="button" className="link-btn" onClick={() => setDrawer({ kind: "agent", record: a })}>Detail</button>
                      <button
                        type="button"
                        className={`link-btn ${a.enabled ? "danger" : ""}`}
                        onClick={() => setModal({ kind: "agent-toggle", record: a })}
                      >
                        {a.enabled ? "Nonaktifkan" : "Aktifkan"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </>
    );
  } else if (pageKey === "admin-antrean") {
    const items = (queue?.ordered_queue || queue?.waiting_tickets || []).filter((t) => {
      const q = search.trim().toLowerCase();
      return !q || `${t.ticket_number} ${t.program_code} ${t.current_priority}`.toLowerCase().includes(q);
    });
    const svcMap = Object.fromEntries(services.map((s) => [s.service_id, s.name]));
    body = (
      <>
        <div className="page-head">
          <div>
            <h1>Manajemen Antrean</h1>
            <p className="muted">
              {queue?.algorithm_available
                ? "Diurutkan menggunakan Binary Min-Heap & Aging operasional."
                : "Urutan algoritma belum tersedia; menampilkan daftar WAITING mentah."}
            </p>
          </div>
          <button type="button" className="btn secondary" onClick={() => navigate("admin-visualisasi")}>
            Lihat Visualisasi Algoritma →
          </button>
        </div>
        <div className="toolbar">
          <input className="field-input" placeholder="Cari tiket atau prodi..." value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <div className="card table-card">
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Tiket</th><th>Prodi</th><th>Layanan</th><th>Prioritas</th><th>Status</th><th>Estimasi</th><th>Aksi</th></tr>
              </thead>
              <tbody>
                {items.length === 0 ? (
                  <tr><td colSpan={7} className="muted">Tidak ada tiket menunggu saat ini.</td></tr>
                ) : (
                  items.map((t) => (
                    <tr key={t.ticket_id}>
                      <td><strong>{t.ticket_number}</strong></td>
                      <td>{t.program_code}</td>
                      <td>{svcMap[t.service_id] || `#${t.service_id}`}</td>
                      <td><Badge tone={priorityTone(t.current_priority)}>{PRIORITY_LABELS[t.current_priority] || t.current_priority}</Badge></td>
                      <td><Badge tone={statusTone(t.status)}>{STATUS_LABELS[t.status] || t.status}</Badge></td>
                      <td>{t.estimated_wait != null ? `${t.estimated_wait} menit` : "-"}</td>
                      <td>
                        <button type="button" className="link-btn" onClick={() => setDrawer({ kind: "ticket", record: t })}>
                          Detail
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </>
    );
  } else if (pageKey === "admin-knowledge") {
    const svcMap = Object.fromEntries(services.map((s) => [s.service_id, s.name]));
    const filtered = kb.filter((k) => {
      const q = search.trim().toLowerCase();
      return !q || `${k.title} ${k.source_ref} ${svcMap[k.service_id] || ""}`.toLowerCase().includes(q);
    });
    body = (
      <>
        <div className="page-head">
          <div>
            <h1>Knowledge Base</h1>
            <p className="muted">Setiap perubahan isi otomatis membuat revisi baru tanpa menghapus riwayat lama.</p>
          </div>
          <button
            type="button"
            className="btn primary"
            onClick={() =>
              setModal({
                kind: "kb-form",
                mode: "add",
                service_id: services[0]?.service_id ? String(services[0].service_id) : "",
                title: "",
                source_ref: "",
                content: "",
                answer_template: "",
              })
            }
          >
            + Tambah Entri
          </button>
        </div>
        <div className="toolbar">
          <input className="field-input" placeholder="Cari judul artikel atau sumber..." value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <div className="card table-card">
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Judul artikel</th><th>Layanan</th><th>Sumber</th><th>Status</th><th>Revisi</th><th>Aksi</th></tr>
              </thead>
              <tbody>
                {filtered.length === 0 ? (
                  <tr><td colSpan={6} className="muted">Tidak ada entri knowledge base.</td></tr>
                ) : (
                  filtered.map((k) => (
                    <tr key={k.kb_id}>
                      <td><strong>{k.title}</strong></td>
                      <td>{svcMap[k.service_id] || `#${k.service_id}`}</td>
                      <td>{k.source_ref}</td>
                      <td><Badge tone={k.is_active ? "green" : "gray"}>{k.is_active ? "Terbit" : "Nonaktif"}</Badge></td>
                      <td>v{k.revision}</td>
                      <td className="table-actions">
                        <button
                          type="button"
                          className="link-btn"
                          onClick={() =>
                            setModal({
                              kind: "kb-form",
                              mode: "edit",
                              record: k,
                              service_id: String(k.service_id),
                              title: k.title,
                              source_ref: k.source_ref,
                              content: k.content || "",
                              answer_template: k.answer_template || "",
                            })
                          }
                        >
                          Ubah
                        </button>
                        <button
                          type="button"
                          className={`link-btn ${k.is_active ? "danger" : ""}`}
                          onClick={() => setModal({ kind: "kb-toggle", record: k })}
                        >
                          {k.is_active ? "Nonaktifkan" : "Aktifkan"}
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </>
    );
  } else if (pageKey === "admin-laporan") {
    const pdfUrl = adapter.reportDownloadUrl("pdf", fromDate, toDate);
    const xlsxUrl = adapter.reportDownloadUrl("xlsx", fromDate, toDate);
    body = (
      <>
        <div className="page-head">
          <div>
            <h1>Laporan</h1>
            <p className="muted">Rekapitulasi performa layanan (Asia/Jakarta).</p>
          </div>
        </div>
        <div className="toolbar">
          <input type="date" className="field-input" aria-label="Tanggal mulai" value={fromDate} onChange={(e) => setFromDate(e.target.value)} />
          <input type="date" className="field-input" aria-label="Tanggal akhir" value={toDate} onChange={(e) => setToDate(e.target.value)} />
          <button type="button" className="btn secondary" onClick={() => { setFromDate(""); setToDate(""); }}>Reset</button>
        </div>
        <div className="stats-grid">
          <StatCard label="Rata-rata tunggu" value={report?.avg_wait_minutes != null ? `${report.avg_wait_minutes} mnt` : "-"} />
          <StatCard label="Kerja aktif rerata" value={report?.avg_work_minutes != null ? `${report.avg_work_minutes} mnt` : "-"} />
          <StatCard label="SPM terpenuhi / lewat" value={`${report?.spm_met ?? 0} / ${report?.spm_exceeded ?? 0}`} />
          <StatCard label="Total tiket" value={report?.total ?? 0} />
        </div>
        <div className="card table-card">
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Indikator</th><th>Nilai aktual</th><th>Ekspor</th></tr>
              </thead>
              <tbody>
                <tr>
                  <td>Statistik tiket (aktif / selesai / batal)</td>
                  <td>{report?.active ?? 0} / {report?.by_status?.COMPLETED ?? 0} / {report?.by_status?.CANCELLED ?? 0}</td>
                  <td className="table-actions">
                    <a className="link-btn" href={pdfUrl} target="_blank" rel="noreferrer">PDF</a>
                    <a className="link-btn" href={xlsxUrl} target="_blank" rel="noreferrer">Excel</a>
                  </td>
                </tr>
                <tr>
                  <td>Distribusi prioritas (Tinggi / Sedang / Rendah)</td>
                  <td>{report?.by_priority?.HIGH ?? 0} / {report?.by_priority?.MEDIUM ?? 0} / {report?.by_priority?.LOW ?? 0}</td>
                  <td className="table-actions">
                    <a className="link-btn" href={pdfUrl} target="_blank" rel="noreferrer">PDF</a>
                    <a className="link-btn" href={xlsxUrl} target="_blank" rel="noreferrer">Excel</a>
                  </td>
                </tr>
                <tr>
                  <td>Rerata hingga selesai</td>
                  <td>{report?.avg_close_minutes != null ? `${report.avg_close_minutes} menit` : "-"}</td>
                  <td className="table-actions">
                    <a className="link-btn" href={pdfUrl} target="_blank" rel="noreferrer">PDF</a>
                    <a className="link-btn" href={xlsxUrl} target="_blank" rel="noreferrer">Excel</a>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </>
    );
  } else if (pageKey === "admin-log") {
    const filtered = logs.filter((l) => {
      const q = search.trim().toLowerCase();
      return !q || `${l.action} ${l.actor_id || ""} ${l.ticket_id || ""}`.toLowerCase().includes(q);
    });
    body = (
      <>
        <div className="page-head"><div><h1>Log Aktivitas</h1></div></div>
        <div className="toolbar">
          <input className="field-input" placeholder="Cari aktivitas, aktor, atau tiket..." value={search} onChange={(e) => setSearch(e.target.value)} />
          <input type="date" className="field-input" aria-label="Dari tanggal" value={fromDate} onChange={(e) => setFromDate(e.target.value)} />
          <input type="date" className="field-input" aria-label="Sampai tanggal" value={toDate} onChange={(e) => setToDate(e.target.value)} />
        </div>
        <div className="card table-card">
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Tanggal & waktu</th><th>Aktor</th><th>Jenis aktivitas</th><th>Tiket</th><th>Detail</th></tr>
              </thead>
              <tbody>
                {filtered.length === 0 ? (
                  <tr><td colSpan={5} className="muted">Belum ada catatan aktivitas.</td></tr>
                ) : (
                  filtered.map((l) => (
                    <tr key={l.log_id}>
                      <td>{formatWib(l.created_at)}</td>
                      <td>{l.actor_id ? `Pengguna #${l.actor_id}` : "Sistem"}</td>
                      <td>{eventLabel(l.action)}</td>
                      <td>{l.ticket_id ? `#${l.ticket_id}` : "-"}</td>
                      <td>
                        <button type="button" className="link-btn" onClick={() => setDrawer({ kind: "log", record: l })}>
                          Detail
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </>
    );
  } else {
    // Pengaturan (4 pill tabs)
    body = (
      <>
        <div className="page-head">
          <div><h1>{titleMap["admin-pengaturan"]}</h1></div>
          {settingsTab === "kategori" && (
            <button
              type="button"
              className="btn primary"
              onClick={() => setModal({ kind: "category-form", mode: "add", name: "", is_active: true, services: [], newSvc: "" })}
            >
              + Tambah Kategori
            </button>
          )}
          {settingsTab === "operasional" && (
            <button
              type="button"
              className="btn primary"
              onClick={() =>
                setModal({
                  kind: "hour-form",
                  mode: "add",
                  specific_date: "",
                  is_closed: true,
                  opens_at: "08:00",
                  closes_at: "16:00",
                })
              }
            >
              + Tambah Hari Libur
            </button>
          )}
        </div>

        <div className="tabs">
          {[
            ["kategori", "Kategori"],
            ["prioritas", "Prioritas"],
            ["operasional", "Operasional"],
            ["sistem", "Sistem"],
          ].map(([k, label]) => (
            <button
              key={k}
              type="button"
              className={`tab-btn ${settingsTab === k ? "active" : ""}`}
              onClick={() => setSettingsTab(k)}
            >
              {label}
            </button>
          ))}
        </div>

        {settingsTab === "kategori" && (
          <div className="card table-card">
            <div className="table-wrap">
              <table>
                <thead><tr><th>Kategori</th><th>Jenis layanan</th><th>Status</th><th>Aksi</th></tr></thead>
                <tbody>
                  {categories.map((c) => {
                    const catSvcs = services.filter((s) => s.category_id === c.category_id);
                    return (
                      <tr key={c.category_id}>
                        <td><strong>{c.name}</strong></td>
                        <td>{catSvcs.map((s) => s.name).join(", ") || "-"}</td>
                        <td><Badge tone={c.is_active ? "green" : "gray"}>{c.is_active ? "Aktif" : "Nonaktif"}</Badge></td>
                        <td>
                          <button
                            type="button"
                            className="link-btn"
                            onClick={() =>
                              setModal({
                                kind: "category-form",
                                mode: "edit",
                                record: c,
                                name: c.name,
                                is_active: c.is_active,
                                services: catSvcs.map((s) => ({ ...s, editing: false })),
                                newSvc: "",
                              })
                            }
                          >
                            Ubah
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {settingsTab === "prioritas" && (
          <>
            <div className="card table-card">
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Prioritas</th><th>Bobot</th><th>Keterangan</th></tr></thead>
                  <tbody>
                    <tr><td><Badge tone="red">HIGH</Badge></td><td>3</td><td>Prioritas tertinggi</td></tr>
                    <tr><td><Badge tone="amber">MEDIUM</Badge></td><td>2</td><td>Prioritas menengah</td></tr>
                    <tr><td><Badge tone="green">LOW</Badge></td><td>1</td><td>Prioritas terendah</td></tr>
                  </tbody>
                </table>
              </div>
            </div>
            <p className="muted" style={{ marginTop: 12 }}>
              Jika prioritas sama, tiket yang masuk lebih awal dilayani dulu (FIFO). Aging menaikkan prioritas satu tingkat setiap 180 menit operasional.
            </p>
          </>
        )}

        {settingsTab === "operasional" && (
          <div className="card table-card">
            <div className="table-wrap">
              <table>
                <thead><tr><th>Hari / Tanggal</th><th>Jam / Status</th><th>Aksi</th></tr></thead>
                <tbody>
                  {hours.map((h) => (
                    <tr key={h.schedule_id}>
                      <td><strong>{h.weekday ? DAYS_ID[h.weekday] : h.specific_date}</strong></td>
                      <td>
                        {h.is_closed ? <Badge tone="red">Tutup / Libur</Badge> : `${h.opens_at}–${h.closes_at} WIB`}
                      </td>
                      <td>
                        <button
                          type="button"
                          className="link-btn"
                          onClick={() =>
                            setModal({
                              kind: "hour-form",
                              mode: "edit",
                              record: h,
                              specific_date: h.specific_date || "",
                              is_closed: Boolean(h.is_closed),
                              opens_at: h.opens_at || "08:00",
                              closes_at: h.closes_at || "16:00",
                            })
                          }
                        >
                          Ubah
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {settingsTab === "sistem" && (
          <div className="card table-card">
            <div className="table-wrap">
              <table>
                <thead><tr><th>Pengaturan</th><th>Nilai aktual</th><th>Aksi</th></tr></thead>
                <tbody>
                  <tr>
                    <td>Konkurensi maksimum agen AI (`ai_max_concurrency`)</td>
                    <td>{settings?.ai_max_concurrency ?? "-"}</td>
                    <td>
                      <button
                        type="button"
                        className="link-btn"
                        onClick={() =>
                          setModal({
                            kind: "setting-edit",
                            key: "ai_max_concurrency",
                            label: "Konkurensi maksimum agen AI",
                            value: String(settings?.ai_max_concurrency ?? 7),
                          })
                        }
                      >
                        Ubah
                      </button>
                    </td>
                  </tr>
                  <tr>
                    <td>Jumlah sampel estimasi (`estimate_sample_size`)</td>
                    <td>{settings?.estimate_sample_size ?? "-"}</td>
                    <td>
                      <button
                        type="button"
                        className="link-btn"
                        onClick={() =>
                          setModal({
                            kind: "setting-edit",
                            key: "estimate_sample_size",
                            label: "Jumlah sampel estimasi",
                            value: String(settings?.estimate_sample_size ?? 10),
                          })
                        }
                      >
                        Ubah
                      </button>
                    </td>
                  </tr>
                  <tr><td>Zona waktu</td><td>{settings?.timezone || "Asia/Jakarta"}</td><td className="muted">Tetap</td></tr>
                  <tr><td>Batas tiket aktif per akun</td><td>3 tiket (sesuai PRD)</td><td className="muted">Tetap</td></tr>
                </tbody>
              </table>
            </div>
          </div>
        )}
      </>
    );
  }

  return (
    <AppShell
      title={titleMap[pageKey] || "Dashboard Admin"}
      menu={MENU}
      activeKey={pageKey}
      onNavigate={navigate}
      profileRoute="admin-profil"
      hideBell
    >
      {body}

      {/* Drawers */}
      {drawer?.kind === "agent" && (
        <Drawer title={`Detail agen ${drawer.record.code}`} onClose={() => setDrawer(null)}>
          <div className="kv-line"><span>Spesialisasi</span><strong>{PRIORITY_LABELS[drawer.record.home_priority] || drawer.record.home_priority}</strong></div>
          <div className="kv-line"><span>Status</span><Badge tone={agentTone(drawer.record.status)}>{drawer.record.status}</Badge></div>
          <div className="kv-line"><span>Aktif</span><strong>{drawer.record.enabled ? "Ya" : "Tidak"}</strong></div>
          <div className="form-group" style={{ marginTop: 12 }}>
            <label htmlFor="agent-status-sel">Ubah status manual</label>
            <select
              id="agent-status-sel"
              className="field-input"
              defaultValue={drawer.record.status === "BUSY" ? "AVAILABLE" : drawer.record.status}
              onChange={(e) =>
                runSave(
                  () => adapter.updateAgent(drawer.record.agent_id, { status: e.target.value }),
                  "Status agen diperbarui."
                )
              }
            >
              <option value="AVAILABLE">AVAILABLE</option>
              <option value="INACTIVE">INACTIVE</option>
              <option value="ERROR">ERROR</option>
            </select>
          </div>
          <button type="button" className="btn outline" onClick={() => setDrawer(null)}>Tutup</button>
        </Drawer>
      )}

      {drawer?.kind === "log" && (
        <Drawer title="Detail aktivitas" onClose={() => setDrawer(null)}>
          <div className="kv-line"><span>Waktu</span><strong>{formatWib(drawer.record.created_at)}</strong></div>
          <div className="kv-line"><span>Aktor</span><strong>{drawer.record.actor_id ? `Pengguna #${drawer.record.actor_id}` : "Sistem"}</strong></div>
          <div className="kv-line"><span>Jenis</span><strong>{eventLabel(drawer.record.action)}</strong></div>
          <div className="kv-line"><span>Tiket</span><strong>{drawer.record.ticket_id ? `#${drawer.record.ticket_id}` : "-"}</strong></div>
          <pre style={{ background: "var(--bg)", padding: 12, borderRadius: 8, fontSize: 12, overflowX: "auto" }}>
            {JSON.stringify(drawer.record.changes || {}, null, 2)}
          </pre>
          <button type="button" className="btn outline" onClick={() => setDrawer(null)}>Tutup</button>
        </Drawer>
      )}

      {drawer?.kind === "ticket" && (
        <Drawer title={`Detail tiket ${drawer.record.ticket_number}`} onClose={() => setDrawer(null)}>
          <div className="kv-line"><span>Prodi</span><strong>{drawer.record.program_code}</strong></div>
          <div className="kv-line"><span>Prioritas</span><Badge tone={priorityTone(drawer.record.current_priority)}>{drawer.record.current_priority}</Badge></div>
          <div className="kv-line"><span>Status</span><Badge tone={statusTone(drawer.record.status)}>{drawer.record.status}</Badge></div>
          <div className="kv-line"><span>Posisi antrean</span><strong>{drawer.record.position ?? "-"}</strong></div>
          <div className="kv-line"><span>Estimasi tunggu</span><strong>{drawer.record.estimated_wait != null ? `${drawer.record.estimated_wait} menit` : "-"}</strong></div>
          <div className="kv-line"><span>Masuk antrean</span><strong>{formatWib(drawer.record.queue_entered_at)}</strong></div>
          <div className="row-wrap" style={{ marginTop: 10 }}>
            <button type="button" className="btn outline" onClick={() => setDrawer(null)}>Tutup</button>
            <button
              type="button"
              className="btn primary"
              onClick={() => {
                const t = drawer.record;
                setDrawer(null);
                setModal({ kind: "priority-edit", record: t, current_priority: t.current_priority, reason: "ADMIN_REQUEST" });
              }}
            >
              Ubah prioritas
            </button>
          </div>
        </Drawer>
      )}

      {/* Modals */}
      {modal?.kind === "user-add" && (
        <Modal title={`Tambah ${modal.role_code === "OFFICER" ? "petugas" : "pengguna"}`} onClose={() => setModal(null)}>
          {error && <div className="alert error" role="alert">{error}</div>}
          <form
            className="form-stack"
            onSubmit={(e) => {
              e.preventDefault();
              if (modal.password.length < 8) {
                setError("Kata sandi awal minimal 8 karakter.");
                return;
              }
              runSave(
                () =>
                  adapter.createUser({
                    display_name: modal.display_name.trim(),
                    login_id: modal.login_id.trim(),
                    program_code: modal.program_code.trim() || "UMUM",
                    role_code: modal.role_code,
                    password: modal.password,
                  }),
                "Akun baru berhasil ditambahkan."
              );
            }}
          >
            <div className="form-group">
              <label>Nama lengkap *</label>
              <input required className="field-input" value={modal.display_name} onChange={(e) => setModal({ ...modal, display_name: e.target.value })} />
            </div>
            <div className="form-group">
              <label>ID Login / NIM / NIP *</label>
              <input required className="field-input" value={modal.login_id} onChange={(e) => setModal({ ...modal, login_id: e.target.value })} />
            </div>
            <div className="form-group">
              <label>Program studi *</label>
              <input required className="field-input" value={modal.program_code} onChange={(e) => setModal({ ...modal, program_code: e.target.value })} />
            </div>
            {pageKey === "admin-pengguna" && (
              <div className="form-group">
                <label>Peran</label>
                <select className="field-input" value={modal.role_code} onChange={(e) => setModal({ ...modal, role_code: e.target.value })}>
                  {Object.entries(ROLE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </div>
            )}
            <div className="form-group">
              <label>Kata sandi awal (min. 8 karakter) *</label>
              <input type="password" required className="field-input" value={modal.password} onChange={(e) => setModal({ ...modal, password: e.target.value })} />
            </div>
            <div className="modal-actions">
              <button type="button" className="btn outline" onClick={() => setModal(null)}>Batal</button>
              <button type="submit" className="btn primary" disabled={busy}>Simpan</button>
            </div>
          </form>
        </Modal>
      )}

      {modal?.kind === "user-edit" && (
        <Modal title="Ubah pengguna" onClose={() => setModal(null)}>
          {error && <div className="alert error" role="alert">{error}</div>}
          <form
            className="form-stack"
            onSubmit={(e) => {
              e.preventDefault();
              const payload = {
                display_name: modal.display_name.trim(),
                program_code: modal.program_code.trim(),
              };
              if (modal.password.trim()) payload.password = modal.password;
              runSave(() => adapter.updateUser(modal.record.user_id, payload), "Perubahan akun disimpan.");
            }}
          >
            <div className="form-group">
              <label>Nama lengkap *</label>
              <input required className="field-input" value={modal.display_name} onChange={(e) => setModal({ ...modal, display_name: e.target.value })} />
            </div>
            <div className="form-group">
              <label>Program studi *</label>
              <input required className="field-input" value={modal.program_code} onChange={(e) => setModal({ ...modal, program_code: e.target.value })} />
            </div>
            <div className="form-group">
              <label>Reset kata sandi (opsional, min. 8 karakter)</label>
              <input type="password" className="field-input" value={modal.password} onChange={(e) => setModal({ ...modal, password: e.target.value })} />
            </div>
            <div className="modal-actions">
              <button type="button" className="btn outline" onClick={() => setModal(null)}>Batal</button>
              <button type="submit" className="btn primary" disabled={busy}>Simpan perubahan</button>
            </div>
          </form>
        </Modal>
      )}

      {modal?.kind === "user-toggle" && (
        <ConfirmModal
          title={`${modal.record.is_active ? "Nonaktifkan" : "Aktifkan"} pengguna?`}
          message={`Pastikan akun ${modal.record.display_name} (${modal.record.login_id}) sudah benar sebelum melanjutkan.`}
          confirmLabel={modal.record.is_active ? "Nonaktifkan" : "Aktifkan"}
          danger={modal.record.is_active}
          busy={busy}
          error={error}
          onConfirm={() => runSave(() => adapter.updateUser(modal.record.user_id, { is_active: !modal.record.is_active }), "Status pengguna diperbarui.")}
          onCancel={() => setModal(null)}
        />
      )}

      {modal?.kind === "agent-add" && (
        <Modal title="Tambah agen AI" onClose={() => setModal(null)}>
          {error && <div className="alert error" role="alert">{error}</div>}
          <form
            className="form-stack"
            onSubmit={(e) => {
              e.preventDefault();
              runSave(() => adapter.createAgent({ code: modal.code.trim(), home_priority: modal.home_priority }), "Agen AI ditambahkan.");
            }}
          >
            <div className="form-group">
              <label>Kode agen *</label>
              <input required className="field-input" placeholder="Contoh: R-3" value={modal.code} onChange={(e) => setModal({ ...modal, code: e.target.value })} />
            </div>
            <div className="form-group">
              <label>Spesialisasi prioritas</label>
              <select className="field-input" value={modal.home_priority} onChange={(e) => setModal({ ...modal, home_priority: e.target.value })}>
                <option value="HIGH">HIGH</option>
                <option value="MEDIUM">MEDIUM</option>
                <option value="LOW">LOW</option>
              </select>
            </div>
            <div className="modal-actions">
              <button type="button" className="btn outline" onClick={() => setModal(null)}>Batal</button>
              <button type="submit" className="btn primary" disabled={busy}>Simpan</button>
            </div>
          </form>
        </Modal>
      )}

      {modal?.kind === "agent-toggle" && (
        <ConfirmModal
          title={`${modal.record.enabled ? "Nonaktifkan" : "Aktifkan"} agen?`}
          message={`Agen ${modal.record.code} akan ${modal.record.enabled ? "dinonaktifkan setelah tugas berjalan selesai" : "diaktifkan kembali"}.`}
          confirmLabel={modal.record.enabled ? "Nonaktifkan" : "Aktifkan"}
          danger={modal.record.enabled}
          busy={busy}
          error={error}
          onConfirm={() =>
            runSave(
              () =>
                adapter.updateAgent(modal.record.agent_id, {
                  enabled: !modal.record.enabled,
                  status: modal.record.enabled ? "INACTIVE" : "AVAILABLE",
                }),
              "Status agen diperbarui."
            )
          }
          onCancel={() => setModal(null)}
        />
      )}

      {modal?.kind === "priority-edit" && (
        <Modal title={`Ubah prioritas ${modal.record.ticket_number}`} onClose={() => setModal(null)}>
          {error && <div className="alert error" role="alert">{error}</div>}
          <form
            className="form-stack"
            onSubmit={(e) => {
              e.preventDefault();
              runSave(
                () =>
                  adapter.changePriority(modal.record.ticket_id, {
                    version: modal.record.version,
                    current_priority: modal.current_priority,
                    reason: modal.reason,
                  }),
                "Prioritas tiket diperbarui."
              );
            }}
          >
            <div className="form-group">
              <label>Prioritas baru</label>
              <select className="field-input" value={modal.current_priority} onChange={(e) => setModal({ ...modal, current_priority: e.target.value })}>
                <option value="HIGH">HIGH</option>
                <option value="MEDIUM">MEDIUM</option>
                <option value="LOW">LOW</option>
              </select>
            </div>
            <div className="form-group">
              <label>Alasan perubahan</label>
              <select className="field-input" value={modal.reason} onChange={(e) => setModal({ ...modal, reason: e.target.value })}>
                <option value="ADMIN_REQUEST">ADMIN_REQUEST</option>
                <option value="UNAVAILABLE">UNAVAILABLE</option>
                <option value="OTHER">OTHER</option>
              </select>
            </div>
            <div className="modal-actions">
              <button type="button" className="btn outline" onClick={() => setModal(null)}>Batal</button>
              <button type="submit" className="btn primary" disabled={busy}>Simpan</button>
            </div>
          </form>
        </Modal>
      )}

      {modal?.kind === "kb-form" && (
        <Modal title={modal.mode === "add" ? "Tambah entri" : "Ubah entri"} onClose={() => setModal(null)}>
          {error && <div className="alert error" role="alert">{error}</div>}
          <form
            className="form-stack"
            onSubmit={(e) => {
              e.preventDefault();
              const payload = {
                service_id: Number(modal.service_id),
                title: modal.title.trim(),
                source_ref: modal.source_ref.trim(),
                content: modal.content.trim(),
                answer_template: modal.answer_template.trim() || undefined,
              };
              runSave(
                () =>
                  modal.mode === "add"
                    ? adapter.createKnowledge(payload)
                    : adapter.updateKnowledge(modal.record.kb_id, payload),
                modal.mode === "add" ? "Entri KB ditambahkan." : "Revisi baru KB disimpan."
              );
            }}
          >
            <div className="form-group">
              <label>Layanan *</label>
              <select required className="field-input" value={modal.service_id} onChange={(e) => setModal({ ...modal, service_id: e.target.value })}>
                {services.map((s) => <option key={s.service_id} value={String(s.service_id)}>{s.name}</option>)}
              </select>
            </div>
            <div className="form-group">
              <label>Judul *</label>
              <input required className="field-input" value={modal.title} onChange={(e) => setModal({ ...modal, title: e.target.value })} />
            </div>
            <div className="form-group">
              <label>Referensi sumber *</label>
              <input required className="field-input" placeholder="Contoh: PRD.md#krs" value={modal.source_ref} onChange={(e) => setModal({ ...modal, source_ref: e.target.value })} />
            </div>
            <div className="form-group">
              <label>Isi rujukan *</label>
              <textarea required className="field-input" value={modal.content} onChange={(e) => setModal({ ...modal, content: e.target.value })} />
            </div>
            <div className="form-group">
              <label>Template jawaban (opsional)</label>
              <textarea className="field-input" value={modal.answer_template} onChange={(e) => setModal({ ...modal, answer_template: e.target.value })} />
            </div>
            <div className="modal-actions">
              <button type="button" className="btn outline" onClick={() => setModal(null)}>Batal</button>
              <button type="submit" className="btn primary" disabled={busy}>
                {modal.mode === "add" ? "Simpan" : "Simpan perubahan"}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {modal?.kind === "kb-toggle" && (
        <ConfirmModal
          title={`${modal.record.is_active ? "Nonaktifkan" : "Aktifkan"} entri?`}
          message="Backend menjaga riwayat revisi sehingga entri dinonaktifkan, bukan dihapus permanen."
          confirmLabel={modal.record.is_active ? "Nonaktifkan" : "Aktifkan"}
          danger={modal.record.is_active}
          busy={busy}
          error={error}
          onConfirm={() => runSave(() => adapter.updateKnowledge(modal.record.kb_id, { is_active: !modal.record.is_active }), "Status entri KB diperbarui.")}
          onCancel={() => setModal(null)}
        />
      )}

      {modal?.kind === "category-form" && (
        <Modal title={modal.mode === "add" ? "Tambah kategori" : "Ubah kategori"} onClose={() => setModal(null)}>
          {error && <div className="alert error" role="alert">{error}</div>}
          <form
            className="form-stack"
            onSubmit={(e) => {
              e.preventDefault();
              runSave(
                () =>
                  modal.mode === "add"
                    ? adapter.createCategory({ name: modal.name.trim(), is_active: modal.is_active })
                    : adapter.updateCategory(modal.record.category_id, { name: modal.name.trim(), is_active: modal.is_active }),
                modal.mode === "add" ? "Kategori ditambahkan." : "Kategori diperbarui."
              );
            }}
          >
            <div className="form-group">
              <label>Nama kategori *</label>
              <input required className="field-input" value={modal.name} onChange={(e) => setModal({ ...modal, name: e.target.value })} />
            </div>
            {modal.mode === "edit" && (
              <div className="form-group">
                <label>Jenis layanan terdaftar (hanya tampilan ringkasan)</label>
                {modal.services.length === 0 ? (
                  <p className="muted" style={{ margin: 0 }}>Belum ada layanan dalam kategori ini.</p>
                ) : (
                  modal.services.map((s) => (
                    <div key={s.service_id} className="inline-service-row">
                      <span>{s.name}</span>
                      <Badge tone={s.is_active ? "green" : "gray"}>{s.is_active ? "Aktif" : "Nonaktif"}</Badge>
                    </div>
                  ))
                )}
              </div>
            )}
            <div className="form-group">
              <label>Status</label>
              <div className="radio-row">
                <label><input type="radio" checked={modal.is_active} onChange={() => setModal({ ...modal, is_active: true })} /> Aktif</label>
                <label><input type="radio" checked={!modal.is_active} onChange={() => setModal({ ...modal, is_active: false })} /> Nonaktif</label>
              </div>
            </div>
            <div className="modal-actions">
              <button type="button" className="btn outline" onClick={() => setModal(null)}>Batal</button>
              <button type="submit" className="btn primary" disabled={busy}>Simpan</button>
            </div>
          </form>
        </Modal>
      )}

      {modal?.kind === "hour-form" && (
        <Modal title={modal.mode === "add" ? "Tambah hari libur" : "Ubah jadwal operasional"} onClose={() => setModal(null)}>
          {error && <div className="alert error" role="alert">{error}</div>}
          <form
            className="form-stack"
            onSubmit={(e) => {
              e.preventDefault();
              const payload = modal.is_closed
                ? { is_closed: true, opens_at: null, closes_at: null }
                : { is_closed: false, opens_at: modal.opens_at, closes_at: modal.closes_at };
              if (modal.mode === "add") payload.specific_date = modal.specific_date;
              runSave(
                () =>
                  modal.mode === "add"
                    ? adapter.createHour(payload)
                    : adapter.updateHour(modal.record.schedule_id, payload),
                "Jadwal operasional disimpan."
              );
            }}
          >
            {modal.mode === "add" && (
              <div className="form-group">
                <label>Tanggal khusus *</label>
                <input type="date" required className="field-input" value={modal.specific_date} onChange={(e) => setModal({ ...modal, specific_date: e.target.value })} />
              </div>
            )}
            <div className="form-group">
              <label>Status hari</label>
              <div className="radio-row">
                <label><input type="radio" checked={!modal.is_closed} onChange={() => setModal({ ...modal, is_closed: false })} /> Buka</label>
                <label><input type="radio" checked={modal.is_closed} onChange={() => setModal({ ...modal, is_closed: true })} /> Tutup / Libur</label>
              </div>
            </div>
            {!modal.is_closed && (
              <div className="grid-2">
                <div className="form-group">
                  <label>Jam buka (WIB)</label>
                  <input type="time" required className="field-input" value={modal.opens_at} onChange={(e) => setModal({ ...modal, opens_at: e.target.value })} />
                </div>
                <div className="form-group">
                  <label>Jam tutup (WIB)</label>
                  <input type="time" required className="field-input" value={modal.closes_at} onChange={(e) => setModal({ ...modal, closes_at: e.target.value })} />
                </div>
              </div>
            )}
            <div className="modal-actions">
              <button type="button" className="btn outline" onClick={() => setModal(null)}>Batal</button>
              <button type="submit" className="btn primary" disabled={busy}>Simpan</button>
            </div>
          </form>
        </Modal>
      )}

      {modal?.kind === "setting-edit" && (
        <Modal title={`Ubah ${modal.label}`} onClose={() => setModal(null)}>
          {error && <div className="alert error" role="alert">{error}</div>}
          <form
            className="form-stack"
            onSubmit={(e) => {
              e.preventDefault();
              runSave(
                () => adapter.updateSettings({ [modal.key]: Number(modal.value) }),
                "Pengaturan sistem diperbarui."
              );
            }}
          >
            <div className="form-group">
              <label>{modal.label} *</label>
              <input type="number" min="1" required className="field-input" value={modal.value} onChange={(e) => setModal({ ...modal, value: e.target.value })} />
            </div>
            <div className="modal-actions">
              <button type="button" className="btn outline" onClick={() => setModal(null)}>Batal</button>
              <button type="submit" className="btn primary" disabled={busy}>Simpan</button>
            </div>
          </form>
        </Modal>
      )}
    </AppShell>
  );
}
