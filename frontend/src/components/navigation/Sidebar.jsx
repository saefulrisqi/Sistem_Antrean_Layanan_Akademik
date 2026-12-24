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
        {menu.map(([id, nama]) => (
          <a key={id} href={"#" + id} className={aktif === id ? "aktif" : ""}>{nama}</a>
        ))}
      </nav>
    </aside>
  );
}
