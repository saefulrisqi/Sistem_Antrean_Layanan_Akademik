import { useState } from "react";

const nama = { 1: "LOW", 2: "MEDIUM", 3: "HIGH" };
const masuk = { 101: "08:00", 102: "09:00", 103: "10:00", 104: "10:30", 105: "10:45" };
const tahap = [
  { jam: "10:59", tombol: "▶ Majukan ke 12:00", heap: [103, 105, 102, 104, 101], bobot: { 101: 1, 102: 2, 103: 3, 104: 1, 105: 3 }, urutan: "103 → 105 → 102 → 101 → 104" },
  { jam: "12:00", tombol: "▶ Majukan ke 14:00", heap: [102, 105, 103, 104, 101], bobot: { 101: 2, 102: 3, 103: 3, 104: 1, 105: 3 }, urutan: "102 → 103 → 105 → 101 → 104" },
  { jam: "14:00", tombol: "↺ Ulangi simulasi", heap: [101, 102, 103, 104, 105], bobot: { 101: 3, 102: 3, 103: 3, 104: 2, 105: 3 }, urutan: "101 → 102 → 103 → 105 → 104" },
];

const menit = (j) => Number(j.slice(0, 2)) * 60 + Number(j.slice(3));
const label = (w) => `${nama[w]} (${w})`;

export default function Visualisasi() {
  const [n, setN] = useState(0);
  const t = tahap[n];
  const lama = tahap[Math.max(n - 1, 0)];
  const tunggu = (id) => {
    const m = menit(t.jam) - menit(masuk[id]);
    return `${Math.floor(m / 60)}j ${String(m % 60).padStart(2, "0")}m`;
  };

  return (
    <>
      <div className="judul-baris">
        <span className="redup">Data simulasi • pukul {t.jam}</span>
        <button className="btn primary" onClick={() => setN((n + 1) % tahap.length)}>{t.tombol}</button>
      </div>

      <div className="antrean-tiga">
        {[["Tinggi", 3], ["Sedang", 2], ["Rendah", 1]].map(([judul, w]) => {
          const isi = Object.keys(masuk).filter((id) => t.bobot[id] === w);
          return (
            <section className="card" key={w}>
              <h3>Antrean {judul}</h3>
              {isi.length ? isi.map((id) => <p key={id}>Q-{id} • masuk {masuk[id]}</p>) : <p>Antrean kosong</p>}
            </section>
          );
        })}
      </div>

      <section className="card gulir">
        <h3>Binary Heap (akar dilayani lebih dulu)</h3>
        <div className="heap">
          {t.heap.map((id, i) => (
            <div key={id} className={"simpul s" + i + (lama.heap[i] !== id ? " pindah" : "")}>
              <b>[{i}] Q-{id} • {label(t.bobot[id])}</b>
              <small>masuk {masuk[id]} • tunggu {tunggu(id)}</small>
            </div>
          ))}
        </div>
        <p>Urutan pelayanan: {t.urutan}</p>
        <p className="redup">Array: [{t.heap.join(",")}] • garis oranye = node berpindah</p>
      </section>

      <section className="card">
        <h3>Aturan Aging</h3>
        <p>LOW → MEDIUM: 3 jam operasional</p>
        <p>LOW → HIGH: 6 jam operasional</p>
        <p>MEDIUM → HIGH: 3 jam operasional</p>
        <p>HIGH tetap HIGH</p>
        <p>Urutan: bobot lebih besar dulu, lalu waktu masuk lebih awal (FIFO)</p>
        <p>Asumsi: tanpa jeda istirahat; belum ada tiket yang diambil agen</p>
      </section>

      <section className="card gulir">
        <table>
          <thead><tr>{["Tiket", "Masuk", "Tunggu", "Prioritas awal", "Prioritas kini", "Indeks heap (sebelum → sesudah)"].map((k) => <th key={k}>{k}</th>)}</tr></thead>
          <tbody>
            {Object.keys(masuk).map((id) => (
              <tr key={id}>
                <td>Q-{id}</td><td>{masuk[id]}</td><td>{tunggu(id)}</td>
                <td>{label(tahap[0].bobot[id])}</td><td>{label(t.bobot[id])}</td>
                <td>{n ? `${lama.heap.indexOf(Number(id))} → ` : ""}{t.heap.indexOf(Number(id))}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
