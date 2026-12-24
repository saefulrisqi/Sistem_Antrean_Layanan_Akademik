import { useCallback, useEffect, useState } from "react";
import { usePortal } from "../../contracts/PortalContext";
import {
  eventLabel,
  formatTimeWib,
  formatWib,
  PRIORITY_LABELS,
  priorityTone,
  STATUS_LABELS,
  statusTone,
} from "../../utils/format";
import { Badge, ConfirmModal, Modal, StateNotice } from "../../components/ui/Primitives";
import TicketChat from "../../components/ticket/TicketChat";

export default function ApplicantTicketDetail({ ticketId, services = [], summary, onBack, onChanged }) {
  const { adapter, user, notify } = usePortal();
  const [ticket, setTicket] = useState(null);
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const [editOpen, setEditOpen] = useState(false);
  const [editDesc, setEditDesc] = useState("");
  const [cancelOpen, setCancelOpen] = useState(false);
  const [escalateOpen, setEscalateOpen] = useState(false);
  const [escalateReason, setEscalateReason] = useState("");
  const [reopenOpen, setReopenOpen] = useState(false);
  const [reopenReason, setReopenReason] = useState("");
  const [ratingOpen, setRatingOpen] = useState(false);
  const [score, setScore] = useState(5);
  const [comment, setComment] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      const [detail, msgs] = await Promise.all([
        adapter.ticketDetail(ticketId),
        adapter.ticketMessages(ticketId).catch(() => []),
      ]);
      setTicket(detail);
      setMessages(msgs);
      setEditDesc(detail.description || "");
      if (detail.rating) {
        setScore(detail.rating.score || 5);
        setComment(detail.rating.comment || "");
      }
    } catch (err) {
      setError(err.message || "Gagal memuat detail tiket.");
    } finally {
      setLoading(false);
    }
  }, [adapter, ticketId]);

  useEffect(() => {
    load();
  }, [load]);

  async function runAction(fn, successMsg, closeModal) {
    setBusy(true);
    setError("");
    try {
      await fn();
      closeModal?.();
      notify(successMsg, "success");
      await load();
      await onChanged?.();
      return true;
    } catch (err) {
      setError(err.message || "Tindakan gagal diproses.");
      return false;
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <StateNotice title="Memuat detail tiket..." message="Mohon tunggu sebentar." />;
  if (!ticket) {
    return (
      <StateNotice
        tone="error"
        message={error || "Tiket tidak ditemukan."}
        action={<button type="button" className="btn outline sm" onClick={onBack}>← Kembali</button>}
      />
    );
  }

  const svc = services.find((s) => s.service_id === ticket.service_id);
  const actions = ticket.allowed_actions || [];
  const position = summary?.positions?.[String(ticket.ticket_id)] ?? ticket.position ?? null;
  const est = ticket.estimated_wait ?? summary?.estimates?.[String(ticket.ticket_id)] ?? null;
  const aiMsg = [...messages].reverse().find((m) => m.source === "AI" || m.source === "TEMPLATE");
  const lastOfficerMsg = [...messages].reverse().find((m) => m.sender_role === "OFFICER");

  return (
    <div>
      <button type="button" className="btn outline sm" onClick={onBack} style={{ marginBottom: 12 }}>
        ← Kembali
      </button>
      {error && <div className="alert error" role="alert">{error}</div>}

      <div className="row-wrap" style={{ marginBottom: 16 }}>
        <h1>
          {ticket.ticket_number} {String(ticket.description || "").split("\n")[0].slice(0, 64)}
        </h1>
        <Badge tone={priorityTone(ticket.current_priority)}>
          Prioritas {PRIORITY_LABELS[ticket.current_priority] || ticket.current_priority}
        </Badge>
        <Badge tone={statusTone(ticket.status)}>
          {STATUS_LABELS[ticket.status] || ticket.status}
        </Badge>
      </div>

      <div className="grid-detail">
        <div className="form-stack">
          <section className="card">
            <h3>Informasi pengajuan</h3>
            <p style={{ whiteSpace: "pre-wrap" }}>{ticket.description}</p>
            <p className="muted">
              Kategori: {svc?.category_name || `Kategori #${ticket.category_id}`} • {svc?.name || `Layanan #${ticket.service_id}`}
            </p>
            <p className="muted">Diajukan: {formatWib(ticket.created_at)}</p>
            <p className="muted">
              Lampiran:{" "}
              {ticket.attachments?.length
                ? ticket.attachments.map((a, i) => (
                    <span key={a.attachment_id}>
                      {i > 0 ? ", " : ""}
                      <a href={adapter.attachmentUrl(a.attachment_id)} target="_blank" rel="noreferrer">
                        {a.filename}
                      </a>
                    </span>
                  ))
                : "-"}
            </p>

            {actions.includes("edit") && (
              <div className="form-group" style={{ marginTop: 12 }}>
                <label htmlFor="add-att">Tambah lampiran (saat status Menunggu — dihitung sebagai edit)</label>
                <input
                  id="add-att"
                  type="file"
                  accept=".pdf,.jpg,.jpeg,.png"
                  disabled={busy}
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (!file) return;
                    runAction(
                      () => adapter.uploadAttachment(ticket.ticket_id, ticket.version, file),
                      "Lampiran berhasil ditambahkan. Waktu aging direset."
                    );
                    e.target.value = "";
                  }}
                />
              </div>
            )}

            <div className="row-wrap" style={{ marginTop: 14 }}>
              {actions.includes("edit") && (
                <button type="button" className="btn secondary" onClick={() => setEditOpen(true)}>
                  Edit pengajuan
                </button>
              )}
              {actions.includes("cancel") && (
                <button type="button" className="btn danger" onClick={() => setCancelOpen(true)}>
                  Batalkan tiket
                </button>
              )}
              {actions.includes("reopen") && (
                <button type="button" className="btn outline blue" onClick={() => setReopenOpen(true)}>
                  Buka kembali tiket
                </button>
              )}
            </div>
          </section>

          {aiMsg && (
            <section className="card">
              <h3>Tanggapan AI</h3>
              <p style={{ whiteSpace: "pre-wrap" }}>{aiMsg.body}</p>
              {(actions.includes("resolve") || actions.includes("escalate")) && (
                <div className="row-wrap" style={{ marginTop: 12 }}>
                  {actions.includes("resolve") && (
                    <button
                      type="button"
                      className="btn primary"
                      disabled={busy}
                      onClick={() =>
                        runAction(
                          () => adapter.resolveTicket(ticket.ticket_id, ticket.version),
                          "Tiket diselesaikan dan kuota dikembalikan."
                        )
                      }
                    >
                      Masalah selesai
                    </button>
                  )}
                  {actions.includes("escalate") && (
                    <button type="button" className="btn secondary" disabled={busy} onClick={() => setEscalateOpen(true)}>
                      Minta bantuan petugas
                    </button>
                  )}
                </div>
              )}
            </section>
          )}

          {ticket.status === "COMPLETED" && lastOfficerMsg && (
            <section className="card">
              <h3>Tanggapan petugas</h3>
              <p style={{ whiteSpace: "pre-wrap" }}>{lastOfficerMsg.body}</p>
              {actions.includes("rate") && (
                <div className="row-wrap" style={{ marginTop: 12 }}>
                  <button type="button" className="btn primary" onClick={() => setRatingOpen(true)}>
                    {ticket.rating ? "Ubah umpan balik" : "Berikan umpan balik"}
                  </button>
                  {ticket.rating && <span className="muted">Nilai saat ini: {"★".repeat(ticket.rating.score)} ({ticket.rating.score}/5)</span>}
                </div>
              )}
            </section>
          )}

          {(ticket.status === "HUMAN_PROCESSING" || (messages.length > 0 && ticket.status !== "AI_RESPONDED")) && (
            <section className="card">
              <h3>Percakapan dengan petugas</h3>
              <TicketChat
                messages={messages}
                currentUserId={user?.user_id}
                canSend={actions.includes("message")}
                busy={busy}
                onSend={(body) =>
                  runAction(
                    () => adapter.sendMessage(ticket.ticket_id, body),
                    "Pesan terkirim."
                  )
                }
              />
            </section>
          )}
        </div>

        <aside className="card">
          <h3>Status layanan</h3>
          {ticket.status === "WAITING" && (
            <div style={{ marginBottom: 14 }}>
              <span className="muted">Posisi antrean</span>
              <div className="big-number">{position ?? "-"}</div>
              <div className="muted" style={{ fontWeight: 600 }}>
                {est != null ? `Estimasi tunggu ± ${est} menit` : "Estimasi belum tersedia"}
              </div>
            </div>
          )}
          <p className="muted">
            Ditangani:{" "}
            {ticket.assigned_agent
              ? `Agen AI #${ticket.assigned_agent}`
              : ticket.assigned_officer
                ? `Petugas #${ticket.assigned_officer}`
                : ticket.status === "WAITING"
                  ? "Menunggu agen AI"
                  : ticket.status === "ESCALATED"
                    ? "Menunggu petugas"
                    : ticket.status === "COMPLETED"
                      ? `Selesai (${formatWib(ticket.completed_at)})`
                      : "-"}
          </p>
          <h3 style={{ marginTop: 14 }}>Riwayat status</h3>
          <div className="timeline">
            {(ticket.status_history || []).length === 0 ? (
              <span className="muted">Belum ada perubahan status tercatat.</span>
            ) : (
              ticket.status_history.map((h, i) => (
                <div key={`${h.created_at}-${i}`} className="timeline-item">
                  <span className="timeline-time">{formatTimeWib(h.created_at)}</span>
                  <span>{eventLabel(h.action || h.status)}</span>
                </div>
              ))
            )}
          </div>
          {ticket.status === "COMPLETED" && actions.includes("rate") && !lastOfficerMsg && (
            <button type="button" className="btn primary sm" style={{ marginTop: 16 }} onClick={() => setRatingOpen(true)}>
              {ticket.rating ? "Ubah umpan balik" : "Berikan umpan balik"}
            </button>
          )}
        </aside>
      </div>

      {editOpen && (
        <Modal title="Edit pengajuan" onClose={() => setEditOpen(false)}>
          <form
            className="form-stack"
            onSubmit={(e) => {
              e.preventDefault();
              runAction(
                () => adapter.editTicket(ticket.ticket_id, { version: ticket.version, description: editDesc.trim() }),
                "Pengajuan diperbarui. Waktu aging direset.",
                () => setEditOpen(false)
              );
            }}
          >
            <div className="form-group">
              <label htmlFor="edit-desc">Deskripsi permasalahan</label>
              <textarea
                id="edit-desc"
                required
                className="field-input"
                value={editDesc}
                onChange={(e) => setEditDesc(e.target.value)}
              />
            </div>
            <div className="alert warn" style={{ marginBottom: 0 }}>
              Menyimpan perubahan akan mereset waktu Aging dan memindahkan tiket ke belakang antrean pada tingkat prioritasnya.
            </div>
            <div className="modal-actions">
              <button type="button" className="btn outline" onClick={() => setEditOpen(false)}>Batal</button>
              <button type="submit" className="btn primary" disabled={busy || !editDesc.trim()}>
                {busy ? "Menyimpan..." : "Simpan"}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {cancelOpen && (
        <ConfirmModal
          title={`Batalkan tiket ${ticket.ticket_number}?`}
          message="Tiket akan keluar dari antrean dan satu kuota aktif akan dikembalikan."
          confirmLabel="Ya, batalkan"
          cancelLabel="Kembali"
          danger
          busy={busy}
          onConfirm={() =>
            runAction(
              () => adapter.cancelTicket(ticket.ticket_id, ticket.version),
              "Tiket dibatalkan.",
              () => setCancelOpen(false)
            )
          }
          onCancel={() => setCancelOpen(false)}
        />
      )}

      {escalateOpen && (
        <Modal title="Minta bantuan petugas" onClose={() => setEscalateOpen(false)}>
          <form
            className="form-stack"
            onSubmit={(e) => {
              e.preventDefault();
              runAction(
                () => adapter.escalateTicket(ticket.ticket_id, ticket.version, escalateReason.trim()),
                "Tiket diteruskan ke petugas.",
                () => setEscalateOpen(false)
              );
            }}
          >
            <div className="form-group">
              <label htmlFor="esc-reason">Alasan membutuhkan petugas (opsional)</label>
              <textarea
                id="esc-reason"
                className="field-input"
                placeholder="Jelaskan bagian yang belum terselesaikan"
                value={escalateReason}
                onChange={(e) => setEscalateReason(e.target.value)}
              />
            </div>
            <div className="modal-actions">
              <button type="button" className="btn outline" onClick={() => setEscalateOpen(false)}>Batal</button>
              <button type="submit" className="btn primary" disabled={busy}>Teruskan ke petugas</button>
            </div>
          </form>
        </Modal>
      )}

      {reopenOpen && (
        <Modal title="Buka kembali tiket" onClose={() => setReopenOpen(false)}>
          <form
            className="form-stack"
            onSubmit={(e) => {
              e.preventDefault();
              runAction(
                () => adapter.reopenTicket(ticket.ticket_id, ticket.version, reopenReason.trim()),
                "Tiket dibuka kembali dan diteruskan ke petugas.",
                () => setReopenOpen(false)
              );
            }}
          >
            <div className="form-group">
              <label htmlFor="reopen-reason">Alasan pembukaan kembali *</label>
              <textarea
                id="reopen-reason"
                required
                className="field-input"
                value={reopenReason}
                onChange={(e) => setReopenReason(e.target.value)}
              />
            </div>
            <div className="modal-actions">
              <button type="button" className="btn outline" onClick={() => setReopenOpen(false)}>Batal</button>
              <button type="submit" className="btn primary" disabled={busy || !reopenReason.trim()}>Buka kembali</button>
            </div>
          </form>
        </Modal>
      )}

      {ratingOpen && (
        <Modal title="Umpan balik" onClose={() => setRatingOpen(false)}>
          <form
            className="form-stack"
            onSubmit={(e) => {
              e.preventDefault();
              runAction(
                () => adapter.rateTicket(ticket.ticket_id, score, comment.trim()),
                "Terima kasih atas umpan balik Anda.",
                () => setRatingOpen(false)
              );
            }}
          >
            <div className="form-group">
              <label>Penilaian</label>
              <div className="star-row" role="radiogroup" aria-label="Skor penilaian 1 sampai 5">
                {[1, 2, 3, 4, 5].map((n) => (
                  <button
                    key={n}
                    type="button"
                    aria-label={`${n} bintang`}
                    className={`star-btn ${n <= score ? "on" : ""}`}
                    onClick={() => setScore(n)}
                  >
                    ★
                  </button>
                ))}
              </div>
            </div>
            <div className="form-group">
              <label htmlFor="rate-comment">Komentar (opsional)</label>
              <textarea
                id="rate-comment"
                className="field-input"
                value={comment}
                onChange={(e) => setComment(e.target.value)}
              />
            </div>
            <div className="modal-actions">
              <button type="button" className="btn outline" onClick={() => setRatingOpen(false)}>Batal</button>
              <button type="submit" className="btn primary" disabled={busy}>Kirim</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
