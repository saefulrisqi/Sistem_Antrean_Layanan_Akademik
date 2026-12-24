import { useEffect, useState } from "react";
import Admin from "./pages/admin/Admin";
import Petugas from "./pages/Petugas";
import Dosen from "./pages/Dosen";
import Auth from "./pages/Auth";
import BuatPengajuan from "./pages/BuatPengajuan";
import Riwayat from "./pages/Riwayat";
import Notifikasi from "./pages/Notifikasi";
import DashboardDosen from "./pages/DashboardDosen";
import ProfilDosen from "./pages/ProfilDosen";
import Dashboard from "./pages/Dashboard";
import DetailTiket from "./pages/DetailTiket";
import MainLayout from "./components/navigation/MainLayout";

export function pindah(halaman) {
  window.location.hash = halaman;
}

export default function App() {
  const [halaman, setHalaman] = useState(window.location.hash.slice(1));

  useEffect(() => {
    const ubah = () => setHalaman(window.location.hash.slice(1));
    window.addEventListener("hashchange", ubah);
    return () => window.removeEventListener("hashchange", ubah);
  }, []);

  const halamanDosen = ["dashboard", "pengajuan", "tiket", "detail", "antrean", "riwayat", "notifikasi", "profil-dosen"];
  if (sessionStorage.getItem("peran") === "DOSEN" && halamanDosen.includes(halaman)) {
    return <Dosen halaman={halaman} />;
  }
  if (halaman.startsWith("petugas")) {
    return <Petugas bagian={halaman.slice(8)} />;
  }
  if (halaman.startsWith("admin")) {
    return <Admin bagian={halaman.slice(6)} />;
  }
  if (halaman === "" || halaman === "login") {
    return <Auth login={halaman === "login"} />;
  }
  if (halaman === "pengajuan") {
    return <MainLayout judul="Buat Pengajuan" aktif="pengajuan"><BuatPengajuan /></MainLayout>;
  }
  if (halaman === "riwayat") {
    return <MainLayout judul="Riwayat Tiket Saya" aktif="riwayat"><Riwayat /></MainLayout>;
  }
  if (halaman === "notifikasi") {
    return <MainLayout judul="Notifikasi" aktif="notifikasi"><Notifikasi /></MainLayout>;
  }
  if (halaman === "profil-dosen") {
    return <MainLayout judul="Profil Dosen" aktif="profil-dosen"><ProfilDosen /></MainLayout>;
  }
  if (halaman === "tiket") {
    return <MainLayout judul="Tiket Saya" aktif="tiket"><DetailTiket /></MainLayout>;
  }
  if (halaman === "dashboard") {
    return <MainLayout judul="Dashboard" aktif="dashboard">{sessionStorage.getItem("peran") === "DOSEN" ? <DashboardDosen /> : <Dashboard />}</MainLayout>;
  }
  return <MainLayout judul="QDEMIC"><p>Halaman ini belum dibuat.</p></MainLayout>;
}
