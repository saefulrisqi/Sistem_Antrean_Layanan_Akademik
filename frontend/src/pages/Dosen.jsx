import { useState } from "react";
import MainLayout from "../components/navigation/MainLayout";
import DashboardDosen from "./DashboardDosen";
import ProfilDosen from "./ProfilDosen";
import { pindah } from "../App";

const judulHalaman = { dashboard: "Dashboard", pengajuan: "Buat Pengajuan", tiket: "Tiket Saya", detail: "Detail Tiket", antrean: "Antrean", riwayat: "Riwayat", notifikasi: "Notifikasi", "profil-dosen": "Profil Dosen" };
const layanan = { Akademik: ["Jadwal mengajar"], Administrasi: ["Surat tugas"], Penelitian: ["Info publikasi"] };
const status = ["WAITING", "AI_RESPONDED", "HUMAN_PROCESSING", "COMPLETED"];
const kosong = { kategori: "", jenis: "", judul: "", deskripsi: "" };

function Tabel({ kepala, baris }) {
  return (
    <section className="card gulir">
      <table>
        <thead><tr>{kepala.map((k) => <th key={k}>{k}</th>)}</tr></thead>
        <tbody>{baris.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody>
      </table>
      {!baris.length && <p>Tidak ada data.</p>}
    </section>
  );
}

function Modal({ judul, children }) {
  return (
    <div className="latar">
      <div className="popup kiri" role="dialog" aria-modal="true"><h2>{judul}</h2>{children}</div>
    </div>
  );
}

export default function Dosen({ halaman }) {
  const [tahap, setTahap] = useState(0);
  const [batal, setBatal] = useState(false);
  const [judul, setJudul] = useState("Perbaikan jadwal mengajar");
  const [deskripsi, setDeskripsi] = useState("Dua kelas terjadwal pada jam yang sama.");
  const [modal, setModal] = useState("");
  const [form, setForm] = useState(kosong);
  const [cek, setCek] = useState(false);
  const [cari, setCari] = useState("");
  const [pesan, setPesan] = useState([]);
  const [tulis, setTulis] = useState("");
  const [bintang, setBintang] = useState(0);

  const kini = batal ? "CANCELLED" : status[tahap];
  const cocok = (r) => r.join(" ").toLowerCase().includes(cari.toLowerCase());
  const lihat = <button className="tautan" onClick={() => pindah("detail")}>Detail</button>;
  const isi = (k) => (e) => setForm({ ...form, [k]: e.target.value, ...(k === "kategori" ? { jenis: "" } : {}) });
  const galat = (k) => cek && !form[k].trim() && <small className="galat">Wajib diisi</small>;
  const tutup = () => setModal("");

  function kirim(e) {
    e.preventDefault();
    setCek(true);
    if (Object.values(form).every((v) => v.trim())) setModal("kirim");
  }

  const tiket = [
    ["T-031", "Jadwal mengajar", "Akademik", "24/12/2026", "HIGH", kini],
    ["S-017", "Surat tugas", "Administrasi", "23/12/2026", "MEDIUM", "AI_PROCESSING"],
    ["R-012", "Info publikasi", "Penelitian", "10/12/2026", "LOW", "COMPLETED"],
  ];
  const cariKotak = <input className="cari" placeholder="Nomor atau judul…" value={cari} onChange={(e) => setCari(e.target.value)} />;

  return (
    <MainLayout judul={judulHalaman[halaman]} aktif={halaman === "detail" ? "tiket" : halaman}>
      {halaman === "dashboard" && <DashboardDosen />}
      {halaman === "profil-dosen" && <ProfilDosen />}

      {halaman === "pengajuan" && (
        <form className="card pengajuan sempit" onSubmit={kirim} noValidate>
          <p className="redup">Maks. 3 tiket aktif • Prioritas ditentukan otomatis • Layanan yang sama tidak bisa diajukan dua kali selagi aktif</p>
          {cek && Object.values(form).some((v) => !v.trim()) && <p className="galat">Lengkapi kolom yang wajib diisi sebelum mengirim.</p>}
          <label>Kategori Pelayanan
            <select value={form.kategori} onChange={isi("kategori")}>
              <option value="">Pilih kategori</option>
              {Object.keys(layanan).map((k) => <option key={k}>{k}</option>)}
            </select>{galat("kategori")}
          </label>
          <label>Jenis Pelayanan
            <select value={form.jenis} onChange={isi("jenis")}>
              <option value="">{form.kategori ? "Pilih jenis" : "Pilih kategori terlebih dahulu"}</option>
              {(layanan[form.kategori] || []).map((k) => <option key={k}>{k}</option>)}
            </select>{galat("jenis")}
          </label>
          <label>Judul Pengajuan
            <input placeholder="Tulis judul singkat" value={form.judul} onChange={isi("judul")} />{galat("judul")}
          </label>
          <label>Deskripsi Permasalahan
            <input placeholder="Jelaskan permasalahan Anda" value={form.deskripsi} onChange={isi("deskripsi")} />{galat("deskripsi")}
          </label>
          <label>Lampiran (opsional)<input type="file" accept=".pdf,.jpg,.jpeg,.png" /></label>
          <div className="aksi-popup">
            <button type="button" className="btn outline" onClick={() => pindah("dashboard")}>Batal</button>
            <button className="btn primary">Kirim Pengajuan</button>
          </div>
        </form>
      )}

      {halaman === "tiket" && <>{cariKotak}<Tabel kepala={["Nomor", "Judul", "Kategori", "Tanggal", "Prioritas", "Status", "Aksi"]} baris={tiket.filter(cocok).map((r) => [...r, lihat])} /></>}

      {halaman === "antrean" && (
        <>
          <p className="redup">Antrean dikelola otomatis menggunakan Priority Queue berdasarkan prioritas dan waktu masuk.</p>
          <Tabel kepala={["Nomor", "Posisi", "Estimasi", "Penangan"]} baris={[...(kini === "WAITING" ? [["T-031", 2, "± 12 menit", "Menunggu agen"]] : []), ["S-017", "-", "± 5 menit", "Agen S-1 sibuk"]]} />
        </>
      )}

      {halaman === "riwayat" && <>{cariKotak}<Tabel kepala={["Nomor", "Judul", "Tanggal", "Status"]} baris={[["R-012", "Info publikasi", "10/12/2026", "COMPLETED"], ["S-006", "Surat keterangan", "02/12/2026", "CANCELLED"]].filter(cocok)} /></>}

      {halaman === "notifikasi" && ["● Petugas memberikan tanggapan pada T-031", "● Tiket T-031 diteruskan kepada petugas", "● AI telah menjawab tiket T-031", "○ Status S-017 berubah menjadi AI_PROCESSING", "○ Tiket T-031 berhasil dibuat", "○ Tiket R-012 selesai"].map((n) => (
        <section className="card sempit" key={n}><p>{n}</p></section>
      ))}

      {halaman === "detail" && (
        <>
          <button className="btn outline" onClick={() => pindah("tiket")}>← Kembali</button>
          <div className="baris"><h1>T-031 {judul}</h1><span className="badge biru">{kini}</span></div>
          <div className="detail">
            <section className="card">
              <h3>Informasi pengajuan</h3>
              <p>Akademik • Jadwal mengajar</p><p>{deskripsi}</p><p>Lampiran: jadwal.pdf</p><p>Diajukan: 24/12/2026 08:40</p>
              {kini === "WAITING" && (
                <div className="aksi-popup">
                  <button className="btn outline" onClick={() => setModal("edit")}>Edit pengajuan</button>
                  <button className="btn danger" onClick={() => setModal("batal")}>Batalkan</button>
                </div>
              )}
            </section>
            <section className="card">
              <h3>Status layanan</h3>
              {kini === "WAITING" && <p>Posisi antrean: 2 • Estimasi: ± 12 menit</p>}
              {kini === "AI_RESPONDED" && <p>Ditangani: Agen T-1</p>}
              {kini === "HUMAN_PROCESSING" && <p>Tiket dieskalasi dan ditangani petugas: Dewi Kartika</p>}
              {kini === "COMPLETED" && <p>Diselesaikan: 24/12/2026 09:30</p>}
              <h3>Riwayat status</h3>
              {["08:40 Tiket dibuat • Masuk antrean", "08:52 Diproses AI • 08:55 AI menjawab", "09:05 Eskalasi • 09:10 Diproses petugas", "09:30 Selesai"].slice(0, tahap + 1).map((r) => <p key={r}>{r}</p>)}
            </section>
          </div>
          {kini === "AI_RESPONDED" && (
            <section className="card">
              <h3>Tanggapan AI</h3>
              <p>Ajukan perubahan jadwal melalui program studi dengan melampirkan jadwal yang bentrok. Keputusan resmi tetap pada pihak berwenang.</p>
              <div className="aksi-popup">
                <button className="btn primary" onClick={() => setModal("umpan")}>Berikan umpan balik</button>
                <button className="btn outline" onClick={() => setTahap(2)}>Belum terselesaikan</button>
              </div>
            </section>
          )}
          {kini === "HUMAN_PROCESSING" && (
            <section className="card">
              <h3>Percakapan dengan petugas</h3>
              <p>Petugas: Mohon konfirmasi kode kelas yang bentrok, Bu.</p>
              {pesan.map((p, i) => <p key={i}>Anda: {p}</p>)}
              <form className="layanan" onSubmit={(e) => { e.preventDefault(); if (tulis.trim()) { setPesan([...pesan, tulis.trim()]); setTulis(""); } }}>
                <input className="cari" aria-label="Balasan Anda" placeholder="Tulis pesan…" value={tulis} onChange={(e) => setTulis(e.target.value)} />
                <button className="btn primary">Kirim</button>
              </form>
            </section>
          )}
          {kini === "COMPLETED" && <section className="card"><h3>Tanggapan petugas</h3><p>Jadwal kelas sudah diteruskan dan diperbarui oleh program studi.</p></section>}
          {!batal && tahap !== 1 && tahap < 3 && (
            <button className="tautan" onClick={() => setTahap(tahap === 0 ? 1 : 3)}>{tahap === 0 ? "Demo: lihat saat AI menjawab →" : "Demo: petugas menyelesaikan →"}</button>
          )}
        </>
      )}

      {modal === "kirim" && (
        <Modal judul="Kirim pengajuan?">
          <p>Pastikan data sudah benar.</p>
          <div className="aksi-popup">
            <button className="btn primary" onClick={() => setModal("berhasil")}>Kirim Pengajuan</button>
            <button className="btn outline" onClick={tutup}>Periksa lagi</button>
          </div>
        </Modal>
      )}
      {modal === "berhasil" && (
        <Modal judul="Pengajuan berhasil">
          <p>Nomor tiket Anda: T-032. Prioritas akan ditentukan otomatis oleh sistem.</p>
          <button className="btn primary" onClick={() => { tutup(); setForm(kosong); setCek(false); pindah("tiket"); }}>Lihat tiket saya</button>
        </Modal>
      )}
      {modal === "edit" && (
        <Modal judul="Edit pengajuan">
          <label>Judul<input value={judul} onChange={(e) => setJudul(e.target.value)} /></label>
          <label>Deskripsi<input value={deskripsi} onChange={(e) => setDeskripsi(e.target.value)} /></label>
          <p>Menyimpan perubahan akan mereset waktu Aging.</p>
          <button className="btn primary" disabled={!judul.trim() || !deskripsi.trim()} onClick={tutup}>Simpan</button>
        </Modal>
      )}
      {modal === "batal" && (
        <Modal judul="Batalkan tiket?">
          <p>Tiket T-031 akan dibatalkan.</p>
          <div className="aksi-popup">
            <button className="btn outline" onClick={tutup}>Kembali</button>
            <button className="btn danger" onClick={() => { setBatal(true); tutup(); }}>Ya, batalkan</button>
          </div>
        </Modal>
      )}
      {modal === "umpan" && (
        <Modal judul="Umpan balik">
          <div className="bintang">
            {[1, 2, 3, 4, 5].map((i) => <button key={i} aria-label={i + " bintang"} onClick={() => setBintang(i)}>{i <= bintang ? "★" : "☆"}</button>)}
          </div>
          <label>Komentar (opsional)<input /></label>
          <button className="btn primary" disabled={!bintang} onClick={() => { tutup(); setTahap(3); }}>Kirim</button>
        </Modal>
      )}
    </MainLayout>
  );
}
