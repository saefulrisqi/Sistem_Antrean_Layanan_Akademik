> **Arsip versi sebelumnya.** Untuk build empat peran, gunakan [panduan saat ini](../README.md) dan [hasil pengujian terbaru](VERIFIKASI.md).

# Perbandingan Visual (`VISUAL_COMPARISON.md`)

Pengujian membandingkan build **`frontend/` mentah tanpa modifikasi** (`http://127.0.0.1:18081`) melawan hasil build **integrasi fungsional `integration/site/`** (`http://127.0.0.1:18082` terhubung ke Flask + SQLite WAL + worker pool 7 agen AI) menggunakan Chromium/Playwright pada 5 ukuran layar.

## Ringkasan CSS & Aset

- File CSS hasil build identik **byte-for-byte**: `index-DIOK0U0E.css` (`6.75 kB`, `gzip: 2.16 kB`) pada build mentah maupun build integrasi.
- Seluruh aset `public/` (`qdemic-icon.png`, `qdemic-logo.jpeg`, `favicon.svg`, `icons.svg`), warna, font (`Plus Jakarta Sans`), layout, sidebar, navbar, footer, ukuran tombol, radius, dan modal tidak diubah.
- Horizontal overflow (`scrollWidth > innerWidth + 1`): **0** temuan pada `1920×1080`, `1366×768`, `1280×720`, `390×844`, dan `375×667` (landing, dashboard mahasiswa, dashboard admin).

## Perbandingan Halaman Demi Halaman (`1366×768`)

| Halaman | Kesamaan Visual | Perbedaan (Data Aktual vs Desain) |
| --- | --- | --- |
| Landing (`/`) | Identik piksel demi piksel | Tidak ada perbedaan |
| Login (`/#login`) | Identik piksel demi piksel | Saat login gagal, muncul teks error inline `<p role="alert">` dari backend (`Identitas atau kata sandi salah.`) |
| Dashboard Mahasiswa | Identik struktur, warna, sidebar, navbar, kartu, footer | Data contoh (`User`, `2/1/1/14`, `T-024`) diganti data aktual (`MHS001`, `Layanan sedang buka (Asia/Jakarta)`, `1/1/0/0`, `B001 Prioritas Sedang Menunggu`, `Posisi ke-1 • Estimasi tunggu ± 0 menit • Konsultasi Tugas Akhir`, aktivitas aktual) |
| Buat Pengajuan | Identik `.card.pengajuan` dan modal sukses | Dropdown diisi layanan `/api/v1/services`; saat layanan dipilih, muncul field dinamis `form_schema` (`NIM`, `Judul Tugas Akhir`, `Topik Konsultasi`) memakai gaya `<label>`/`<input>` asli; popup menampilkan nomor tiket aktual `B001` |
| Detail Tiket | Identik 2 kartu `.detail` dan badge | Menampilkan tiket aktual `B001`, waktu WIB aktual (`24 Des 2026, 10.04 WIB`), posisi antrean, estimasi, dan status tahapan dinamis |
| Riwayat | Identik `.card.sempit` | Menampilkan keadaan kosong jujur (`Belum ada riwayat tiket.`) saat belum ada tiket selesai/batal |
| Notifikasi | Identik `.card.sempit` | Menampilkan notifikasi aktual hasil worker pool AI (`Jawaban AI tersedia`, `Baru`, `Tiket #1`, `24 Des 2026, 10.04 WIB`) |
| Admin Dashboard | Identik sidebar 13 menu, KPI, badge agen, `<meter>`, tabel | Data contoh (`128/18/24/86`, `2 dari 7 tersedia`) diganti data DB aktual (`Total tiket 1`, `7 dari 7 tersedia`, distribusi `Sedang 1`, tabel `Belum ada tiket menunggu.` karena `B001` sudah berstatus `AI_RESPONDED`) |
| Visualisasi Algoritma | Identik `antrean-tiga`, `heap`, `Aturan Aging`, tabel | Menggunakan hasil `/api/v1/admin/simulations` (`A001–A002 HIGH (3)`, `B001–B002 MEDIUM (2)`, `C001–C004 LOW (1)`, rerata tunggu `5 menit`). Urutan pelayanan `C001 → C002 → B001 → A001 → ...` berasal langsung dari algoritma `simulation.py` karena `C001` datang lebih awal (09:00) saat agen kosong sebelum `A001` (09:04) |

## Perbedaan Bawaan pada `frontend/` Asli & `desain(png)/` (Tidak Diubah Sesuai Aturan)

1. **`frontend/src/index.css:73` — Landing page mobile (`390×844` dan `375×667`)**:
   Aturan `@media (max-width: 760px) { .auth-logo, .auth-teks { display: none; } }` menyembunyikan logo dan judul pada **build mentah maupun build integrasi**, sehingga halaman awal mobile hanya menampilkan latar biru tua dan tombol `LOGIN`. Perbaikan diserahkan ke Anggota 2.
2. **`frontend/src/index.css:56-57` — Login `1366×768`**:
   Pada mode `.is-login`, kotak putih `.auth-logo` sedikit menimpa bagian atas teks `<h1>QDEMIC</h1>` pada **build mentah maupun build integrasi**.
3. **Overlay modal pada form tinggi (`BuatPengajuan` setelah field dinamis tampil)**:
   Kelas `.latar { position: fixed; inset: 0; }` bekerja penuh pada viewport browser; pada screenshot `full_page=True` Playwright, tinggi overlay terbatas pada viewport (`768px`) sementara halaman memanjang ke bawah.
4. **Perbedaan `frontend/` terhadap `desain(png)/mahasiswa/`**:
   - `Sidebar.jsx` belum mencantumkan menu `Antrean` dan `Profil` (ada pada PNG mahasiswa).
   - Placeholder kolom `Deskripsikan Permasalahan*` di `BuatPengajuan.jsx` bertuliskan `Masukkan Judul Pengajuan` (bawaan file asli).
   - `Auth.jsx` memakai label `Email / NIM` sementara backend menerima `login_id` (`MHS001`, `ADM001`, dll.).
   - Halaman `DetailTiket.jsx`, `Riwayat.jsx`, dan `Notifikasi.jsx` belum memiliki panel AI/chat, tombol eskalasi/selesai, edit, rating, maupun reopen.

## Bug Integrasi yang Ditemukan & Diperbaiki Saat Inspeksi Visual

- Pada percobaan pertama `Visualisasi.jsx`, label bobot prioritas terbalik (`A001` tampil `LOW (1)`, `C001` tampil `HIGH (3)`) karena memakai konstanta pengurutan `PRIORITY_RANK`. Diperbaiki di `integration/bindings/bindings.json` menjadi `{ LOW: 1, MEDIUM: 2, HIGH: 3 }`, ditambah regression test di `integration/test_frontend_bindings.py`, lalu diverifikasi ulang pada screenshot dan assertion Playwright (`visualisasi_high_weight_3: true`).
