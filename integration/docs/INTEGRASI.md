> **Arsip versi sebelumnya.** Untuk build empat peran, gunakan [panduan saat ini](../README.md) dan [hasil pengujian terbaru](VERIFIKASI.md).

# Catatan Integrasi · 24 Desember 2026

## Arsitektur Sambungan

```text
React (integration/site: Portal Mahasiswa + Portal Admin)
  → Cookie Sesi HttpOnly + X-CSRF-Token (/api/v1/*)
  → Validasi Pola Server-Side NIM/NIDN (portal.py before_request)
  → Flask Backend (bendase/backend)
  → SQLite Persisten WAL (portal.sqlite3, PRAGMA foreign_keys=ON, journal_mode=WAL)
  → Penjadwal Konkuren Terkunci (portal.py → queue_bridge.py → algorithms/*)
  → Sanitasi Payload Tanpa PII (bendase/backend/tickets/processing/payload.py)
  → Knowledge Base & Template Ketat (catalog.py → ai/integration.py)
  → Penyesuaian Urutan Opsional (responder.py → ai/ai_service.py jika QDEMIC_9ROUTER=1)
  → Penyimpanan Hasil Tahan Gangguan via Hooks (bendase/backend/tickets/hooks.py)
```

## Modul di `integration/`

- `portal.py`: inisialisasi Flask, SQLite `WAL`, seed demo + katalog atomik, validasi server-side `pattern` (`nim`/`nidn`), endpoint `/api/v1/student/summary` (termasuk `positions` dan `estimates` langsung dari `WaitTimeEstimator`), lock penjadwal `qdemic_tick_lock`, *claim batch* tahan pembatalan serentak, `ThreadPoolExecutor` hingga `ai_max_concurrency` (7 agen AI), retry `OperationalError` per tiket di `_finish_one`, rute `/favicon.ico`, dan penanganan port sibuk.
- `compat.py`: memperbaiki *in-memory* `SyntaxError` Python 3.12 pada `algorithms/multi_server_scheduler.py:431-432` tanpa mengubah file asli.
- `queue_bridge.py`: menjembatani snapshot DB ke struktur data manual Anggota 4 (`LinkedQueue`, `BinaryMinHeap`, `PriorityQueue`, `AgingManager` 180 menit operasional, `OperatingCalendar`, `MovingAverageTracker`, `WaitTimeEstimator`, `MultiServerScheduler`, `OfficerAssigner`, `compare_fifo_and_priority`).
- `catalog.py`: mengimpor 4 kategori dan 16 layanan Anggota 6 ke SQLite serta membatasi jawaban otomatis hanya pada topik panduan yang terverifikasi (`101`, `106`, `108`, `109`, `203`, `205`), sisanya dieskalasi ke petugas.
- `responder.py`: memeriksa environment live sebelum mengizinkan pemilihan urutan `SYARAT`/`PANDUAN` lewat 9Router tanpa pernah mengirim PII.
- `web/main.jsx`, `Submission.jsx`, `Ticket.jsx`, `AdminPortal.jsx`, `api.js`, `portal.css`: catatan historis antarmuka Mahasiswa sesuai `desain(png)/mahasiswa/` (sebelumnya `design (png)/halaman mahasiswa/`) serta antarmuka Administrator sesuai tata letak `frontend/src/pages/admin/` yang sepenuhnya terhubung ke `/api/v1/admin/*` (tanpa `data.json` statis).
- `build_ui.py`: membangun bundle produksi ke `integration/site/` memakai direktori staging sementara sehingga `frontend/` tetap utuh.
- `run.py` & `START.bat`: launcher Windows 11 dengan bootstrap venv di `%USERPROFILE%\.qdemic\runtime-...`.
- `verify.py`, `originals.json`, `originals_81f5024.json`: pemeriksaan integritas SHA-256 seluruh 152 berkas asli repo.
