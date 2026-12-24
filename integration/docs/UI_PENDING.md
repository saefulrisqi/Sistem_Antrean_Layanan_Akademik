> **Arsip versi sebelumnya.** Untuk build empat peran, gunakan [panduan saat ini](../README.md) dan [hasil pengujian terbaru](VERIFIKASI.md).

# Daftar Fitur Menunggu UI Asli (`UI_PENDING.md`)

Sesuai keputusan arsitektur **Functional Integration Only**, `integration/` tidak membuat halaman, modal, sidebar, maupun desain pengganti untuk fitur PRD yang belum memiliki komponen UI asli di `frontend/` (commit `c23994b`). Endpoint backend dan adapter di `integration/` tetap dipertahankan dan siap disambungkan begitu Anggota 2 menambah komponen resminya.

## 1. Halaman Mahasiswa (`frontend/` belum menyediakan komponen)

| Fitur PRD | Status Backend & Adapter | Kekurangan di `frontend/` |
| --- | --- | --- |
| Edit tiket saat status `WAITING` | Siap (`PATCH /api/v1/tickets/<id>`, reset aging, validasi `pattern`) | Belum ada form edit di `DetailTiket.jsx` |
| Unggah lampiran tambahan pada tiket aktif | Siap (`POST /api/v1/tickets/<id>/attachments`) | `DetailTiket.jsx` hanya menampilkan daftar lampiran yang sudah ada |
| Tampilan jawaban AI / percakapan dua arah | Siap (`GET/POST /api/v1/tickets/<id>/messages`) | Belum ada panel pesan / form kirim pesan di `DetailTiket.jsx` |
| Tombol `Masalah selesai` (tutup & kembalikan kuota) | Siap (`POST /api/v1/tickets/<id>/resolve`) | Belum ada tombol di `DetailTiket.jsx` |
| Tombol `Minta bantuan petugas` (eskalasi) | Siap (`POST /api/v1/tickets/<id>/escalate`) | Belum ada tombol/alasan eskalasi di `DetailTiket.jsx` |
| Penilaian (rating) tiket selesai | Siap (`POST /api/v1/tickets/<id>/rating`) | Belum ada form rating di `DetailTiket.jsx` |
| Pembukaan kembali tiket (`reopen`) | Siap (`POST /api/v1/tickets/<id>/reopen`) | Belum ada tombol reopen di `DetailTiket.jsx` |
| Halaman Profil & ubah kata sandi | Siap (`GET /api/v1/me`, `PATCH /api/v1/me/password`) | `Sidebar.jsx` belum memiliki tautan `Profil`; `Navbar.jsx` hanya punya `Log out →` |
| Halaman daftar `Antrean` terpisah | Siap (`/api/v1/student/summary` + `/api/v1/tickets?scope=active`) | `Sidebar.jsx` belum memiliki tautan `Antrean` (berbeda dengan `desain(png)/mahasiswa/04 - Dashboard Mahasiswa.png`) |
| Kolom terpisah `Judul Pengajuan` | Tidak ada kolom `title` terpisah di ERD/backend | `BuatPengajuan.jsx` memiliki input `Judul Pengajuan`; nilai digabung sebagai baris pertama `description` agar tidak hilang |
| Field `Email / NIM` & `Lupa kata sandi?` | Backend menggunakan `login_id` (`MHS001`, `ADM001`, dst.); reset sandi dilakukan Admin sesuai PRD | Label/placeholder `Auth.jsx` masih `Email / NIM` & tautan `Lupa kata sandi?` belum punya halaman khusus |
| Menu `Ingat saya` | Sesi menggunakan cookie HttpOnly sisi server | Checkbox `Ingat saya` di `Auth.jsx` belum mengubah masa berlaku sesi server |

## 2. Peran Dosen (`LECTURER`) dan Petugas (`OFFICER`)

| Peran | Status Backend & Adapter | Status Frontend (`c23994b`) |
| --- | --- | --- |
| `LECTURER` | Siap (filter layanan dosen 7 layanan, kuota, tiket, notifikasi) | Belum ada halaman/route asli di `frontend/` (login menampilkan pesan penantian komponen asli) |
| `OFFICER` | Siap (`integration/services/endpoints.js` → `officerService`: `tickets`, `accept`, `transfer`, `complete`, `sendMessage`) | Belum ada halaman/route asli di `frontend/` (login menampilkan pesan penantian komponen asli) |

## 3. Halaman Admin (`frontend/src/pages/admin/Admin.jsx`)

| Fitur PRD | Status Backend & Adapter | Keterbatasan pada Komponen Asli |
| --- | --- | --- |
| Filter rentang tanggal laporan (`from`, `to`) | Siap (`adminService.report(from, to)` & `reportDownloadUrl(fmt, from, to)`) | Tab `laporan` asli hanya memiliki kolom tabel dan tombol `PDF · Excel` tanpa input tanggal |
| Formulir edit penuh `Knowledge Base` (`content`, `answer_template`) | Siap (`PATCH /api/v1/admin/knowledge-base/<id>`) | Modal `Tabel` asli hanya mengedit kolom yang tampil di tabel (`title`), sehingga belum menampilkan textarea `content` dan `answer_template` |
| Manajemen layanan (`services`) terpisah dari `kategori` | Siap (`adminService.services()`, `updateService()`) | Menu asli hanya memiliki tab `kategori` tanpa tab khusus ubah `default_priority` / `spm_minutes` layanan |
| Visualisasi kontrol waktu/jeda pada antrean aktif | Siap (`/api/v1/admin/queue` dan `/api/v1/admin/simulations`) | Saat DB berisi tiket aktif, `Visualisasi.jsx` menampilkan snapshot Binary Min-Heap aktual (1 tahap). Saat DB kosong, menampilkan 2 tahap simulasi (Priority Queue vs FIFO) |
| Pengaturan sesi otomatis & toggle notifikasi | Belum ada setting tersebut di `/api/v1/admin/settings` backend | Tab `sistem` menampilkan nilai aktual backend (`ai_max_concurrency`, `estimate_sample_size`, `timezone`, batas 3 tiket) |
| Ekspor grafik/riwayat per periode dari `data.json` | Laporan dihitung langsung dari DB aktual | Baris statis `"Statistik tiket Des 2026"` dsb. diganti indikator aktual `/api/v1/admin/reports` |
