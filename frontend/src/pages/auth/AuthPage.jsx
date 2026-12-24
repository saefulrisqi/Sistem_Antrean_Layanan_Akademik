import { useState } from "react";
import { usePortal } from "../../contracts/PortalContext";

const IDENT_RE = /^[A-Za-z0-9._-]+(@[A-Za-z0-9.-]+\.[A-Za-z]{2,})?$/;

export default function AuthPage({ mode = "landing" }) {
  const { login, navigate } = usePortal();
  const isLogin = mode === "login" || mode === "forgot";
  const isForgot = mode === "forgot";

  const [loginId, setLoginId] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [remember, setRemember] = useState(false);
  const [fieldErr, setFieldErr] = useState({});
  const [banner, setBanner] = useState(null);
  const [busy, setBusy] = useState(false);
  const [resetEmail, setResetEmail] = useState("");
  const [resetNote, setResetNote] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    const errs = {};
    const cleanId = loginId.trim();
    if (!cleanId || !IDENT_RE.test(cleanId)) {
      errs.loginId = "Masukkan ID login, NIM/NIP, atau email yang valid.";
    }
    if (!password) {
      errs.password = "Kata sandi wajib diisi.";
    }
    setFieldErr(errs);
    setBanner(null);
    if (Object.keys(errs).length) return;

    setBusy(true);
    try {
      await login(cleanId, password);
      setBanner({ tone: "success", text: "Login berhasil. Mengarahkan ke dashboard..." });
    } catch (err) {
      setBanner({
        tone: "error",
        text: err.message || "Email/NIM/ID atau kata sandi salah. Coba lagi.",
      });
    } finally {
      setBusy(false);
    }
  }

  function handleForgotSubmit(e) {
    e.preventDefault();
    if (!resetEmail.trim()) {
      setResetNote("Masukkan ID akun atau email terdaftar terlebih dahulu.");
      return;
    }
    // Backend resmi belum menyediakan reset mandiri; perubahan sandi dilakukan oleh Administrator.
    setResetNote(
      "Reset kata sandi mandiri belum tersedia pada API saat ini. Hubungi Administrator untuk mengatur ulang kata sandi akun Anda."
    );
  }

  return (
    <main className={`auth ${isLogin ? "is-login" : ""}`}>
      <button
        type="button"
        className="auth-login-btn"
        onClick={() => navigate("login")}
      >
        LOGIN
      </button>

      <div className="auth-logo">
        <img src="/qdemic-icon.png" alt="Logo QDEMIC" />
      </div>

      <div className="auth-text">
        <h1>QDEMIC</h1>
        <h2>Queue and Digital Management for Education and Campus</h2>
        <p>
          QDEMIC adalah platform layanan akademik digital berbasis AI yang dirancang untuk
          memudahkan mahasiswa dan dosen dalam mengajukan berbagai kebutuhan administrasi
          akademik.
        </p>
      </div>

      <section className="auth-panel" aria-hidden={!isLogin}>
        {isForgot ? (
          <form className="auth-form" onSubmit={handleForgotSubmit} noValidate>
            <h2>Lupa kata sandi?</h2>
            <p className="muted" style={{ textAlign: "center", marginBottom: 8 }}>
              Masukkan email atau ID akun Anda untuk melihat petunjuk pengaturan ulang kata sandi.
            </p>
            {resetNote && <div className="alert info" role="status">{resetNote}</div>}
            <label htmlFor="reset-email">Email / ID Akun</label>
            <input
              id="reset-email"
              type="text"
              placeholder="Masukkan email atau ID terdaftar"
              value={resetEmail}
              onChange={(e) => setResetEmail(e.target.value)}
            />
            <button type="submit" className="btn primary block" style={{ marginTop: 6 }}>
              Kirim permintaan reset
            </button>
            <button
              type="button"
              className="auth-link"
              style={{ marginTop: 8 }}
              onClick={() => {
                setResetNote("");
                navigate("login");
              }}
            >
              ← Kembali ke login
            </button>
          </form>
        ) : (
          <form className="auth-form" onSubmit={handleSubmit} noValidate>
            <button
              type="button"
              className="auth-link auth-back-mobile"
              onClick={() => navigate("")}
            >
              ← Kembali
            </button>
            <h2>Halo, Selamat Datang!</h2>
            <div className="auth-sub">Masuk ke akun akademik Anda</div>

            {banner && (
              <div className={`alert ${banner.tone}`} role={banner.tone === "error" ? "alert" : "status"}>
                {banner.text}
              </div>
            )}

            <div>
              <label htmlFor="login-id">Email / NIM / NIP / ID Akun</label>
              <input
                id="login-id"
                name="login_id"
                type="text"
                autoComplete="username"
                className={fieldErr.loginId ? "invalid" : ""}
                placeholder="Masukkan email, NIM/NIP, atau ID akun"
                value={loginId}
                onChange={(e) => {
                  setLoginId(e.target.value);
                  if (fieldErr.loginId) setFieldErr((p) => ({ ...p, loginId: "" }));
                }}
              />
              {fieldErr.loginId && <div className="field-error" role="alert">{fieldErr.loginId}</div>}
            </div>

            <div>
              <label htmlFor="login-password">Kata sandi</label>
              <div className="password-wrap">
                <input
                  id="login-password"
                  name="password"
                  type={showPw ? "text" : "password"}
                  autoComplete="current-password"
                  className={fieldErr.password ? "invalid" : ""}
                  placeholder="Masukkan kata sandi"
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    if (fieldErr.password) setFieldErr((p) => ({ ...p, password: "" }));
                  }}
                />
                <button
                  type="button"
                  className="password-toggle"
                  onClick={() => setShowPw((v) => !v)}
                >
                  {showPw ? "Sembunyikan" : "Tampilkan"}
                </button>
              </div>
              {fieldErr.password && <div className="field-error" role="alert">{fieldErr.password}</div>}
            </div>

            <div className="auth-options">
              <label>
                <input
                  type="checkbox"
                  checked={remember}
                  onChange={(e) => setRemember(e.target.checked)}
                />
                Ingat saya
              </label>
              <button
                type="button"
                className="auth-link"
                onClick={() => navigate("lupa-sandi")}
              >
                Lupa kata sandi?
              </button>
            </div>

            <button type="submit" className="btn primary block" disabled={busy}>
              {busy ? "Memproses..." : "Masuk"}
            </button>
          </form>
        )}
      </section>
    </main>
  );
}
