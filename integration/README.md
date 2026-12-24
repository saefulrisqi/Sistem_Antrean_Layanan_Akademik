# QDEMIC · Lapisan Integrasi Terverifikasi (Portal Mahasiswa & Administrator)

Versi Functional Integration Only pada commit [`bba86ea`](https://github.com/saefulrisqi/Sistem_Antrean_Layanan_Akademik/commit/bba86ea088d9e894f50bed2b8b5f826f0a17d135c2bb893190a9e7a5603b7c97) (incremental update dari `c23994b`, 24 Desember 2026). Seluruh adapter, perbaikan keamanan/konkurensi, binding deklaratif, hasil build React, dan pengujian berada di dalam folder `integration/`. Tidak ada satu baris pun file asli anggota lain yang diubah.

## Cara Menjalankan di Windows 11

1. Pastikan folder `integration/` sejajar dengan `ai/`, `algorithms/`, `bendase/`, `frontend/`, `knowledge_base/`, dan `service_templates/`.
2. Gunakan Python 3.12+ (dengan `pip` dan *Add Python to PATH*). Node.js **tidak** wajib untuk menjalankan aplikasi karena build React produksi sudah tersedia di `integration/site/`.
3. Pilih salah satu cara:
   - Klik dua kali **`integration/START.bat`**
   - Atau jalankan dari akar proyek:
     ```powershell
     python integration/run.py
     ```
4. Pada pemakaian pertama, launcher menyiapkan virtual environment privat di `%USERPROFILE%\.qdemic\runtime-...` dan memasang dependensi.
5. Buat sandi latihan minimal 8 karakter (tidak tampil saat diketik) dan ketik ulang. Seluruh akun demo hasil seed memakai sandi ini.
6. Masuk di `http://127.0.0.1:8000/#login`:
   - **Mahasiswa:** `MHS001` atau `MHS002` (portal mahasiswa lengkap).
   - **Administrator:** `ADM001` (dashboard admin & visualisasi algoritma terhubung langsung ke API nyata, tanpa data statis).
7. Tekan `Ctrl+C` di terminal untuk berhenti dengan bersih. Database SQLite (mode `WAL`) dan lampiran tetap tersimpan setelah aplikasi ditutup atau di-restart.

Opsi tambahan:
- Port lain jika 8000 sibuk: `python integration/run.py --port 8010` (atau `integration\START.bat --port 8010`)
- Tanpa membuka browser otomatis: `python integration/run.py --no-browser`
- Jalankan seluruh 96 pengujian otomatis: `python integration/run.py --test`
- Folder database terpisah: atur env `QDEMIC_INTEGRATION_HOME` sebelum menjalankan launcher.

## Lingkup Peran Saat Ini

- **Mahasiswa (`STUDENT`):** seluruh tampilan asli `frontend/src/pages/{Auth,Dashboard,BuatPengajuan,DetailTiket,Riwayat,Notifikasi}.jsx` diikat ke API backend lewat 21 binding deklaratif di `integration/bindings/bindings.json` saat staging build. Tidak ada file duplikat UI di `integration/`.
- **Administrator (`ADMIN`):** seluruh tampilan asli `frontend/src/pages/admin/{Admin,Visualisasi}.jsx` diikat ke endpoint nyata `/api/v1/admin/*`, ubah prioritas manual `/api/v1/tickets/{id}/priority`, unduhan PDF/Excel, dan simulasi `LinkedQueue` FIFO vs `PriorityQueue` Binary Min-Heap tanpa memakai `data.json` statis.
- **Dosen (`LECTURER`) & Petugas (`OFFICER`):** endpoint API backend dan `officerService` di `integration/services/endpoints.js` sudah siap; UI khusus kedua peran tersebut belum tersedia di `frontend/` sehingga portal menampilkan pemberitahuan penantian komponen asli anggota.

## Verifikasi & Build Ulang

```powershell
python integration/verify.py
python integration/run.py --test
python testing/cek_json.py
python testing/cek_relasi.py
python integration/build_ui.py --check
python integration/build_ui.py --lint
```

## Dokumentasi Functional Integration Only

- [docs/FRONTEND_BINDINGS.md](docs/FRONTEND_BINDINGS.md) — arsitektur `services/`, `adapters/`, `hooks/`, dan daftar 21 anchor binding
- [docs/FRONTEND_UPDATE.md](docs/FRONTEND_UPDATE.md) — cara memperbarui `frontend/` (`git pull` → `build_ui.py` → `run.py`), deteksi manifest SHA-256, dan penanganan error binding
- [docs/VISUAL_COMPARISON.md](docs/VISUAL_COMPARISON.md) — perbandingan visual `frontend/` mentah vs integrasi di 5 viewport + temuan CSS asli
- [docs/REGRESSION_TEST.md](docs/REGRESSION_TEST.md) — hasil 91 pengujian otomatis, uji propagasi pembaruan frontend, dan Playwright Chrome
- [docs/UI_PENDING.md](docs/UI_PENDING.md) — fitur PRD yang menunggu komponen UI asli Anggota 2 (mahasiswa, dosen, petugas, admin)
- [docs/AUDIT.md](docs/AUDIT.md) — temuan audit independen historis
- [docs/INTEGRASI.md](docs/INTEGRASI.md) — arsitektur adapter backend, worker pool 7 agen, SQLite WAL, dan validasi NIM/NIDN
- [docs/PENGUJIAN.md](docs/PENGUJIAN.md) — riwayat hasil pengujian putaran sebelumnya
- [docs/WORKFLOW.md](docs/WORKFLOW.md) — siklus tiket, aturan bisnis PRD/ERD, kuota, dan aging 180 menit
- [docs/KOMPATIBILITAS.md](docs/KOMPATIBILITAS.md) — kompatibilitas Python 3.12, Windows 11, dan SHA-256 `originals.json`
- [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) — daftar masalah pada file asli anggota
- [docs/CHANGELOG.md](docs/CHANGELOG.md) — riwayat perubahan lapisan integrasi
