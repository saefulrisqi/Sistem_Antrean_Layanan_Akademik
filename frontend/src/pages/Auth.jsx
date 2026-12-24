import { useState } from "react";
import { pindah } from "../App";

export default function Auth({ login }) {
  const [lihat, setLihat] = useState(false);

  function masuk(e) {
    e.preventDefault();
    pindah(e.target.email.value.startsWith("admin") ? "admin" : "dashboard");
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
        <form onSubmit={masuk}>
          <h2>Halo, Selamat Datang!</h2>
          <h3>Masuk ke akun akademik Anda</h3>
          <label htmlFor="email">Email / NIM</label>
          <input id="email" name="email" placeholder="nama@student.uinsgd.ac.id" />
          <label htmlFor="sandi">Kata sandi</label>
          <div className="sandi">
            <input id="sandi" type={lihat ? "text" : "password"} placeholder="••••••••" />
            <button type="button" onClick={() => setLihat(!lihat)}>
              {lihat ? "Sembunyikan" : "Tampilkan"}
            </button>
          </div>
          <div className="opsi">
            <label><input type="checkbox" /> Ingat saya</label>
            <a href="#login">Lupa kata sandi?</a>
          </div>
          <button className="btn primary">Masuk</button>
        </form>
      </section>
    </main>
  );
}
