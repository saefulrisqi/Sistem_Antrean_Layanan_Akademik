import { useState } from "react";
import { usePortal } from "../../contracts/PortalContext";
import { ROLE_LABELS } from "../../utils/format";
import { Avatar, Badge } from "../../components/ui/Primitives";

export default function ProfilePage({ onBack }) {
  const { user, adapter, notify, logout } = usePortal();
  const [oldPw, setOldPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [confirmPw, setConfirmPw] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);

  async function handleChangePassword(e) {
    e.preventDefault();
    if (newPw.length < 8) {
      setMsg({ tone: "error", text: "Kata sandi baru minimal 8 karakter." });
      return;
    }
    if (newPw === oldPw) {
      setMsg({ tone: "error", text: "Kata sandi baru wajib berbeda dari kata sandi lama." });
      return;
    }
    if (newPw !== confirmPw) {
      setMsg({ tone: "error", text: "Konfirmasi kata sandi baru tidak cocok." });
      return;
    }
    setBusy(true);
    setMsg(null);
    try {
      await adapter.changePassword(oldPw, newPw);
      setOldPw("");
      setNewPw("");
      setConfirmPw("");
      setMsg({ tone: "success", text: "Kata sandi berhasil diperbarui. Sesi perangkat lain dicabut." });
      notify("Kata sandi berhasil diubah.", "success");
    } catch (err) {
      setMsg({ tone: "error", text: err.message || "Gagal memperbarui kata sandi." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="narrow">
      <div className="page-head">
        <div>
          <button type="button" className="btn outline sm" onClick={onBack} style={{ marginBottom: 10 }}>
            ← Kembali
          </button>
          <h1>Profil Akun</h1>
        </div>
      </div>

      <section className="card">
        <div className="row-wrap" style={{ marginBottom: 14 }}>
          <Avatar name={user?.display_name || user?.login_id} />
          <div>
            <h2 style={{ marginBottom: 2 }}>{user?.display_name || "-"}</h2>
            <Badge tone="blue">{ROLE_LABELS[user?.role_code] || user?.role_code || "-"}</Badge>
          </div>
        </div>
        <div className="kv-line"><span>ID Login</span><strong>{user?.login_id || "-"}</strong></div>
        <div className="kv-line"><span>Program Studi</span><strong>{user?.program_code || "-"}</strong></div>
        <div className="kv-line">
          <span>Tiket Aktif / Kuota</span>
          <strong>
            {user?.quota_limit ? `${user.active_count ?? 0} / ${user.quota_limit}` : "Tidak dibatasi"}
          </strong>
        </div>
      </section>

      <section className="card">
        <h2>Ubah Kata Sandi</h2>
        {msg && <div className={`alert ${msg.tone}`} role={msg.tone === "error" ? "alert" : "status"}>{msg.text}</div>}
        <form onSubmit={handleChangePassword} className="form-stack">
          <div className="form-group">
            <label htmlFor="old-pw">Kata sandi saat ini</label>
            <input
              id="old-pw"
              type="password"
              required
              className="field-input"
              value={oldPw}
              onChange={(e) => setOldPw(e.target.value)}
            />
          </div>
          <div className="form-group">
            <label htmlFor="new-pw">Kata sandi baru (min. 8 karakter)</label>
            <input
              id="new-pw"
              type="password"
              required
              className="field-input"
              value={newPw}
              onChange={(e) => setNewPw(e.target.value)}
            />
          </div>
          <div className="form-group">
            <label htmlFor="confirm-pw">Ulangi kata sandi baru</label>
            <input
              id="confirm-pw"
              type="password"
              required
              className="field-input"
              value={confirmPw}
              onChange={(e) => setConfirmPw(e.target.value)}
            />
          </div>
          <div className="row-wrap" style={{ justifyContent: "space-between" }}>
            <button type="submit" className="btn primary" disabled={busy}>
              {busy ? "Menyimpan..." : "Simpan Kata Sandi"}
            </button>
            <button type="button" className="btn outline" onClick={logout}>
              Keluar dari akun
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
