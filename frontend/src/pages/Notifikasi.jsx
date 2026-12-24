import { pindah } from "../App";

const data = [
  { judul: "Pengajuan Diterima", isi: "Tiket T-024 Berhasil Dibuat", waktu: "Baru saja", status: "Menunggu", warna: "kuning" },
  { judul: "Tiket T-022", isi: "telah diselesaikan", waktu: "kemarin", status: "Dibatalkan", warna: "merah" },
];

export default function Notifikasi() {
  return (
    <>
      <button className="btn outline" onClick={() => pindah("dashboard")}>← Kembali</button>
      {data.map((n) => (
        <section className="card sempit" key={n.judul}>
          <div className="kepala">
            <h1>{n.judul}</h1>
            <span className={"badge " + n.warna}>{n.status}</span>
          </div>
          <p>{n.isi}</p>
          <p>{n.waktu}</p>
        </section>
      ))}
    </>
  );
}
