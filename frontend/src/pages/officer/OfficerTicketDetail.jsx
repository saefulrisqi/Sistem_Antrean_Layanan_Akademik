import { useCallback, useEffect, useState } from "react";
import { usePortal } from "../../contracts/PortalContext";
import { formatWib, priorityTone, statusTone } from "../../utils/format";
import { Badge, ConfirmModal, Modal, StateNotice } from "../../components/ui/Primitives";
import TicketChat from "../../components/ticket/TicketChat";

export default function OfficerTicketDetail({ ticketId, onBack, onChanged }) {
  const { adapter, user, notify } = usePortal();
  const [ticket, setTicket] = useState(null);
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const [acceptOpen, setAcceptOpen] = useState(false);
  const [completeOpen, setCompleteOpen] = useState(false);
  const [summary, setSummary] = useState("");
  const [transferOpen, setTransferOpen] = useState(false);
  const [targetOfficer, setTargetOfficer] = useState("");
  const [transferReason, setTransferReason] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      const [detail, msgs] = await Promise.all([
        adapter.ticketDetail(ticketId),
        adapter.ticketMessages(ticketId).catch(() => []),
      ]);
      setTicket(detail);
      setMessages(msgs);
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
      setError(err.message || "Aksi gagal diproses.");
      return false;
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <StateNotice title="Memuat detail tiket..." message="Mohon tunggu." />;
  if (!ticket) {
    return (
      <StateNotice
        tone="error"
        message={error || "Tiket tidak ditemukan atau belum ditugaskan kepada Anda."}
        action={<button type="button" className="btn outline sm" onClick={onBack}>← Kembali</button>}
      />
    );
  }

  const actions = ticket.allowed_actions || [];
  const hasOfficerReply = messages.some((m) => m.sender_role === "OFFICER");
  const lastHumanMsg = [...messages].reverse().find((m) => m.source !== "SYSTEM" && m.source !== "AI" && m.source !== "TEMPLATE");
  const waitingForOfficerReply = lastHumanMsg && lastHumanMsg.sender_id !== user?.user_id;
  const canComplete = actions.includes("complete") && hasOfficerReply && !waitingForOfficerReply;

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
        <Badge tone={priorityTone(ticket.current_priority)}>{ticket.current_priority}</Badge>
        <Badge tone={statusTone(ticket.status)}>{ticket.status}</Badge>
        {waitingForOfficerReply && ticket.status === "HUMAN_PROCESSING" && (
          <Badge tone="amber">Perlu Perhatian</Badge>
        )}
      </div>

      <div className="grid-detail">
        <div className="form-stack">
          <section className="card">
            <h3>Deskripsi permasalahan</h3>
            <p style={{ whiteSpace: "pre-wrap" }}>{ticket.description || "Ringkasan terbatas hingga tiket diambil."}</p>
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
                : "Tidak ada lampiran"}
            </p>
          </section>

          <section className="card">
            <h3>Riwayat percakapan</h3>
            <TicketChat
              messages={messages}
              currentUserId={user?.user_id}
              canSend={actions.includes("message")}
              placeholder="Tulis respons untuk pengguna..."
              submitLabel="Kirim respons"
              busy={busy}
              onSend={(body) =>
                runAction(
                  () => adapter.sendMessage(ticket.ticket_id, body),
                  "Respons terkirim kepada pemohon."
                )
              }
            />
          </section>
        </div>

        <aside className="form-stack">
          <section className="card">
            <h3>Alasan eskalasi</h3>
            <p className="muted" style={{ margin: 0 }}>
              {ticket.escalation_reason || "Diteruskan ke petugas untuk verifikasi atau tindakan resmi."}
            </p>
          </section>

          <section className="card">
            <h3>Identitas pengguna</h3>
            <div className="kv-line"><span>ID Pemohon</span><strong>#{ticket.user_id ?? "-"}</strong></div>
            <div className="kv-line"><span>Program Studi</span><strong>{ticket.program_code || "-"}</strong></div>
            <div className="kv-line"><span>Layanan</span><strong>#{ticket.service_id}</strong></div>
          </section>

          <section className="card">
            <h3>Info tiket</h3>
            <div className="kv-line"><span>Diajukan</span><strong>{formatWib(ticket.created_at)}</strong></div>
            <div className="kv-line"><span>Diambil</span><strong>{ticket.started_at ? formatWib(ticket.started_at) : "Belum ditangani"}</strong></div>
            {ticket.completed_at && (
              <div className="kv-line"><span>Selesai</span><strong>{formatWib(ticket.completed_at)}</strong></div>
            )}
            <div className="kv-line"><span>Akses</span><strong>{ticket.status === "COMPLETED" ? "Hanya baca" : "Aktif"}</strong></div>
          </section>

          <section className="card">
            <h3>{ticket.status === "ESCALATED" ? "Tindakan" : ticket.status === "COMPLETED" ? "Ringkasan penyelesaian" : "Penyelesaian"}</h3>
            {ticket.status === "ESCALATED" && (
              <button
                type="button"
                className="btn primary block"
                disabled={!actions.includes("accept") || busy}
                onClick={() => setAcceptOpen(true)}
              >
                Ambil tiket
              </button>
            )}
            {ticket.status === "HUMAN_PROCESSING" && (
              <div className="form-stack">
                <button
                  type="button"
                  className="btn primary block"
                  disabled={!canComplete || busy}
                  onClick={() => setCompleteOpen(true)}
                >
                  Selesaikan tiket
                </button>
                {!canComplete && (
                  <small className="muted">
                    {waitingForOfficerReply
                      ? "Balas pesan terbaru pengguna terlebih dahulu."
                      : "Kirim minimal satu respons terlebih dahulu."}
                  </small>
                )}
                {actions.includes("transfer") && (
                  <button
                    type="button"
                    className="btn outline block"
                    disabled={busy}
                    onClick={() => setTransferOpen(true)}
                  >
                    Transfer ke petugas lain
                  </button>
                )}
              </div>
            )}
            {ticket.status === "COMPLETED" && (
              <p className="muted" style={{ margin: 0 }}>
                {ticket.resolution_summary ||
                  [...messages].reverse().find((m) => m.sender_role === "OFFICER")?.body ||
                  "Tiket telah selesai."}
              </p>
            )}
          </section>
        </aside>
      </div>

      {acceptOpen && (
        <ConfirmModal
          title={`Ambil tiket ${ticket.ticket_number}?`}
          message="Posisi antrean diperiksa ulang. Status menjadi HUMAN_PROCESSING."
          confirmLabel="Ambil tiket"
          cancelLabel="Batal"
          busy={busy}
          onConfirm={() =>
            runAction(
              () => adapter.acceptTicket(ticket.ticket_id, ticket.version),
              `Tiket ${ticket.ticket_number} berhasil diambil.`,
              () => setAcceptOpen(false)
            )
          }
          onCancel={() => setAcceptOpen(false)}
        />
      )}

      {completeOpen && (
        <Modal title="Selesaikan tiket" onClose={() => setCompleteOpen(false)}>
          <form
            className="form-stack"
            onSubmit={(e) => {
              e.preventDefault();
              runAction(
                () => adapter.completeTicket(ticket.ticket_id, ticket.version, summary.trim()),
                "Tiket berhasil diselesaikan dan kuota pemohon dikembalikan.",
                () => setCompleteOpen(false)
              );
            }}
          >
            <div className="form-group">
              <label htmlFor="complete-summary">Ringkasan penyelesaian *</label>
              <textarea
                id="complete-summary"
                required
                className="field-input"
                placeholder="Tuliskan hasil akhir penanganan untuk pemohon"
                value={summary}
                onChange={(e) => setSummary(e.target.value)}
              />
            </div>
            <div className="modal-actions">
              <button type="button" className="btn outline" onClick={() => setCompleteOpen(false)}>Batal</button>
              <button type="submit" className="btn primary" disabled={busy || !summary.trim()}>
                Konfirmasi Selesai
              </button>
            </div>
          </form>
        </Modal>
      )}

      {transferOpen && (
        <Modal title="Transfer tiket ke petugas lain" onClose={() => setTransferOpen(false)}>
          <form
            className="form-stack"
            onSubmit={(e) => {
              e.preventDefault();
              runAction(
                () =>
                  adapter.transferTicket(
                    ticket.ticket_id,
                    ticket.version,
                    Number(targetOfficer),
                    transferReason.trim()
                  ),
                "Tiket berhasil ditransfer.",
                () => setTransferOpen(false)
              );
            }}
          >
            <div className="alert info" style={{ marginBottom: 0 }}>
              Masukkan `officer_id` petugas aktif satu program studi. Backend belum menyediakan endpoint daftar petugas khusus peran OFFICER.
            </div>
            <div className="form-group">
              <label htmlFor="tf-officer">ID Petugas Tujuan *</label>
              <input
                id="tf-officer"
                type="number"
                min="1"
                required
                className="field-input"
                value={targetOfficer}
                onChange={(e) => setTargetOfficer(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label htmlFor="tf-reason">Alasan transfer *</label>
              <textarea
                id="tf-reason"
                required
                className="field-input"
                value={transferReason}
                onChange={(e) => setTransferReason(e.target.value)}
              />
            </div>
            <div className="modal-actions">
              <button type="button" className="btn outline" onClick={() => setTransferOpen(false)}>Batal</button>
              <button type="submit" className="btn primary" disabled={busy || !targetOfficer || !transferReason.trim()}>
                Transfer
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
