import { pindah } from "../App";

const data = [
  { id: "A-022", status: "Selesai", warna: "hijau", jenis: "Kartu Hasil Studi", waktu: "22 Des 2026, 09.14 WIB", lampiran: "tangkapan-layar-krs.png" },
  { id: "T-012", status: "Dibatalkan", warna: "merah", jenis: "Transkrip Nilai", waktu: "10 Des 2026, 18.14 WIB", lampiran: "-" },
];

export default function Riwayat() {
  return (
    <>
      <button className="btn outline" onClick={() => pindah("dashboard")}>← Kembali</button>
      {data.map((t) => (
        <section className="card sempit" key={t.id}>
          <div className="kepala">
            <h1>Tiket {t.id}</h1>
            <span className={"badge " + t.warna}>{t.status}</span>
          </div>
          <p>Kategori: Akademik / KRS</p>
          <p>Jenis: {t.jenis}</p>
          <p>Diajukan: {t.waktu}</p>
          <p>Lampiran: {t.lampiran}</p>
        </section>
      ))}
    </>
  );
}
