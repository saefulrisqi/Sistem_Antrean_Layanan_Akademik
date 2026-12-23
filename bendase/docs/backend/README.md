# Backend final Anggota 3 QDEMIC

Paket menggabungkan backend inti Codex dan modul tiket Antigravity. Satu aplikasi Flask melayani 51 kombinasi metode dan rute, dengan 16 tabel SQLite. Semua rute memakai awalan `/api/v1`. Server berjalan lokal di `http://127.0.0.1:8000`.

## Mulai di sini

Untuk menelusuri fitur, buka [peta kode backend](../../backend/README.md) atau [indeks 51 rute](RUTE.md).

1. Ekstrak isi ZIP ke satu direktori proyek. Pastikan `backend/`, `database/`, `docs/` dan `tests/` sejajar. Simpan salinan database lama sebelum menjalankan migrasi.
2. Ikuti [instalasi dan konfigurasi PowerShell atau WSL](core/README.md). Gunakan `DEMO_PASSWORD` hanya untuk membuat akun demo. Jangan unggah kredensial atau database aktif ke repositori.
3. Ikuti [login, katalog, admin, laporan dan CSRF](core/HTTP.md), kemudian [pengajuan, penugasan, pesan, lampiran dan penyelesaian](tickets/README.md).
4. Baca [kontrak antaranggota dan penjadwal](core/INTEGRASI.md) serta [ERD dan diagram kelas](core/DESAIN.md) sebelum memasang adapter lain.

## Verifikasi

Jalankan perintah berikut di lingkungan virtual dari akar proyek.

```text
python -m pip check
python -m pytest -q -ra -W error tests/backend_core tests/backend_tickets
```

[Audit dan perbaikan](AUDIT.md) menjelaskan temuan kedua implementasi. [Laporan pengujian aktual](core/PENGUJIAN.md) membedakan pengujian HTTP, database dan perilaku adapter uji.

Cakupan paket terbatas pada Anggota 3. Tanpa adapter dari Anggota 4 dan 5, akun, katalog, pengajuan, perubahan tiket menunggu dan administrasi tetap tersedia. Penjadwal tidak mengambil pekerjaan AI yang belum dapat dilayani. Tidak ada frontend, algoritma antrean, penyedia AI atau materi akademik resmi di dalam ZIP.
