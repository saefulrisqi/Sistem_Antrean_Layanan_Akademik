import { useCallback, useEffect, useMemo, useState } from "react";
import { usePortal } from "../../contracts/PortalContext";
import {
  eventLabel,
  formatTimeWib,
  formatWib,
  priorityTone,
  STATUS_LABELS,
  statusTone,
} from "../../utils/format";
import { Icons } from "../../components/ui/Icons";
import { Badge, ConfirmModal, StatCard, StateNotice } from "../../components/ui/Primitives";
import AppShell from "../../components/navigation/AppShell";
import ProfilePage from "../shared/ProfilePage";
import OfficerTicketDetail from "./OfficerTicketDetail";

const MENU = [
  { key: "petugas-dashboard", route: "petugas-dashboard", label: "Dashboard", icon: Icons.Dashboard },
  { key: "petugas-antrean", route: "petugas-antrean", label: "Antrean Eskalasi", icon: Icons.Queue },
  { key: "petugas-ditangani", route: "petugas-ditangani", label: "Tiket Ditangani", icon: Icons.Inbox },
  { key: "petugas-riwayat", route: "petugas-riwayat", label: "Riwayat Penanganan", icon: Icons.History },
  { key: "petugas-notifikasi", route: "petugas-notifikasi", label: "Notifikasi", icon: Icons.Bell },
];

const PRIO_SORT = { HIGH: 0, MEDIUM: 1, LOW: 2 };

export default function OfficerPortal({ route, ticketId }) {
  const { adapter, user, navigate, notify, refreshUnread } = usePortal();
  const [allTickets, setAllTickets] = useState([]);
  const [notes, setNotes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [prioFilter, setPrioFilter] = useState("");
  const [catFilter, setCatFilter] = useState("");
  const [mineTab, setMineTab] = useState("all");
  const [dateFilter, setDateFilter] = useState("");
  const [acceptTarget, setAcceptTarget] = useState(null);
  const [busy, setBusy] = useState(false);

  const loadAll = useCallback(async () => {
    setError("");
    try {
      const [tList, nList] = await Promise.all([
        adapter.officerTickets("all"),
        adapter.notifications(false),
      ]);
      setAllTickets(tList);
      setNotes(nList);
    } catch (err) {
      setError(err.message || "Gagal memuat data petugas.");
    } finally {
      setLoading(false);
    }
  }, [adapter]);

  useEffect(() => {
    loadAll();
  }, [loadAll, route]);

  const escalated = useMemo(
    () =>
      allTickets
        .filter((t) => t.status === "ESCALATED")
        .sort(
          (a, b) =>
            (PRIO_SORT[a.current_priority] ?? 9) - (PRIO_SORT[b.current_priority] ?? 9) ||
            String(a.created_at || "").localeCompare(String(b.created_at || ""))
        ),
    [allTickets]
  );

  const mine = useMemo(
    () => allTickets.filter((t) => t.status === "HUMAN_PROCESSING" && t.assigned_officer === user?.user_id),
    [allTickets, user]
  );

  const history = useMemo(
    () => allTickets.filter((t) => t.status === "COMPLETED" || t.status === "CANCELLED"),
    [allTickets]
  );

  const needsAttention = useMemo(
    () => mine.filter((t) => Boolean(t.needs_attention)),
    [mine]
  );

  const categories = useMemo(
    () => [...new Set(escalated.map((t) => t.category_name || `Kategori #${t.category_id}`))],
    [escalated]
  );

  const doneToday = useMemo(() => {
    const today = new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Jakarta" });
    return history.filter((t) => {
      if (t.status !== "COMPLETED" || !t.completed_at) return false;
      const d = new Date(t.completed_at).toLocaleDateString("sv-SE", { timeZone: "Asia/Jakarta" });
      return d === today;
    }).length;
  }, [history]);

  const workload = useMemo(
    () => ({
      HIGH: mine.filter((t) => t.current_priority === "HIGH").length,
      MEDIUM: mine.filter((t) => t.current_priority === "MEDIUM").length,
      LOW: mine.filter((t) => t.current_priority === "LOW").length,
    }),
    [mine]
  );

  async function confirmAccept() {
    if (!acceptTarget) return;
    setBusy(true);
    setError("");
    try {
      await adapter.acceptTicket(acceptTarget.ticket_id, acceptTarget.version);
      const picked = acceptTarget;
      setAcceptTarget(null);
      notify(`${picked.ticket_number} berhasil diambil.`, "success", {
        label: `Buka detail ${picked.ticket_number}`,
        onClick: () => navigate(`petugas-tiket/${picked.ticket_id}`),
      });
      await Promise.all([loadAll(), refreshUnread()]);
    } catch (err) {
      setError(err.message || "Gagal mengambil tiket.");
      setAcceptTarget(null);
    } finally {
      setBusy(false);
    }
  }

  async function markRead(n) {
    if (!n.read_at) {
      try {
        await adapter.markNotificationRead(n.notification_id);
        await refreshUnread();
        setNotes((prev) =>
          prev.map((x) =>
            x.notification_id === n.notification_id ? { ...x, read_at: new Date().toISOString() } : x
          )
        );
      } catch {
        /* Tetap arahkan ke detail tiket bila update gagal sementara. */
      }
    }
    if (n.ticket_id) navigate(`petugas-tiket/${n.ticket_id}`);
  }

  const pageKey =
    route === "petugas-tiket" && ticketId
      ? "petugas-ditangani"
      : MENU.some((m) => m.key === route) || route === "petugas-profil"
        ? route
        : "petugas-dashboard";

  const titleMap = {
    "petugas-dashboard": "Dashboard Petugas",
    "petugas-antrean": "Antrean Eskalasi",
    "petugas-ditangani": "Tiket Ditangani",
    "petugas-riwayat": "Riwayat Penanganan",
    "petugas-notifikasi": "Notifikasi",
    "petugas-profil": "Profil",
  };

  let body;
  if (route === "petugas-profil") {
    body = <ProfilePage onBack={() => navigate("petugas-dashboard")} />;
  } else if (route === "petugas-tiket" && ticketId) {
    body = (
      <OfficerTicketDetail
        ticketId={ticketId}
        onBack={() => navigate("petugas-ditangani")}
        onChanged={async () => {
          await Promise.all([loadAll(), refreshUnread()]);
        }}
      />
    );
  } else if (loading) {
    body = <StateNotice title="Memuat data petugas..." message="Mengambil daftar eskalasi dan tugas aktif." />;
  } else if (error) {
    body = (
      <StateNotice
        tone="error"
        message={error}
        action={<button type="button" className="btn outline sm" onClick={loadAll}>Coba lagi</button>}
      />
    );
  } else if (pageKey === "petugas-antrean") {
    const filtered = escalated.filter((t) => {
      const q = search.trim().toLowerCase();
      const catName = t.category_name || `Kategori #${t.category_id}`;
      return (
        (!q || `${t.ticket_number} ${t.applicant_name || ""} ${t.description || ""}`.toLowerCase().includes(q)) &&
        (!prioFilter || t.current_priority === prioFilter) &&
        (!catFilter || catName === catFilter)
      );
    });
    body = (
      <>
        <div className="page-head">
          <div>
            <h1>{escalated.length} tiket menunggu petugas</h1>
            <p className="muted">Urutan: prioritas, lalu waktu masuk (FIFO). Hanya tiket yang ditawarkan kepada Anda yang dapat diambil.</p>
          </div>
        </div>
        <div className="toolbar">
          <input
            className="field-input"
            placeholder="Cari ID atau nama pengguna..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <select className="field-input" aria-label="Filter prioritas" value={prioFilter} onChange={(e) => setPrioFilter(e.target.value)}>
            <option value="">Semua prioritas</option>
            <option value="HIGH">HIGH</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="LOW">LOW</option>
          </select>
          <select className="field-input" aria-label="Filter kategori" value={catFilter} onChange={(e) => setCatFilter(e.target.value)}>
            <option value="">Semua kategori</option>
            {categories.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </div>
        {filtered.length === 0 ? (
          <StateNotice
            title="Tidak ada tiket yang menunggu petugas"
            message="Seluruh antrean eskalasi sudah ditangani atau tidak cocok dengan filter."
            action={
              <button type="button" className="btn secondary" onClick={() => navigate("petugas-dashboard")}>
                Ke Dashboard
              </button>
            }
          />
        ) : (
          <div className="card table-card">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>ID Tiket</th>
                    <th>Pengguna</th>
                    <th>Kategori</th>
                    <th>Subjek</th>
                    <th>Prioritas</th>
                    <th>Alasan eskalasi</th>
                    <th>Diajukan</th>
                    <th>Aksi</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((t) => {
                    const canAccept = Array.isArray(t.allowed_actions) && t.allowed_actions.includes("accept");
                    return (
                      <tr key={t.ticket_id}>
                        <td><strong>{t.ticket_number}</strong></td>
                        <td>{t.applicant_name || t.program_code || "-"}</td>
                        <td>{t.category_name || `Kategori #${t.category_id}`}</td>
                        <td>{t.subject || String(t.description || "").split("\n")[0].slice(0, 48) || "Ringkasan terbatas"}</td>
                        <td><Badge tone={priorityTone(t.current_priority)}>{t.current_priority}</Badge></td>
                        <td>{t.escalation_reason || "Eskalasi"}</td>
                        <td>{formatTimeWib(t.created_at)}</td>
                        <td className="table-actions">
                          <button type="button" className="link-btn" onClick={() => navigate(`petugas-tiket/${t.ticket_id}`)}>
                            Detail
                          </button>
                          <button
                            type="button"
                            className="btn primary sm"
                            disabled={!canAccept}
                            onClick={() => setAcceptTarget(t)}
                          >
                            Ambil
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
      </>
    );
  } else if (pageKey === "petugas-ditangani") {
    const base = mineTab === "attention" ? needsAttention : mine;
    const filtered = base.filter((t) => {
      const q = search.trim().toLowerCase();
      return !q || `${t.ticket_number} ${t.applicant_name || ""} ${t.description || ""}`.toLowerCase().includes(q);
    });
    body = (
      <>
        <div className="page-head">
          <div><h1>Tiket Ditangani</h1></div>
        </div>
        <div className="toolbar" style={{ justifyContent: "space-between" }}>
          <div className="tabs" style={{ marginBottom: 0 }}>
            <button
              type="button"
              className={`tab-btn ${mineTab === "all" ? "active" : ""}`}
              onClick={() => setMineTab("all")}
            >
              Semua ({mine.length})
            </button>
            <button
              type="button"
              className={`tab-btn ${mineTab === "attention" ? "active" : ""}`}
              onClick={() => setMineTab("attention")}
            >
              Perlu Perhatian ({needsAttention.length})
            </button>
          </div>
          <input
            className="field-input"
            style={{ maxWidth: 320 }}
            placeholder="Cari ID atau nama pengguna..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        {filtered.length === 0 ? (
          <StateNotice
            title="Tidak ada tiket pada daftar ini."
            message={mineTab === "attention" ? "Belum ada balasan pengguna yang menunggu respons." : "Ambil tiket dari Antrean Eskalasi untuk mulai menangani."}
          />
        ) : (
          <div className="card table-card">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>ID Tiket</th>
                    <th>Pengguna</th>
                    <th>Subjek</th>
                    <th>Prioritas</th>
                    <th>Mulai</th>
                    <th>Status</th>
                    <th>Aksi</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((t) => (
                    <tr key={t.ticket_id}>
                      <td><strong>{t.ticket_number}</strong></td>
                      <td>{t.applicant_name || t.program_code || "-"}</td>
                      <td>{String(t.description || "").split("\n")[0].slice(0, 56)}</td>
                      <td><Badge tone={priorityTone(t.current_priority)}>{t.current_priority}</Badge></td>
                      <td>{formatTimeWib(t.started_at || t.created_at)}</td>
                      <td>
                        <div className="row-wrap" style={{ gap: 6 }}>
                          <Badge tone={statusTone(t.status)}>{t.status}</Badge>
                          {t.needs_attention && <Badge tone="amber">Perlu Perhatian</Badge>}
                        </div>
                      </td>
                      <td>
                        <button type="button" className="link-btn" onClick={() => navigate(`petugas-tiket/${t.ticket_id}`)}>
                          Detail
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </>
    );
  } else if (pageKey === "petugas-riwayat") {
    const filtered = history.filter((t) => {
      const q = search.trim().toLowerCase();
      const matchQ = !q || `${t.ticket_number} ${t.applicant_name || ""} ${t.description || ""}`.toLowerCase().includes(q);
      const matchD = !dateFilter || String(t.completed_at || t.created_at || "").startsWith(dateFilter);
      return matchQ && matchD;
    });
    body = (
      <>
        <div className="page-head"><div><h1>Riwayat Penanganan</h1></div></div>
        <div className="toolbar">
          <input
            className="field-input"
            placeholder="Cari ID atau nama pengguna..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <input
            type="date"
            className="field-input"
            aria-label="Filter tanggal"
            value={dateFilter}
            onChange={(e) => setDateFilter(e.target.value)}
          />
        </div>
        {filtered.length === 0 ? (
          <StateNotice title="Belum ada riwayat penanganan." message="Tiket yang selesai atau dibatalkan akan tampil di sini." />
        ) : (
          <div className="card table-card">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>ID Tiket</th>
                    <th>Pengguna</th>
                    <th>Subjek</th>
                    <th>Status</th>
                    <th>Selesai</th>
                    <th>Aksi</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((t) => (
                    <tr key={t.ticket_id}>
                      <td><strong>{t.ticket_number}</strong></td>
                      <td>{t.applicant_name || t.program_code || "-"}</td>
                      <td>{String(t.description || "").split("\n")[0].slice(0, 56)}</td>
                      <td><Badge tone={statusTone(t.status)}>{STATUS_LABELS[t.status] || t.status}</Badge></td>
                      <td>{formatWib(t.completed_at || t.cancelled_at)}</td>
                      <td>
                        <button type="button" className="link-btn" onClick={() => navigate(`petugas-tiket/${t.ticket_id}`)}>
                          Detail
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </>
    );
  } else if (pageKey === "petugas-notifikasi") {
    body = (
      <div className="narrow">
        <div className="page-head"><div><h1>Notifikasi</h1></div></div>
        {notes.length === 0 ? (
          <StateNotice title="Belum ada notifikasi" message="Pemberitahuan tawaran tiket dan balasan pemohon akan tampil di sini." />
        ) : (
          notes.map((n) => (
            <button
              key={n.notification_id}
              type="button"
              className={`note-card ${n.read_at ? "" : "unread"}`}
              onClick={() => markRead(n)}
            >
              <div>
                <strong>{eventLabel(n.event_type)} — Tiket #{n.ticket_id}</strong>
                <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>{formatWib(n.created_at)}</div>
              </div>
              <Badge tone={n.read_at ? "green" : "amber"}>{n.read_at ? "Dibaca" : "Baru"}</Badge>
            </button>
          ))
        )}
      </div>
    );
  } else {
    body = (
      <>
        <div className="page-head">
          <div>
            <h1>Selamat bekerja, {user?.display_name || user?.login_id || "Petugas"}</h1>
          </div>
        </div>
        <div className="stats-grid">
          <StatCard label="Antrean Eskalasi" value={escalated.length} />
          <StatCard label="Sedang Ditangani" value={mine.length} />
          <StatCard label="Selesai Hari Ini" value={doneToday} />
          <StatCard
            label="Perlu Perhatian"
            value={needsAttention.length}
            hint={needsAttention.length > 0 ? "Balasan pengguna belum dijawab" : undefined}
          />
        </div>

        <section className="card table-card">
          <div style={{ padding: "18px 20px 10px" }} className="card-title-row">
            <div>
              <h3>Antrean eskalasi prioritas</h3>
              <p className="muted" style={{ margin: 0 }}>
                Diurutkan otomatis berdasarkan prioritas, lalu waktu masuk. Prioritas tidak dapat diubah.
              </p>
            </div>
            <button type="button" className="link-btn" onClick={() => navigate("petugas-antrean")}>
              Lihat semua
            </button>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>ID Tiket</th>
                  <th>Pengguna</th>
                  <th>Kategori</th>
                  <th>Subjek</th>
                  <th>Prioritas</th>
                  <th>Diajukan</th>
                  <th>Aksi</th>
                </tr>
              </thead>
              <tbody>
                {escalated.length === 0 ? (
                  <tr>
                    <td colSpan={7} style={{ color: "var(--blue)", fontWeight: 600 }}>
                      Tidak ada tiket yang menunggu petugas
                    </td>
                  </tr>
                ) : (
                  escalated.slice(0, 5).map((t) => {
                    const canAccept = Array.isArray(t.allowed_actions) && t.allowed_actions.includes("accept");
                    return (
                      <tr key={t.ticket_id}>
                        <td><strong>{t.ticket_number}</strong></td>
                        <td>{t.applicant_name || t.program_code || "-"}</td>
                        <td>{t.category_name || `Kategori #${t.category_id}`}</td>
                        <td>{t.subject || String(t.description || "").split("\n")[0].slice(0, 44) || "Ringkasan terbatas"}</td>
                        <td><Badge tone={priorityTone(t.current_priority)}>{t.current_priority}</Badge></td>
                        <td>{formatTimeWib(t.created_at)}</td>
                        <td className="table-actions">
                          <button type="button" className="link-btn" onClick={() => navigate(`petugas-tiket/${t.ticket_id}`)}>
                            Detail
                          </button>
                          <button
                            type="button"
                            className="btn primary sm"
                            disabled={!canAccept}
                            onClick={() => setAcceptTarget(t)}
                          >
                            Ambil
                          </button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </section>

        <div className="grid-2 section-gap">
          <section className="card">
            <h3>Aktivitas penanganan</h3>
            {notes.length === 0 ? (
              <p className="muted">Belum ada aktivitas penanganan.</p>
            ) : (
              notes.slice(0, 5).map((n) => (
                <p key={n.notification_id}>
                  <span className="muted">{formatTimeWib(n.created_at)}</span> · {eventLabel(n.event_type)} (Tiket #{n.ticket_id})
                </p>
              ))
            )}
          </section>
          <section className="card">
            <h3>Beban kerja Anda</h3>
            <p style={{ fontSize: 18, fontWeight: 700, marginBottom: 4 }}>
              {mine.length} tiket sedang ditangani
            </p>
            <p className="muted" style={{ marginBottom: 14 }}>
              HIGH: {workload.HIGH} · MEDIUM: {workload.MEDIUM} · LOW: {workload.LOW}
            </p>
            <button type="button" className="btn secondary" onClick={() => navigate("petugas-ditangani")}>
              Buka tiket ditangani
            </button>
          </section>
        </div>
      </>
    );
  }

  return (
    <AppShell
      title={titleMap[pageKey] || "Dashboard Petugas"}
      menu={MENU}
      activeKey={pageKey}
      onNavigate={navigate}
      notificationRoute="petugas-notifikasi"
      profileRoute="petugas-profil"
    >
      {body}
      {acceptTarget && (
        <ConfirmModal
          title={`Ambil tiket ${acceptTarget.ticket_number}?`}
          message="Posisi antrean diperiksa ulang. Status akan menjadi HUMAN_PROCESSING."
          confirmLabel="Ambil tiket"
          cancelLabel="Batal"
          busy={busy}
          onConfirm={confirmAccept}
          onCancel={() => setAcceptTarget(null)}
        />
      )}
    </AppShell>
  );
}
