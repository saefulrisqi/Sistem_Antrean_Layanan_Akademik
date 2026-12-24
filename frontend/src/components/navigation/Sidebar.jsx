const menu = [
  ["dashboard", "Dashboard"],
  ["pengajuan", "Buat Pengajuan"],
  ["tiket", "Tiket Saya"],
  ["riwayat", "Riwayat"],
  ["notifikasi", "Notifikasi"],
];

export default function Sidebar({ aktif }) {
  return (
    <aside className="sidebar">
      <div className="brand">
        <img src="/qdemic-icon.png" alt="" /> QDEMIC
      </div>
      <nav>
        {(sessionStorage.getItem("peran") === "DOSEN"
          ? [...menu.slice(0, 3), ["antrean", "Antrean"], ...menu.slice(3), ["profil-dosen", "Profil Dosen"]]
          : menu
        ).map(([id, nama]) => (
          <a key={id} href={"#" + id} className={aktif === id ? "aktif" : ""}>{nama}</a>
        ))}
      </nav>
    </aside>
  );
}
