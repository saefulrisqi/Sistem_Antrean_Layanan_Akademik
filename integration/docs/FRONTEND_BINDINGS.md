> **Arsip versi sebelumnya.** Untuk build empat peran, gunakan [panduan saat ini](../README.md) dan [hasil pengujian terbaru](VERIFIKASI.md).

# Dokumentasi Binding Fungsional (`FRONTEND_BINDINGS.md`)

Seluruh antarmuka visual aplikasi diambil langsung dari folder `frontend/` asli milik Anggota 2. Folder `integration/` hanya menambahkan lapisan fungsional di direktori staging sementara tanpa mengubah satu baris pun file di dalam `frontend/`.

## Arsitektur Lapisan Fungsional

- `integration/services/api.js` — HTTP client terpusat dengan cookie sesi (`credentials: "same-origin"`), header `X-CSRF-Token`, `cache: "no-store"`, helper paginasi `fetchAll()`, dan penanganan error HTTP.
- `integration/services/endpoints.js` — Kontrak endpoint terpusat (`authService`, `studentService`, `adminService`, serta `officerService` yang siap dipakai saat UI petugas/dosen tersedia).
- `integration/adapters/format.js` — Pemetaan label Bahasa Indonesia (status, prioritas, event log), formatter `Asia/Jakarta` (WIB), kelas badge asli, serta `parseHashRoute()`.
- `integration/adapters/ticketAdapter.js` — Pengelompokan layanan `/api/v1/services`, pembentukan payload multipart `POST /api/v1/tickets`, pengayaan detail tiket, indikator tahapan, dan notifikasi.
- `integration/adapters/adminAdapter.js` — Daftar menu admin (`ADMIN_MENU_ITEMS`), loader/mutator 11 tab tabel admin, validasi kata sandi awal minimal 8 karakter (tanpa kata sandi hardcode), serta adapter `mapVisualisasiStages()`.
- `integration/hooks/useSession.jsx`, `useStudentData.js`, `useAdminData.js` — React hooks untuk manajemen sesi, data mahasiswa, dan data admin.
- `integration/bindings/bindings.json` — Daftar 21 binding deklaratif berbasis anchor teks eksak (tanpa regex dan tanpa nomor baris).
- `integration/bindings/apply_bindings.py` — Mesin penerap binding yang menormalisasi CRLF/LF, memverifikasi setiap anchor muncul tepat 1 kali (`count == 1`), dan melaporkan rincian kegagalan terstruktur (`binding_id`, `file`, `component`, `cause`, `recommendation`).

## File `frontend/` yang Dipertahankan 100% Utuh (Tanpa Transformasi)

- `index.html`, `vite.config.js`, `package.json`, `package-lock.json`
- `public/*` (`qdemic-icon.png`, `qdemic-logo.jpeg`, `favicon.svg`, `icons.svg`)
- `src/index.css` (seluruh warna, font, layout, spacing, border radius, animasi, dan media query dipertahankan utuh)
- `src/components/dashboard/StatCard.jsx`
- `src/components/navigation/MainLayout.jsx`
- `src/components/navigation/Sidebar.jsx`
- `src/pages/admin/data.json` (tetap ada di disk, tidak lagi diimpor ke bundle produksi)

## Daftar 21 Binding Aktif

| File `frontend/` | Komponen | ID Binding | Fungsi yang Dihubungkan |
| --- | --- | --- | --- |
| `src/main.jsx` | `main` | `main-session-provider` | Membungkus `<App />` dengan `SessionProvider` |
| `src/App.jsx` | `App` | `app-imports`, `app-routing` | Penjagaan sesi backend, otorisasi peran (`STUDENT`/`ADMIN`/role pending), rute `#tiket/<id>` |
| `src/pages/Auth.jsx` | `Auth` | `auth-import`, `auth-submit-handler`, `auth-error-and-submit-button` | `POST /api/v1/session`, redirect berdasar `role_code`, pesan error inline |
| `src/components/navigation/Navbar.jsx` | `Navbar` | `navbar-import`, `navbar-session-state`, `navbar-bell-role`, `navbar-display-name`, `navbar-logout-action` | Nama/peran user aktual, ikon lonceng berbasis peran, `DELETE /api/v1/session` |
| `src/pages/Dashboard.jsx` | `Dashboard` | `dashboard-bind` | 4 `StatCard`, tiket aktif teratas, posisi/estimasi tunggu, aktivitas terbaru |
| `src/pages/BuatPengajuan.jsx` | `BuatPengajuan` | `submission-bind` | Kategori/layanan dari `/api/v1/services`, field dinamis `form_schema`, upload multipart, popup `ticket_number` aktual |
| `src/pages/DetailTiket.jsx` | `DetailTiket` | `ticket-detail-bind` | Detail tiket aktual, link lampiran berotorisasi, posisi/estimasi, tahapan, modal `cancel` |
| `src/pages/Riwayat.jsx` | `Riwayat` | `history-bind` | Daftar `GET /api/v1/tickets?scope=history`, klik kartu membuka `#tiket/<id>` |
| `src/pages/Notifikasi.jsx` | `Notifikasi` | `notifications-bind` | Daftar `GET /api/v1/notifications`, klik menandai dibaca (`PATCH`) dan membuka tiket |
| `src/pages/admin/Admin.jsx` | `Admin`, `Ringkasan`, `Tabel` | `admin-imports`, `admin-ringkasan`, `admin-tabel`, `admin-route-check` | Menghapus impor `data.json`; menghubungkan 4 KPI, 7 agen AI, distribusi prioritas, antrean terbaru, 11 tab CRUD, dan ekspor PDF/Excel |
| `src/pages/admin/Visualisasi.jsx` | `Visualisasi` | `visualisasi-bind` | Antrean aktif `/api/v1/admin/queue` atau simulasi `/api/v1/admin/simulations` (Priority Queue Binary Min-Heap vs FIFO LinkedQueue), bobot tetap `LOW (1)`, `MEDIUM (2)`, `HIGH (3)` |

## Pemetaan Kolom Tambah Pengguna & Petugas

Pada dialog `Tambah` di tab `pengguna` dan `petugas`, `adminAdapter.js` menyediakan `formKolomTambah` agar admin memasukkan kata sandi awal (minimal 8 karakter, `<input type="password">`) tanpa kata sandi default/hardcode di kode.
