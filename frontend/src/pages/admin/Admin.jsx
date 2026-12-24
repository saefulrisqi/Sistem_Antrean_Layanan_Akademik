import { useState } from "react";
import data from "./data.json";
import Visualisasi from "./Visualisasi";
import Navbar from "../../components/navigation/Navbar";

const menu = [["dashboard", "Dashboard"], ...Object.entries(data).map(([id, d]) => [id, d.judul]), ["visualisasi", "Visualisasi Algoritma"]];

function Ringkasan() {
  const stat = [["Total tiket", 128], ["Diproses", 18], ["Tiket menunggu", 24], ["Tiket selesai", 86]];
  const agen = ["T-1 BUSY", "T-2 AVAILABLE", "T-3 BUSY", "S-1 BUSY", "S-2 AVAILABLE", "R-1 INACTIVE", "R-2 ERROR"];
  return (
    <>
      <span className="redup">Data contoh untuk demonstrasi</span>
      <div className="statistik">
        {stat.map(([l, n]) => <div className="card" key={l}><span className="redup">{l}</span><b className="angka">{n}</b></div>)}
      </div>
      <section className="card">
        <h3>Status agen AI • 2 dari 7 tersedia</h3>
        <div className="baris">{agen.map((a) => <span className="badge biru" key={a}>{a}</span>)}</div>
      </section>
      <section className="card">
        <h3>Distribusi tiket aktif</h3>
        {[["Tinggi", 9], ["Sedang", 16], ["Rendah", 12]].map(([l, n]) => (
          <p className="grafik" key={l}><span>{l} {n}</span><meter max="16" value={n} /></p>
        ))}
      </section>
      <section className="card gulir">
        <h3>Antrean terbaru</h3>
        <table>
          <thead><tr><th>Tiket</th><th>Pengguna</th><th>Prioritas</th><th>Status</th></tr></thead>
          <tbody>
            {[["T-024", "Raka Pratama", "Tinggi", "Menunggu"], ["S-011", "Nisa Aulia", "Sedang", "Diproses AI"], ["R-109", "Dimas Saputra", "Rendah", "Menunggu"]].map((r) => (
              <tr key={r[0]}>{r.map((c) => <td key={c}>{c}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}

function Tabel({ id }) {
  const { judul, kolom, baris, catatan } = data[id];
  const [info, setInfo] = useState("");
  const [isi, setIsi] = useState(baris);
  const [cari, setCari] = useState("");
  const [modal, setModal] = useState(null);
  const aksi = id === "prioritas" ? -1 : kolom.length - 1;
  const jumlahIsian = aksi < 0 ? kolom.length : aksi;
  const bisaTambah = ["pengguna", "petugas", "kategori", "knowledge"].includes(id);
  const status = kolom.indexOf("Status");

  function klik(a, n) {
    if (a === "PDF" || a === "Excel") return setInfo("Ekspor " + a + " menunggu sambungan backend.");
    setModal({ jenis: a, n, nilai: [...isi[n]] });
  }

  function simpan(e) {
    e.preventDefault();
    const { jenis, n, nilai } = modal;
    if (jenis === "Hapus") setIsi(isi.filter((_, i) => i !== n));
    else if (jenis === "Tambah") {
      const tombol = isi[0]?.[aksi] || "Ubah";
      setIsi([...isi, nilai.map((v, i) => (i === aksi ? tombol : v))]);
    } else {
      if (jenis === "Aktifkan" || jenis === "Nonaktifkan") {
        const aktif = jenis === "Aktifkan";
        if (status >= 0) nilai[status] = id === "agen" ? (aktif ? "AVAILABLE" : "INACTIVE") : aktif ? "Aktif" : "Nonaktif";
        nilai[aksi] = nilai[aksi].replace(jenis, aktif ? "Nonaktifkan" : "Aktifkan");
      }
      setIsi(isi.map((r, i) => (i === n ? nilai : r)));
    }
    setModal(null);
  }

  const form = modal && (modal.jenis === "Ubah" || modal.jenis === "Tambah");

  return (
    <>
      <div className="judul-baris">
        <input className="cari" placeholder="Cari…" value={cari} onChange={(e) => setCari(e.target.value)} />
        {bisaTambah && (
          <button className="btn primary" onClick={() => setModal({ jenis: "Tambah", nilai: kolom.map(() => "") })}>+ Tambah {judul}</button>
        )}
      </div>
      <section className="card gulir">
        <table>
          <thead><tr>{kolom.map((k) => <th key={k}>{k}</th>)}</tr></thead>
          <tbody>
            {isi.map((r, n) => r.join(" ").toLowerCase().includes(cari.toLowerCase()) && (
              <tr key={n}>
                {r.map((c, i) => (
                  <td key={i}>
                    {i === aksi
                      ? c.split(" · ").map((a) => <button className="tautan" key={a} onClick={() => klik(a, n)}>{a}</button>)
                      : c}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      {catatan.map((c) => c !== "Cari…" && <p className="redup" key={c}>{c}</p>)}
      {info && <p role="status">{info}</p>}
      {modal && (
        <div className="latar">
          <form className="popup" onSubmit={simpan}>
            <h2>{modal.jenis} {judul}{form || modal.jenis === "Detail" ? "" : "?"}</h2>
            {kolom.slice(0, jumlahIsian).map((k, i) =>
              form ? (
                <input key={k} required aria-label={k} placeholder={k} value={modal.nilai[i]}
                  onChange={(e) => setModal({ ...modal, nilai: modal.nilai.map((v, j) => (j === i ? e.target.value : v)) })} />
              ) : (
                <p key={k}><b>{k}:</b> {modal.nilai[i]}</p>
              )
            )}
            <div className="pilihan">
              <button type="button" className="btn outline" onClick={() => setModal(null)}>Batal</button>
              {modal.jenis !== "Detail" && <button className="btn primary">{form ? "Simpan" : "Ya"}</button>}
            </div>
          </form>
        </div>
      )}
    </>
  );
}

export default function Admin({ bagian }) {
  const id = data[bagian] || bagian === "visualisasi" ? bagian : "dashboard";
  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand"><img src="/qdemic-icon.png" alt="" /> QDEMIC</div>
        <nav>
          {menu.map(([k, nama]) => <a key={k} href={"#admin-" + k} className={id === k ? "aktif" : ""}>{nama}</a>)}
        </nav>
      </aside>
      <div className="kanan">
        <Navbar judul={menu.find(([k]) => k === id)[1] + (id === "dashboard" ? " Admin" : "")} peran="ADMIN" />
        <main className="isi">{id === "dashboard" ? <Ringkasan /> : id === "visualisasi" ? <Visualisasi /> : <Tabel key={id} id={id} />}</main>
        <footer>© 2026 QDEMIC. All Rights Reserved.</footer>
      </div>
    </div>
  );
}
