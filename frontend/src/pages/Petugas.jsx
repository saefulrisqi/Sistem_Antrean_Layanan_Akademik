import { useState } from "react";
import Navbar from "../components/navigation/Navbar";
import StatCard from "../components/dashboard/StatCard";

const menu = { dashboard: "Dashboard", antrean: "Antrean Eskalasi", ditangani: "Tiket Ditangani", riwayat: "Riwayat Penanganan", notifikasi: "Notifikasi", profil: "Profil" };
const tiket = (id, pengguna, subjek, prioritas, lain) => ({ id, pengguna, subjek, prioritas, ...lain });
const awal = {
  antrean: [
    tiket("QD-0033", "Raka Pratama", "KRS masih terkunci", "HIGH", { kategori: "Akademik", alasan: "AI tidak dapat menyelesaikan", waktu: "09:20" }),
    tiket("QD-0029", "Nisa Aulia", "Koreksi data surat", "MEDIUM", { kategori: "Administrasi", alasan: "Pengguna minta petugas", waktu: "08:10" }),
    tiket("QD-0028", "Dimas Saputra", "Jadwal wisuda", "LOW", { kategori: "Kelulusan", alasan: "Informasi KB kurang", waktu: "08:05" }),
  ],
  ditangani: [
    tiket("QD-0031", "Dr. Sinta", "Perubahan jadwal mengajar", "HIGH", { waktu: "08:50", perlu: true }),
    tiket("QD-0024", "Bima Ramadhan", "Surat keterangan aktif", "MEDIUM", { waktu: "08:35", perlu: true }),
    tiket("QD-0019", "Alya Putri", "Pembayaran belum terverifikasi", "HIGH", { waktu: "09:45" }),
  ],
  riwayat: [
    tiket("QD-0015", "Fajar Nugroho", "Surat aktif kuliah", "", { waktu: "24 Des, 09:30", ringkasan: "Surat aktif kuliah telah diterbitkan dan dikirim kepada mahasiswa." }),
    tiket("QD-0011", "Lina Marlina", "Jadwal ujian susulan", "", { waktu: "24 Des, 08:40", ringkasan: "Jadwal ujian susulan telah dikonfirmasi." }),
  ],
};
const notif = [
  ["Anda mengambil tiket QD-0019.", "09:45"], ["Tiket QD-0015 berhasil diselesaikan.", "09:30"], ["Tiket QD-0033 masuk antrean eskalasi.", "09:20"],
  ["Dr. Sinta membalas pada QD-0031.", "09:14"], ["Bima Ramadhan membalas pada QD-0024.", "09:05"],
];

export default function Petugas({ bagian }) {
  const id = menu[bagian] ? bagian : "dashboard";
  const [data, setData] = useState(awal);
  const [pilihId, setPilih] = useState(null);
  const [mau, setMau] = useState(null);
  const [perlu, setPerlu] = useState(false);
  const [prio, setPrio] = useState("");
  const [kat, setKat] = useState("");
  const [balas, setBalas] = useState("");
  const pilih = [...data.antrean, ...data.ditangani, ...data.riwayat].find((t) => t.id === pilihId);
  const [cari, setCari] = useState("");
  const [teks, setTeks] = useState("");

  function ambil(t) {
    setData({ ...data, antrean: data.antrean.filter((x) => x !== t), ditangani: [...data.ditangani, t] });
    setMau(null);
  }

  function kirim(awalan) {
    const chat = [...(pilih.chat || []), awalan + balas.trim()];
    setData({ ...data, ditangani: data.ditangani.map((x) => (x === pilih ? { ...x, chat, perlu: false } : x)) });
    setBalas("");
  }

  function selesai() {
    const t = { ...pilih, waktu: "Baru saja", ringkasan: teks.trim() };
    setData({ ...data, ditangani: data.ditangani.filter((x) => x !== pilih), riwayat: [t, ...data.riwayat] });
    setPilih(null);
  }

  function Tabel({ jenis }) {
    const kepala = jenis === "riwayat"
      ? ["ID Tiket", "Pengguna", "Subjek", "Petugas", "Selesai", "Ringkasan penyelesaian", "Aksi"]
      : ["ID Tiket", "Pengguna", "Subjek", "Prioritas", jenis === "antrean" ? "Alasan eskalasi" : "Status", "Aksi"];
    const baris = data[jenis].filter((t) => (t.id + t.pengguna).toLowerCase().includes(cari.toLowerCase())
      && (jenis !== "antrean" || ((!prio || t.prioritas === prio) && (!kat || t.kategori === kat)))
      && (jenis !== "ditangani" || !perlu || t.perlu));
    return (
      <section className="card gulir">
        <table>
          <thead><tr>{kepala.map((k) => <th key={k}>{k}</th>)}</tr></thead>
          <tbody>
            {baris.map((t) => (
              <tr key={t.id}>
                <td>{t.id}</td><td>{t.pengguna}</td><td>{t.subjek}</td>
                {jenis === "riwayat" ? (
                  <><td>Dewi K.</td><td>{t.waktu}</td><td>{t.ringkasan}</td></>
                ) : (
                  <><td>{t.prioritas}</td><td>{jenis === "antrean" ? t.alasan : "HUMAN_PROCESSING" + (t.perlu ? " • Perlu Perhatian" : "")}</td></>
                )}
                <td>
                  <button className="tautan" onClick={() => { setPilih(t.id); setTeks(""); setBalas(""); }}>Detail</button>
                  {jenis === "antrean" && (
                    <button className="btn primary" disabled={t !== data.antrean[0]} onClick={() => setMau(t)}>Ambil</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!baris.length && <p>Tidak ada tiket.</p>}
      </section>
    );
  }

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand"><img src="/qdemic-icon.png" alt="" /> QDEMIC</div>
        <nav>
          {Object.entries(menu).map(([k, nama]) => <a key={k} href={"#petugas-" + k} className={id === k ? "aktif" : ""}>{nama}</a>)}
        </nav>
      </aside>
      <div className="kanan">
        <Navbar judul={menu[id]} peran="PETUGAS" />
        <main className="isi">
          {id === "dashboard" && (
            <>
              <h1>Selamat bekerja, Dewi Kartika</h1>
              <div className="statistik">
                <StatCard label="Antrean Eskalasi" angka={data.antrean.length} />
                <StatCard label="Sedang Ditangani" angka={data.ditangani.length} />
                <StatCard label="Selesai Hari Ini" angka={data.riwayat.length} />
                <StatCard label="Perlu Perhatian" angka={data.ditangani.filter((t) => t.perlu).length} />
              </div>
              <p className="redup">Diurutkan otomatis berdasarkan prioritas, lalu waktu masuk. Prioritas tidak dapat diubah.</p>
              {Tabel({ jenis: "antrean" })}
            </>
          )}
          {(id === "antrean" || id === "ditangani" || id === "riwayat") && (
            <>
              <input className="cari" placeholder="Cari ID atau nama pengguna..." value={cari} onChange={(e) => setCari(e.target.value)} />
              {id === "antrean" && (
                <div className="aksi-popup">
                  <select aria-label="Prioritas" value={prio} onChange={(e) => setPrio(e.target.value)}>
                    <option value="">Semua prioritas</option><option>HIGH</option><option>MEDIUM</option><option>LOW</option>
                  </select>
                  <select aria-label="Kategori" value={kat} onChange={(e) => setKat(e.target.value)}>
                    <option value="">Semua kategori</option><option>Akademik</option><option>Administrasi</option><option>Kelulusan</option>
                  </select>
                </div>
              )}
              {id === "ditangani" && (
                <div className="aksi-popup">
                  <button className={perlu ? "btn outline" : "btn primary"} onClick={() => setPerlu(false)}>Semua ({data.ditangani.length})</button>
                  <button className={perlu ? "btn primary" : "btn outline"} onClick={() => setPerlu(true)}>Perlu Perhatian ({data.ditangani.filter((t) => t.perlu).length})</button>
                </div>
              )}
              {id === "antrean" && <p className="redup">Urutan: prioritas, lalu waktu masuk (FIFO). Hanya tiket teratas yang dapat diambil.</p>}
              {Tabel({ jenis: id })}
            </>
          )}
          {id === "notifikasi" && notif.map(([isi, jam]) => (
            <section className="card sempit" key={isi}><p>{isi}</p><span className="redup">24 Des 2026, {jam}</span></section>
          ))}
          {id === "profil" && <section className="card sempit"><h2>Dewi Kartika</h2><p>Petugas akademik</p></section>}
        </main>
        <footer>© 2026 QDEMIC. All Rights Reserved.</footer>
      </div>
      {mau && (
        <div className="latar">
          <div className="popup kiri" role="dialog" aria-modal="true">
            <h2>Ambil tiket {mau.id}?</h2>
            <p>Posisi antrean diperiksa ulang. Status menjadi HUMAN_PROCESSING.</p>
            <div className="aksi-popup">
              <button className="btn outline" onClick={() => setMau(null)}>Batal</button>
              <button className="btn primary" onClick={() => ambil(mau)}>Ambil tiket</button>
            </div>
          </div>
        </div>
      )}
      {pilih && (
        <div className="latar">
          <div className="popup kiri" role="dialog" aria-modal="true">
            <h2>Detail tiket {pilih.id}</h2>
            <p>Pengguna: {pilih.pengguna}</p>
            <p>Subjek: {pilih.subjek}</p>
            {data.ditangani.includes(pilih) && (
              <>
                {(pilih.chat || []).map((c, i) => <p key={i}>{c}</p>)}
                {pilih.perlu && <p className="galat">Balas pesan terbaru pengguna terlebih dahulu.</p>}
                <label>Balasan petugas
                  <input placeholder="Tulis respons untuk pengguna..." value={balas} onChange={(e) => setBalas(e.target.value)} />
                </label>
                <div className="aksi-popup">
                  <button className="btn outline" disabled={!balas.trim()} onClick={() => kirim("Permintaan informasi: ")}>Minta informasi tambahan</button>
                  <button className="btn primary" disabled={!balas.trim()} onClick={() => kirim("Petugas: ")}>Kirim respons</button>
                </div>
                <label>Ringkasan penyelesaian
                  <input value={teks} onChange={(e) => setTeks(e.target.value)} />
                </label>
              </>
            )}
            <div className="aksi-popup">
              {data.ditangani.includes(pilih) && <button className="btn primary" disabled={pilih.perlu || !teks.trim()} onClick={selesai}>Selesaikan tiket</button>}
              <button className="btn outline" onClick={() => setPilih(null)}>Tutup</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
