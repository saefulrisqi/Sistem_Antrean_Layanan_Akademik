import { useState } from "react";
import { pindah } from "../App";

const layanan = {
  Akademik: ["Surat Aktif Kuliah", "Transkrip Nilai", "Kartu Hasil Studi", "Konsultasi Akademik"],
  Administrasi: ["Surat Aktif Mahasiswa", "Legalisasi Dokumen", "Surat Pengantar", "Perubahan Data Mahasiswa"],
  Keuangan: ["Informasi Pembayaran UKT", "Konfirmasi Pembayaran", "Pengajuan Keringanan UKT", "Informasi Tunggakan"],
  Kemahasiswaan: ["Pengajuan Surat Rekomendasi", "Informasi Organisasi Mahasiswa"],
  Lainnya: ["Lainnya"],
};

export default function BuatPengajuan() {
  const [kategori, setKategori] = useState("");
  const [jenis, setJenis] = useState("");
  const [file, setFile] = useState("");
  const [terkirim, setTerkirim] = useState(false);

  function pilihKategori(e) {
    setKategori(e.target.value);
    setJenis(e.target.value === "Lainnya" ? "Lainnya" : "");
  }

  function kirim(e) {
    e.preventDefault();
    setTerkirim(true);
  }

  return (
    <>
      <button className="btn outline" onClick={() => pindah("dashboard")}>← Kembali</button>
      <p className="redup">Ajukan kebutuhan layanan akademik dengan mudah</p>

      <form className="card pengajuan" onSubmit={kirim}>
        <h2>Informasi Pengajuan</h2>
        <label>Kategori Pelayanan *
          <select required value={kategori} onChange={pilihKategori}>
            <option value="">Pilih Kategori Pelayanan</option>
            {Object.keys(layanan).map((k) => <option key={k}>{k}</option>)}
          </select>
        </label>
        <label>Jenis Pelayanan *
          {kategori === "Lainnya" ? (
            <input value="Lainnya" readOnly />
          ) : (
            <select required value={jenis} onChange={(e) => setJenis(e.target.value)}>
              <option value="">Pilih Jenis Pelayanan</option>
              {(layanan[kategori] || []).map((j) => <option key={j}>{j}</option>)}
            </select>
          )}
        </label>
        <label>Judul Pengajuan *
          <input required placeholder="Masukkan Judul Pengajuan" />
        </label>
        <label>Deskripsikan Permasalahan*
          <input required placeholder="Masukkan Judul Pengajuan" />
        </label>
        <label>Lampiran (Optional)
          <span className="unggah">
            <b>↑</b> {file || "Unggah Dokumen"}
            <small>PDF, JPG, atau PNG</small>
            <input type="file" accept=".pdf,.jpg,.jpeg,.png"
              onChange={(e) => setFile(e.target.files[0]?.name || "")} />
          </span>
        </label>
        <button className="btn primary">Kirim Pengajuan</button>
      </form>

      {terkirim && (
        <div className="latar">
          <div className="popup" role="dialog" aria-modal="true" aria-label="Pengajuan Berhasil">
            <span className="centang">✓</span>
            <h2>Pengajuan Berhasil!</h2>
            <p>Pengajuanmu berhasil dikirim, berikut detail pengajuanmu:</p>
            <span className="redup">Nomor Tiket</span>
            <b className="nomor">T-024</b>
            <dl>
              <dt>Jenis Layanan</dt><dd>{jenis}</dd>
              <dt>Status</dt><dd><span className="badge kuning">Menunggu</span></dd>
              <dt>Prioritas</dt><dd><span className="badge kuning">Prioritas Sedang</span></dd>
            </dl>
            <button className="btn primary" onClick={() => pindah("dashboard")}>Kembali Ke Dashboard</button>
          </div>
        </div>
      )}
    </>
  );
}
