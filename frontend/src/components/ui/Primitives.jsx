import { useEffect } from "react";
import { Icons } from "./Icons";
import { initials } from "../../utils/format";

export function Badge({ tone = "gray", dot = false, children }) {
  return (
    <span className={`badge ${tone}`}>
      {dot && <span className="dot" />}
      {children}
    </span>
  );
}

export function StatCard({ label, value, hint }) {
  return (
    <div className="stat-card">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {hint && <div className="stat-hint">{hint}</div>}
    </div>
  );
}

export function Avatar({ name }) {
  return <span className="avatar" aria-hidden="true">{initials(name)}</span>;
}

export function StateNotice({ title, message, tone = "neutral", action }) {
  if (tone === "error") {
    return (
      <div className="card">
        <div className="alert error" role="alert" style={{ marginBottom: action ? 12 : 0 }}>
          {message || title}
        </div>
        {action}
      </div>
    );
  }
  return (
    <div className="card empty-box">
      {title && <strong>{title}</strong>}
      <p>{message}</p>
      {action}
    </div>
  );
}

export function Modal({ title, onClose, soft = false, children }) {
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "Escape") onClose?.();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="modal-backdrop" onClick={(e) => e.target === e.currentTarget && onClose?.()}>
      <div className={`modal-box ${soft ? "soft" : ""}`} role="dialog" aria-modal="true" aria-label={title}>
        {title && <h2>{title}</h2>}
        {children}
      </div>
    </div>
  );
}

export function Drawer({ title, onClose, children }) {
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "Escape") onClose?.();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="drawer-backdrop" onClick={(e) => e.target === e.currentTarget && onClose?.()}>
      <aside className="drawer-panel" role="dialog" aria-modal="true" aria-label={title}>
        <h2>{title}</h2>
        {children}
      </aside>
    </div>
  );
}

export function ConfirmModal({
  title,
  message,
  confirmLabel = "Ya",
  cancelLabel = "Batal",
  danger = false,
  busy = false,
  error = "",
  onConfirm,
  onCancel,
}) {
  return (
    <Modal title={title} onClose={onCancel}>
      {error && <div className="alert error" role="alert">{error}</div>}
      <p className="muted">{message}</p>
      <div className="modal-actions">
        <button type="button" className="btn outline" disabled={busy} onClick={onCancel}>
          {cancelLabel}
        </button>
        <button
          type="button"
          className={`btn ${danger ? "danger" : "primary"}`}
          disabled={busy}
          onClick={onConfirm}
        >
          {busy ? "Memproses..." : confirmLabel}
        </button>
      </div>
    </Modal>
  );
}

export function SuccessModal({ title, message, children, actionLabel, onAction }) {
  return (
    <Modal title="" soft onClose={onAction}>
      <div className="success-circle" aria-hidden="true"><Icons.Check size={34} /></div>
      <h2 style={{ color: "#1d8a4e" }}>{title}</h2>
      <p className="muted">{message}</p>
      {children}
      <div className="modal-actions">
        <button type="button" className="btn primary" onClick={onAction}>{actionLabel}</button>
      </div>
    </Modal>
  );
}
