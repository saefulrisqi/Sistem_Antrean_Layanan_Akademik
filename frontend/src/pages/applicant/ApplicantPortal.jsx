import { useCallback, useEffect, useMemo, useState } from "react";
import { usePortal } from "../../contracts/PortalContext";
import {
  eventLabel,
  formatWib,
  PRIORITY_LABELS,
  priorityTone,
  STATUS_LABELS,
  statusTone,
} from "../../utils/format";
import { Icons } from "../../components/ui/Icons";
import { Badge, StatCard, StateNotice } from "../../components/ui/Primitives";
import AppShell from "../../components/navigation/AppShell";
import ProfilePage from "../shared/ProfilePage";
import SubmissionPage from "./SubmissionPage";
import ApplicantTicketDetail from "./ApplicantTicketDetail";

function buildMenu(isLecturer) {
  const items = [
    { key: "dashboard", route: "dashboard", label: "Dashboard", icon: Icons.Dashboard },
    { key: "pengajuan", route: "pengajuan", label: "Buat Pengajuan", icon: Icons.Plus },
    { key: "tiket", route: "tiket", label: "Tiket Saya", icon: Icons.Ticket },
    { key: "antrean", route: "antrean", label: "Antrean", icon: Icons.Queue },
    { key: "riwayat", route: "riwayat", label: "Riwayat", icon: Icons.History },
    { key: "notifikasi", route: "notifikasi", label: "Notifikasi", icon: Icons.Bell },
  ];
  if (!isLecturer) {
    items.push({ key: "profil", route: "profil", label: "Profil", icon: Icons.User });
  }
  return items;
}

export default function ApplicantPortal({ route, ticketId }) {
  const { adapter, user, navigate, refreshUnread, refreshUser } = usePortal();
  const isLecturer = user?.role_code === "LECTURER";
  const menu = useMemo(() => buildMenu(isLecturer), [isLecturer]);

  const [tickets, setTickets] = useState([]);
  const [services, setServices] = useState([]);
  const [notes, setNotes] = useState([]);
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [catFilter, setCatFilter] = useState("");
  const [periodFilter, setPeriodFilter] = useState("");

  const loadAll = useCallback(async () => {
    setError("");
    try {
      const [tList, sList, nList, sum] = await Promise.all([
        adapter.tickets("all"),
        adapter.services(),
        adapter.notifications(false),
        isLecturer ? Promise.resolve(null) : adapter.studentSummary(),
      ]);
      setTickets(tList);
      setServices(sList);
      setNotes(nList);
      setSummary(sum);
    } catch (err) {
      setError(err.message || "Gagal memuat data portal.");
    } finally {
      setLoading(false);
    }
  }, [adapter, isLecturer]);

  useEffect(() => {
    loadAll();
  }, [loadAll, route]);

  const svcMap = useMemo(
    () => Object.fromEntries(services.map((s) => [s.service_id, s])),
    [services]
  );

  const enriched = useMemo(
    () =>
      tickets.map((t) => {
        const svc = svcMap[t.service_id];
        const key = String(t.ticket_id);
        return {
          ...t,
          serviceName: svc?.name || `Layanan #${t.service_id}`,
          categoryName: svc?.category_name || `Kategori #${t.category_id}`,
          position: summary?.positions?.[key] ?? t.position ?? null,
          estimatedWait: t.estimated_wait ?? summary?.estimates?.[key] ?? null,
        };
      }),
    [tickets, svcMap, summary]
  );

  const activeTickets = enriched.filter((t) => t.status !== "COMPLETED" && t.status !== "CANCELLED");
  const historyTickets = enriched.filter((t) => t.status === "COMPLETED" || t.status === "CANCELLED");
  const waitingCount = activeTickets.filter((t) => t.status === "WAITING" || t.status === "ESCALATED").length;
  const processingCount = activeTickets.filter((t) =>
    ["AI_PROCESSING", "AI_RESPONDED", "HUMAN_PROCESSING"].includes(t.status)
  ).length;
  const completedCount = summary?.completed ?? historyTickets.filter((t) => t.status === "COMPLETED").length;

  const categories = useMemo(
    () => [...new Set(services.map((s) => s.category_name).filter(Boolean))],
    [services]
  );

  const filteredTickets = enriched.filter((t) => {
    const q = search.trim().toLowerCase();
    const matchQ =
      !q ||
      `${t.ticket_number} ${t.description} ${t.serviceName} ${t.categoryName}`
        .toLowerCase()
        .includes(q);
    const matchS = !statusFilter || t.status === statusFilter;
    const matchC = !catFilter || t.categoryName === catFilter;
    return matchQ && matchS && matchC;
  });

  const filteredHistory = historyTickets.filter((t) => {
    const q = search.trim().toLowerCase();
    const matchQ = !q || `${t.ticket_number} ${t.description} ${t.serviceName}`.toLowerCase().includes(q);
    const matchP = !periodFilter || String(t.created_at || "").startsWith(periodFilter);
    return matchQ && matchP;
  });

  const pageKey =
    route === "tiket" && ticketId
      ? "tiket"
      : menu.some((m) => m.key === route) || route === "profil"
        ? route
        : "dashboard";

  const titleMap = {
    dashboard: "Dashboard",
    pengajuan: "Buat Pengajuan",
    tiket: ticketId ? "Detail Tiket" : "Tiket Saya",
    antrean: "Antrean",
    riwayat: isLecturer ? "Riwayat" : "Riwayat Tiket Saya",
    notifikasi: "Notifikasi",
    profil: "Profil",
  };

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
        /* Tetap arahkan ke tiket bila penandaan baca gagal sementara. */
      }
    }
    if (n.ticket_id) navigate(`tiket/${n.ticket_id}`);
  }

  let body;
  if (pageKey === "profil") {
    body = <ProfilePage onBack={() => navigate("dashboard")} />;
  } else if (pageKey === "pengajuan") {
    body = (
      <SubmissionPage
        services={services}
        activeTickets={activeTickets}
        quotaLimit={user?.quota_limit || 3}
        onBack={() => navigate("dashboard")}
        onCreated={async (created) => {
          await Promise.all([loadAll(), refreshUser(), refreshUnread()]);
          navigate(`tiket/${created.ticket_id}`);
        }}
      />
    );
  } else if (route === "tiket" && ticketId) {
    body = (
      <ApplicantTicketDetail
        ticketId={ticketId}
        services={services}
        summary={summary}
        onBack={() => navigate("tiket")}
        onChanged={async () => {
          await Promise.all([loadAll(), refreshUser(), refreshUnread()]);
        }}
      />
    );
  } else if (loading) {
    body = <StateNotice title="Memuat data..." message="Mengambil data tiket dan antrean terbaru." />;
  } else if (error) {
    body = (
      <StateNotice
        tone="error"
        message={error}
        action={<button type="button" className="btn outline sm" onClick={loadAll}>Coba lagi</button>}
      />
    );
  } else if (pageKey === "tiket") {
    body = (
      <>
        <div className="page-head">
          <div>
            <h1>Tiket Saya</h1>
            <p className="muted">Kelola dan pantau seluruh pengajuan layanan Anda.</p>
          </div>
          <button type="button" className="btn primary" onClick={() => navigate("pengajuan")}>
            + Buat Pengajuan
          </button>
        </div>
        <div className="toolbar">
          <input
            className="field-input"
            placeholder="Cari nomor tiket atau deskripsi..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <select className="field-input" aria-label="Filter status" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">Semua status</option>
            {Object.entries(STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <select className="field-input" aria-label="Filter kategori" value={catFilter} onChange={(e) => setCatFilter(e.target.value)}>
            <option value="">Semua kategori</option>
            {categories.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </div>
        {filteredTickets.length === 0 ? (
          <StateNotice
            title="Belum ada tiket."
            message={enriched.length ? "Tidak ada tiket yang cocok dengan filter pencarian." : "Buat pengajuan pertama Anda untuk memulai layanan."}
            action={<button type="button" className="btn primary sm" onClick={() => navigate("pengajuan")}>+ Buat Pengajuan</button>}
          />
        ) : (
          <div className="card table-card">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Nomor</th>
                    <th>Subjek</th>
                    <th>Kategori</th>
                    <th>Tanggal</th>
                    <th>Prioritas</th>
                    <th>Status</th>
                    <th>Aksi</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredTickets.map((t) => (
                    <tr key={t.ticket_id}>
                      <td><strong>{t.ticket_number}</strong></td>
                      <td>{String(t.description || "").split("\n")[0].slice(0, 64)}</td>
                      <td>{t.categoryName}</td>
                      <td>{formatWib(t.created_at, { dateStyle: "short", timeStyle: undefined })}</td>
                      <td><Badge tone={priorityTone(t.current_priority)}>{t.current_priority}</Badge></td>
                      <td><Badge tone={statusTone(t.status)}>{t.status}</Badge></td>
                      <td>
                        <button type="button" className="link-btn" onClick={() => navigate(`tiket/${t.ticket_id}`)}>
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
  } else if (pageKey === "antrean") {
    body = (
      <>
        <div className="page-head">
          <div>
            <h1>Antrean</h1>
            <p className="muted">Antrean dikelola otomatis menggunakan Priority Queue berdasarkan prioritas dan waktu masuk.</p>
          </div>
        </div>
        <div className="alert info">
          {summary?.open === false
            ? "Layanan sedang di luar jam operasional (Asia/Jakarta). Aging dijeda hingga jam buka berikutnya."
            : "Zona waktu operasional: Asia/Jakarta (WIB). Aging menaikkan prioritas setiap 180 menit operasional."}
        </div>
        {activeTickets.length === 0 ? (
          <StateNotice title="Tidak ada tiket dalam antrean." message="Belum ada pengajuan aktif saat ini." />
        ) : (
          <div className="card table-card">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Nomor</th>
                    <th>Status</th>
                    <th>Posisi</th>
                    <th>Prioritas</th>
                    <th>Estimasi</th>
                    <th>Penanganan</th>
                    <th>Aksi</th>
                  </tr>
                </thead>
                <tbody>
                  {activeTickets.map((t) => (
                    <tr key={t.ticket_id}>
                      <td><strong>{t.ticket_number}</strong></td>
                      <td><Badge tone={statusTone(t.status)}>{t.status}</Badge></td>
                      <td>{t.position != null ? t.position : "-"}</td>
                      <td><Badge tone={priorityTone(t.current_priority)}>{t.current_priority}</Badge></td>
                      <td>{t.estimatedWait != null ? `± ${t.estimatedWait} menit` : "-"}</td>
                      <td>
                        {t.assigned_agent
                          ? `Agen AI #${t.assigned_agent}`
                          : t.assigned_officer
                            ? `Petugas #${t.assigned_officer}`
                            : t.status === "WAITING"
                              ? "Menunggu agen AI"
                              : t.status === "ESCALATED"
                                ? "Menunggu petugas"
                                : "-"}
                      </td>
                      <td>
                        <button type="button" className="link-btn" onClick={() => navigate(`tiket/${t.ticket_id}`)}>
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
  } else if (pageKey === "riwayat") {
    body = (
      <>
        <div className="page-head">
          <div>
            <button type="button" className="btn outline sm" onClick={() => navigate("dashboard")} style={{ marginBottom: 10 }}>
              ← Kembali
            </button>
            <h1>{isLecturer ? "Riwayat" : "Riwayat Tiket Saya"}</h1>
          </div>
        </div>
        <div className="toolbar">
          <input
            className="field-input"
            placeholder="Nomor atau judul..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <input
            type="month"
            className="field-input"
            aria-label="Filter periode"
            value={periodFilter}
            onChange={(e) => setPeriodFilter(e.target.value)}
          />
        </div>
        {filteredHistory.length === 0 ? (
          <StateNotice title="Belum ada riwayat tiket." message="Tiket yang sudah selesai atau dibatalkan akan tampil di sini." />
        ) : isLecturer ? (
          <div className="card table-card">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Nomor</th>
                    <th>Subjek</th>
                    <th>Kategori</th>
                    <th>Diajukan</th>
                    <th>Selesai</th>
                    <th>Status</th>
                    <th>Aksi</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredHistory.map((t) => (
                    <tr key={t.ticket_id}>
                      <td><strong>{t.ticket_number}</strong></td>
                      <td>{String(t.description || "").split("\n")[0].slice(0, 60)}</td>
                      <td>{t.categoryName}</td>
                      <td>{formatWib(t.created_at, { dateStyle: "short", timeStyle: undefined })}</td>
                      <td>{t.completed_at ? formatWib(t.completed_at, { dateStyle: "short", timeStyle: undefined }) : "-"}</td>
                      <td><Badge tone={statusTone(t.status)}>{t.status}</Badge></td>
                      <td>
                        <button type="button" className="link-btn" onClick={() => navigate(`tiket/${t.ticket_id}`)}>
                          Detail
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : (
          filteredHistory.map((t) => (
            <section
              key={t.ticket_id}
              className="card narrow"
              style={{ cursor: "pointer" }}
              onClick={() => navigate(`tiket/${t.ticket_id}`)}
            >
              <div className="card-title-row">
                <h2>Tiket {t.ticket_number}</h2>
                <Badge tone={statusTone(t.status)}>{STATUS_LABELS[t.status] || t.status}</Badge>
              </div>
              <p>Kategori: {t.categoryName}</p>
              <p>Jenis: {t.serviceName}</p>
              <p>Diajukan: {formatWib(t.created_at)}</p>
              <p className="muted">Lampiran: {t.attachments?.length ? `${t.attachments.length} berkas` : "-"}</p>
            </section>
          ))
        )}
      </>
    );
  } else if (pageKey === "notifikasi") {
    body = (
      <div className="narrow">
        <div className="page-head">
          <div>
            <button type="button" className="btn outline sm" onClick={() => navigate("dashboard")} style={{ marginBottom: 10 }}>
              ← Kembali
            </button>
            <h1>Notifikasi</h1>
          </div>
        </div>
        {notes.length === 0 ? (
          <StateNotice title="Belum ada notifikasi." message="Pembaruan tiket dan antrean Anda akan muncul di sini." />
        ) : (
          notes.map((n) => (
            <button
              key={n.notification_id}
              type="button"
              className={`note-card ${n.read_at ? "" : "unread"}`}
              onClick={() => markRead(n)}
            >
              <div>
                <strong style={{ display: "block", marginBottom: 4 }}>
                  {n.read_at ? "○ " : "● "}
                  {eventLabel(n.event_type)}
                </strong>
                <div className="muted">Tiket #{n.ticket_id}</div>
                <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>{formatWib(n.created_at)}</div>
              </div>
              <Badge tone={n.read_at ? "green" : "amber"}>{n.read_at ? "Dibaca" : "Baru"}</Badge>
            </button>
          ))
        )}
      </div>
    );
  } else {
    // Dashboard
    const top = activeTickets[0];
    body = (
      <>
        <div className="page-head">
          <div>
            <h1>Selamat datang, {user?.display_name || user?.login_id || "Pengguna"}</h1>
            <p className="muted">
              {summary
                ? summary.open
                  ? "Layanan sedang buka (Asia/Jakarta)."
                  : "Layanan sedang tutup (Asia/Jakarta)."
                : `Kuota tiket aktif: ${activeTickets.length} / ${user?.quota_limit || 3}`}
            </p>
          </div>
          <button type="button" className="btn primary" onClick={() => navigate("pengajuan")}>
            + Buat Pengajuan
          </button>
        </div>

        <div className="stats-grid">
          <StatCard label="Tiket aktif" value={user?.active_count ?? activeTickets.length} />
          <StatCard label="Menunggu" value={waitingCount} />
          <StatCard label="Diproses" value={processingCount} />
          <StatCard label="Selesai" value={completedCount} />
        </div>

        <section className="card">
          <h2>{isLecturer ? "Ringkasan antrean" : "Antrean saat ini"}</h2>
          {top ? (
            <>
              <div className="row-wrap" style={{ marginBottom: 8 }}>
                <span className="big-number">{top.ticket_number}</span>
                <Badge tone={priorityTone(top.current_priority)}>
                  Prioritas {PRIORITY_LABELS[top.current_priority] || top.current_priority}
                </Badge>
                <Badge tone={statusTone(top.status)}>
                  {STATUS_LABELS[top.status] || top.status}
                </Badge>
              </div>
              <p className="muted" style={{ marginBottom: 14 }}>
                {top.position != null ? `Posisi ke-${top.position} • ` : ""}
                {top.estimatedWait != null ? `Estimasi tunggu ± ${top.estimatedWait} menit • ` : ""}
                {top.serviceName}
              </p>
              <button
                type="button"
                className="btn secondary"
                onClick={() => navigate(isLecturer ? "antrean" : `tiket/${top.ticket_id}`)}
              >
                {isLecturer ? "Pantau antrean" : "Lihat detail tiket"}
              </button>
            </>
          ) : (
            <p className="muted">Belum ada tiket aktif saat ini.</p>
          )}
        </section>

        {isLecturer ? (
          <section className="card section-gap table-card" style={{ padding: 0 }}>
            <div style={{ padding: "16px 20px 8px" }}>
              <h3>Pengajuan terbaru</h3>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Nomor</th>
                    <th>Subjek</th>
                    <th>Prioritas</th>
                    <th>Status</th>
                    <th>Aksi</th>
                  </tr>
                </thead>
                <tbody>
                  {enriched.length === 0 ? (
                    <tr><td colSpan={5} className="muted">Belum ada pengajuan.</td></tr>
                  ) : (
                    enriched.slice(0, 5).map((t) => (
                      <tr key={t.ticket_id}>
                        <td><strong>{t.ticket_number}</strong></td>
                        <td>{String(t.description || "").split("\n")[0].slice(0, 60)}</td>
                        <td><Badge tone={priorityTone(t.current_priority)}>{t.current_priority}</Badge></td>
                        <td><Badge tone={statusTone(t.status)}>{t.status}</Badge></td>
                        <td>
                          <button type="button" className="link-btn" onClick={() => navigate(`tiket/${t.ticket_id}`)}>
                            Detail
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        ) : (
          <section className="card">
            <h3>Aktivitas terbaru</h3>
            {notes.length === 0 ? (
              <p className="muted">Belum ada aktivitas terbaru.</p>
            ) : (
              notes.slice(0, 5).map((n) => (
                <p key={n.notification_id}>
                  Tiket #{n.ticket_id} • {eventLabel(n.event_type)} • <span className="muted">{formatWib(n.created_at)}</span>
                </p>
              ))
            )}
          </section>
        )}
      </>
    );
  }

  return (
    <AppShell
      title={titleMap[pageKey] || "QDEMIC"}
      menu={menu}
      activeKey={pageKey}
      onNavigate={navigate}
      notificationRoute="notifikasi"
      profileRoute="profil"
      showSidebarLogout={isLecturer}
    >
      {body}
    </AppShell>
  );
}
