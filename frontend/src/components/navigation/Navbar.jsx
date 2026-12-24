import { useState } from "react";
import { pindah } from "../../App";

export default function Navbar({ judul, peran = sessionStorage.getItem("peran") || "MAHASISWA" }) {
  const [buka, setBuka] = useState(false);
  const [keluar, setKeluar] = useState(false);

  return (
    <header className="navbar">
      <strong>{judul}</strong>
      <div className="user">
        {(peran === "MAHASISWA" || peran === "DOSEN") && (
          <button aria-label="Notifikasi" onClick={() => pindah("notifikasi")}>🔔</button>
        )}
        <button aria-expanded={buka} onClick={() => setBuka(!buka)}>
          <span className="avatar">👤</span> USER
        </button>
        {buka && (
          <div className="menu-profil">
            <div>
              <b>NAMA USER</b>
              <small>{peran}</small>
            </div>
            <button onClick={() => { setBuka(false); setKeluar(true); }}>Log out →</button>
          </div>
        )}
      </div>

      {keluar && (
        <div className="latar">
          <div className="popup" role="dialog" aria-modal="true" aria-label="Konfirmasi keluar">
            <h2>Anda Yakin Ingin Keluar?</h2>
            <p>Kegiatanmu akan otomatis tersimpan</p>
            <div className="pilihan">
              <button className="btn primary" onClick={() => setKeluar(false)}>Tidak</button>
              <button className="btn outline" onClick={() => pindah("")}>Ya</button>
            </div>
          </div>
        </div>
      )}
    </header>
  );
}
