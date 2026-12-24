import { useState } from "react";

const benda = { pengguna: "pengguna", petugas: "petugas", kategori: "kategori", knowledge: "entri", agen: "agen" };

// [label, nomor kolom, placeholder atau daftar pilihan]
const isian = {
  pengguna: [["Nama lengkap", 0, "Masukkan nama"], ["NIM / NIP", 1, "Masukkan nomor"], ["Email", 2, "nama@uinsgd.ac.id"], ["Peran", 3, ["Mahasiswa", "Dosen"]]],
  petugas: [["Nama petugas", 0, "Masukkan nama"], ["Email", 2, "nama@uinsgd.ac.id"], ["Ketersediaan", 3, ["Tersedia", "Sibuk", "Tidak aktif"]]],
  kategori: [["Nama kategori", 0, "Contoh: Akademik"]],
  knowledge: [["Judul", 0, "Judul informasi"], ["Jenis", "jenis", ["Prosedur", "FAQ", "Template"]], ["Isi atau dokumen", 2, "Tulis isi atau unggah berkas"]],
};

export default function Popup({ id, kolom, jenis, awal, tutup, simpan }) {
  const [nilai, setNilai] = useState(awal);
  const [layanan, setLayanan] = useState(id === "kategori" && awal[1] ? awal[1].split(", ") : []);
  const [baru, setBaru] = useState("");
  const [ubahPrioritas, setUbahPrioritas] = useState(false);
  const form = jenis === "Tambah" || jenis === "Ubah";
  const detail = jenis === "Detail";
  const set = (k, v) => setNilai((lama) => Object.assign([...lama], { [k]: v }));

  const judul = detail
    ? { agen: "Detail agen " + awal[0], antrean: "Detail tiket " + awal[0], log: "Detail aktivitas" }[id]
    : `${jenis} ${benda[id] || id}${form ? "" : "?"}`;

  function kirim(e) {
    e.preventDefault();
    const hasil = Object.assign([...nilai], nilai);
    if (id === "kategori" && form) hasil[1] = [...layanan, baru.trim()].filter(Boolean).join(", ");
    simpan(hasil);
  }

  function baris() {
    if (id === "agen") return [["Spesialisasi", "Prioritas " + awal[1].toLowerCase()], ["Status", awal[2]], ["Tiket aktif", "T-024 (contoh)"], ["Durasi proses rata-rata", "4 menit"], ["Berhasil", awal[4]], ["Gagal", awal[5]]];
    if (id === "antrean") {
      const data = [["Pengguna", awal[1]], ["Kategori", awal[2]], ["Prioritas", nilai[3]], ["Status", awal[4]]];
      if (awal[0] === "T-024") data.push(["Posisi antrean", "2"], ["Diajukan", "23 Des 2026, 09.14"], ["Masalah", "KRS terkunci menjelang batas pengisian"]);
      return data;
    }
    return [["Waktu", awal[0]], ["Pengguna", awal[1]], ["Jenis", awal[2]], ["Deskripsi", awal[3]]];
  }

  return (
    <div className="latar">
      <form className="popup kiri" onSubmit={kirim}>
        <h2>{judul}</h2>

        {form && isian[id] && isian[id].map(([label, k, isi]) => (
          <label key={label}>{label}
            {Array.isArray(isi) ? (
              <select required value={nilai[k] || ""} onChange={(e) => set(k, e.target.value)}>
                <option value="">Pilih {label.toLowerCase()}</option>
                {isi.map((o) => <option key={o}>{o}</option>)}
              </select>
            ) : (
              <input required type={label === "Email" ? "email" : "text"} placeholder={isi} value={nilai[k] || ""} onChange={(e) => set(k, e.target.value)} />
            )}
          </label>
        ))}

        {form && !isian[id] && kolom.slice(0, -1).map((label, k) => (
          <label key={label}>{label}
            <input required value={nilai[k] || ""} onChange={(e) => set(k, e.target.value)} />
          </label>
        ))}

        {form && id === "kategori" && (
          <>
            <b>Jenis layanan</b>
            {layanan.map((l, i) => (
              <div className="layanan" key={i}>
                <input aria-label="Nama layanan" value={l} onChange={(e) => setLayanan(layanan.map((x, j) => (j === i ? e.target.value : x)))} />
                <button type="button" className="tautan" onClick={() => setLayanan(layanan.filter((_, j) => j !== i))}>Hapus</button>
              </div>
            ))}
            <input aria-label="Nama layanan baru" placeholder="Nama layanan baru" value={baru} onChange={(e) => setBaru(e.target.value)} />
            <button type="button" className="tautan" onClick={() => { if (baru.trim()) { setLayanan([...layanan, baru.trim()]); setBaru(""); } }}>+ Tambah Layanan</button>
            <b>Status</b>
            <div>
              {["Aktif", "Nonaktif"].map((s) => (
                <label className="radio" key={s}>
                  <input type="radio" name="status" checked={nilai[2] === s} onChange={() => set(2, s)} /> {s}
                </label>
              ))}
            </div>
          </>
        )}

        {!form && !detail && <p>Pastikan data yang dipilih sudah benar sebelum melanjutkan.</p>}
        {detail && baris().map(([k, v]) => <p key={k}>{k}: {v}</p>)}

        {ubahPrioritas && (
          <label>Prioritas
            <select value={nilai[3]} onChange={(e) => set(3, e.target.value)}>
              <option>Tinggi</option><option>Sedang</option><option>Rendah</option>
            </select>
          </label>
        )}

        <div className="aksi-popup">
          {!detail && <button className="btn primary">{form ? (jenis === "Ubah" ? "Simpan perubahan" : "Simpan") : jenis}</button>}
          <button type="button" className="btn outline" onClick={tutup}>{detail ? "Tutup" : "Batal"}</button>
          {detail && id === "antrean" && (ubahPrioritas
            ? <button className="btn primary">Simpan perubahan</button>
            : <button type="button" className="btn primary" onClick={(e) => { e.preventDefault(); setUbahPrioritas(true); }}>Ubah prioritas</button>)}
        </div>
      </form>
    </div>
  );
}
