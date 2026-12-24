import { useState } from "react";
import { pindah } from "../App";

export default function DetailTiket() {
  const [tanya, setTanya] = useState(false);
  const [batal, setBatal] = useState(false);

  return (
    <>
      <button className="btn outline" onClick={() => pindah("dashboard")}>← Kembali</button>
      <div className="baris">
        <h1>Tiket T-024</h1>
        <span className="badge merah">Prioritas Tinggi</span>
        <span className={batal ? "badge merah" : "badge kuning"}>{batal ? "Dibatalkan" : "Menunggu"}</span>
      </div>
      <div className="detail">
        <section className="card">
          <h2>KRS terkunci menjelang batas pengisian</h2>
          <p>Kategori: Akademik / KRS</p>
          <p>Diajukan: 23 Des 2026, 09.14 WIB</p>
          <p>Ditangani: menunggu agen AI</p>
          <p>Lampiran: tangkapan-layar-krs.png</p>
          <button className="btn danger" disabled={batal} onClick={() => setTanya(true)}>
            {batal ? "Tiket dibatalkan" : "Batalkan tiket"}
          </button>
        </section>
        <section className="card">
          <span className="redup">Posisi antrean</span>
          <b className="nomor">2</b>
          <h3>Estimasi tunggu ± 12 menit</h3>
          <p>✓ Pengajuan diterima</p>
          <p>✓ Prioritas ditentukan</p>
          <p>● Menunggu agen AI</p>
          <p>○ Diproses AI</p>
          <p>○ Selesai</p>
        </section>
      </div>
      {tanya && (
        <div className="latar">
          <div className="popup" role="dialog" aria-modal="true" aria-label="Konfirmasi batalkan tiket">
            <h2>Batalkan tiket T-024?</h2>
            <p>Tiket akan keluar dari antrean.</p>
            <button className="btn outline" onClick={() => setTanya(false)}>Tidak jadi</button>{" "}
            <button className="btn danger" onClick={() => { setBatal(true); setTanya(false); }}>Ya, batalkan</button>
          </div>
        </div>
      )}
    </>
  );
}
