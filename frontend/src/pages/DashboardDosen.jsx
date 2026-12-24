import StatCard from "../components/dashboard/StatCard";
import { pindah } from "../App";

export default function DashboardDosen() {
  return (
    <>
      <div className="judul-baris">
        <h1>Selamat datang, Dr. Sinta Lestari</h1>
        <button className="btn primary" onClick={() => pindah("pengajuan")}>+ Buat Pengajuan</button>
      </div>
      <div className="statistik">
        <StatCard label="Tiket aktif" angka={2} />
        <StatCard label="Menunggu" angka={1} />
        <StatCard label="Diproses" angka={1} />
        <StatCard label="Selesai" angka={5} />
      </div>
      <section className="card">
        <h3>Ringkasan antrean</h3>
        <p>T-031 • Posisi ke-2 • Estimasi ± 12 menit</p>
        <button className="btn secondary" onClick={() => pindah("antrean")}>Pantau antrean</button>
      </section>
      <section className="card gulir">
        <h3>Pengajuan terbaru</h3>
        <table>
          <thead><tr>{["Nomor", "Judul", "Prioritas", "Status", "Aksi"].map((k) => <th key={k}>{k}</th>)}</tr></thead>
          <tbody>
            {[["T-031", "Perbaikan jadwal mengajar", "HIGH", "WAITING"], ["S-017", "Surat tugas penelitian", "MEDIUM", "AI_PROCESSING"]].map((r) => (
              <tr key={r[0]}>
                {r.map((c) => <td key={c}>{c}</td>)}
                <td><button className="tautan" onClick={() => pindah("detail")}>Detail</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
