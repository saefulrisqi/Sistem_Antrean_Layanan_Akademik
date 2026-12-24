import StatCard from "../components/dashboard/StatCard";
import { pindah } from "../App";

export default function Dashboard() {
  return (
    <>
      <div className="judul-baris">
        <div>
          <h1>Selamat datang, User !</h1>
          <span className="redup">Data contoh untuk demonstrasi</span>
        </div>
        <button className="btn primary" onClick={() => pindah("pengajuan")}>+ Buat Pengajuan</button>
      </div>
      <div className="statistik">
        <StatCard label="Tiket aktif" angka={2} />
        <StatCard label="Menunggu" angka={1} />
        <StatCard label="Diproses" angka={1} />
        <StatCard label="Selesai" angka={14} />
      </div>
      <section className="card">
        <h2>Antrean saat ini</h2>
        <div className="baris">
          <b className="nomor">T-024</b>
          <span className="badge merah">Prioritas Tinggi</span>
          <span className="badge kuning">Menunggu</span>
        </div>
        <p>Posisi ke-2 • Estimasi tunggu ± 12 menit • Pengajuan KRS terkunci</p>
        <button className="btn secondary" onClick={() => pindah("tiket")}>Lihat detail tiket</button>
      </section>
      <section className="card">
        <h3>Aktivitas terbaru</h3>
        <p>S-011 • Surat keterangan aktif • Diproses AI</p>
        <p>R-108 • Informasi jadwal wisuda • Selesai</p>
      </section>
    </>
  );
}
