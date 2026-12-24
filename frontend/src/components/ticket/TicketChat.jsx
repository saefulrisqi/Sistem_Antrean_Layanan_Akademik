import { useState } from "react";
import { formatTimeWib } from "../../utils/format";

export default function TicketChat({
  messages = [],
  currentUserId,
  canSend = false,
  placeholder = "Tulis pesan...",
  submitLabel = "Kirim",
  busy = false,
  onSend,
  emptyText = "Belum ada percakapan pada tiket ini.",
}) {
  const [text, setText] = useState("");
  const [error, setError] = useState("");

  async function submit(e) {
    e.preventDefault();
    const trimmed = text.trim();
    if (!trimmed) {
      setError("Pesan tidak boleh kosong.");
      return;
    }
    setError("");
    const ok = await onSend?.(trimmed);
    if (ok) setText("");
  }

  return (
    <div>
      <div className="chat-list" aria-live="polite">
        {messages.length === 0 ? (
          <p className="muted">{emptyText}</p>
        ) : (
          messages.map((m) => {
            const isSystem = m.source === "SYSTEM";
            if (isSystem) {
              return (
                <div key={m.message_id} className="chat-system">
                  {m.body} · {formatTimeWib(m.created_at)}
                </div>
              );
            }
            const isAi = m.source === "AI" || m.source === "TEMPLATE";
            const isSelf = !isAi && currentUserId != null && m.sender_id === currentUserId;
            const author = isAi
              ? `AI (${m.source === "TEMPLATE" ? "Template" : "Otomatis"})`
              : isSelf
                ? "Anda"
                : m.sender_role === "OFFICER"
                  ? "Petugas"
                  : "Pemohon";
            return (
              <div
                key={m.message_id}
                className={`chat-bubble ${isSelf ? "self" : isAi ? "ai" : ""}`}
              >
                <small>
                  {author} · {formatTimeWib(m.created_at)}
                </small>
                <div style={{ whiteSpace: "pre-wrap" }}>{m.body}</div>
              </div>
            );
          })
        )}
      </div>

      {canSend && (
        <form onSubmit={submit} className="form-stack" style={{ marginTop: 14 }}>
          {error && <div className="field-error" role="alert">{error}</div>}
          <div className="form-group">
            <label htmlFor="chat-reply">Balasan Anda</label>
            <textarea
              id="chat-reply"
              className="field-input"
              placeholder={placeholder}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
          </div>
          <div className="row-wrap" style={{ justifyContent: "flex-end" }}>
            <button type="submit" className="btn primary" disabled={busy || !text.trim()}>
              {busy ? "Mengirim..." : submitLabel}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
