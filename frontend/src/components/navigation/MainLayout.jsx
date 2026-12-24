import Sidebar from "./Sidebar";
import Navbar from "./Navbar";

export default function MainLayout({ judul, aktif, children }) {
  return (
    <div className="layout">
      <Sidebar aktif={aktif} />
      <div className="kanan">
        <Navbar judul={judul} />
        <main className="isi">{children}</main>
        <footer>© 2026 QDEMIC. All Rights Reserved.</footer>
      </div>
    </div>
  );
}
