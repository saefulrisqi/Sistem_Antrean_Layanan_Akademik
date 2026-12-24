import { useState } from "react";
import { pindah } from "../App";

export default function Auth({ login }) {
  const [lihat, setLihat] = useState(false);

  const [salah, setSalah] = useState({});
  const [terkirim, setTerkirim] = useState(false);

  const [proses, setProses] = useState("");

  function lanjut(tujuan) {
    setProses("memproses");
    setTimeout(() => setProses("berhasil"), 500);
    setTimeout(() => { setProses(""); pindah(tujuan); }, 1200);
  }

  function masuk(e) {
    e.preventDefault();
    const email = e.target.email.value.trim().toLowerCase();
    const sandi = e.target.sandi.value;
    const err = {};
    if (!/^(\d{8,}|[^@\s]+@[^@\s]+\.[a-z]+)$/.test(email)) err.email = "Masukkan email atau NIM yang valid.";
    if (!sandi) err.sandi = "Kata sandi wajib diisi.";
    else if (!err.email && email.includes("@") && !email.endsWith("uinsgd.ac.id")) err.umum = "Email/NIM atau kata sandi salah. Coba lagi.";
    setSalah(err);
    if (Object.keys(err).length) return;
    if (email.startsWith("admin")) return lanjut("admin");
    if (email.startsWith("petugas")) return lanjut("petugas");
    const dosen = email.endsWith("@uinsgd.ac.id");
    sessionStorage.setItem("peran", dosen ? "DOSEN" : "MAHASISWA");
    lanjut("dashboard");
  }

  return (
    <main className={login ? "auth is-login" : "auth"}>
      <button className="tombol-login" onClick={() => pindah("login")}>LOGIN</button>

      <div className="auth-logo">
        <img src="/qdemic-icon.png" alt="Logo QDEMIC" />
      </div>

      <div className="auth-teks">
        <h1>QDEMIC</h1>
        <h2>Queue and Digital Management for Education and Campus</h2>
        <p>
          QDEMIC adalah platform layanan akademik digital berbasis AI yang dirancang
          untuk memudahkan mahasiswa dan dosen dalam mengajukan berbagai kebutuhan
          administrasi akademik.
        </p>
      </div>

      <section className="auth-panel" inert={!login}>
        <form onSubmit={masuk} noValidate>
          <h2>Halo, Selamat Datang!</h2>
          <h3>Masuk ke akun akademik Anda</h3>
          {salah.umum && <p className="galat" role="alert">{salah.umum}</p>}
          <label htmlFor="email">Email / NIM/NIP</label>
          <input id="email" name="email" placeholder="Masukkan email atau NIM" />
          {salah.email && <p className="galat">{salah.email}</p>}
          <label htmlFor="sandi">Kata sandi</label>
          <div className="sandi">
            <input id="sandi" name="sandi" type={lihat ? "text" : "password"} placeholder="Masukkan kata sandi" />
            <button type="button" onClick={() => setLihat(!lihat)}>
              {lihat ? "Sembunyikan" : "Tampilkan"}
            </button>
          </div>
          {salah.sandi && <p className="galat">{salah.sandi}</p>}
          <div className="opsi">
            <label><input type="checkbox" /> Ingat saya</label>
            <a href="#login" onClick={() => setTerkirim(true)}>Lupa kata sandi?</a>
          </div>
          <button className="btn primary" disabled={proses !== ""}>{proses === "memproses" ? "Memproses..." : "Masuk"}</button>
          {proses === "berhasil" && <p role="status">Login berhasil. Mengarahkan ke dashboard...</p>}
          {terkirim && <p role="status">Periksa email Anda. Jika email terdaftar, tautan untuk mengatur ulang kata sandi akan dikirim.</p>}
        </form>
      </section>
    </main>
  );
}
