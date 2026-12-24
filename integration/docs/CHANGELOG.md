> **Arsip versi sebelumnya.** Untuk build empat peran, gunakan [panduan saat ini](../README.md) dan [hasil pengujian terbaru](VERIFIKASI.md).

# Changelog Lapisan Integrasi

## 24 Desember 2026 — Incremental Update Baseline `bba86ea`

- **Manifest integritas diperbarui:** mengarsipkan `originals_c23994b.json` (152 berkas), memperbarui `originals.json` ke commit `bba86ea` (153 berkas: perubahan `ai/config.py`, `ai/integration.py`, serta penambahan `docs/AI.md`), dan memperbarui label `verify.py`.
- **Cegah panggilan 9Router ganda & kebocoran PII (`catalog.py`):** menambahkan `_LOCAL_MATCH_LOCK` untuk menonaktifkan `ai.integration._router_enabled` secara thread-safe selama pencocokan KB lokal di `catalog.answer()`, sehingga `catalog.answer()` selalu 0 panggilan eksternal dan `responder.py` menjadi satu-satunya gerbang opsional 9Router (hanya mengirim label maksud tetap `persyaratan`/`panduan`).
- **Pembacaan `ai/.env` (`responder.py`):** mengimpor `ai.config` terlebih dahulu di `select_style()` agar `config._load_dotenv()` memuat `ai/.env` sebelum pengecekan env live; mode lokal tetap default kecuali `QDEMIC_9ROUTER=1`.
- **Pengujian baru (`test_ai_bba86ea.py`):** menambah 5 tes untuk pencegahan double-call 9Router, mode lokal aman, thread-safety 7 worker, `_load_dotenv()`, dan pemanggilan aman `select_style()`. Total pytest: **96 lulus** (51 backend + 45 integrasi).

## 24 Desember 2026 — Refactor Functional Integration Only (`c23994b`)

- **Hapus duplikasi antarmuka:** mengganti dan menghapus `integration/web/` (`AdminPortal.jsx`, `main.jsx`, `Submission.jsx`, `Ticket.jsx`, `portal.css`, `api.js`) dengan lapisan fungsional terpisah: `integration/services/`, `integration/adapters/`, `integration/hooks/`, dan `integration/bindings/`.
- **Binding deklaratif berbasis anchor eksak (`bindings/bindings.json`, `bindings/apply_bindings.py`):** 21 anchor eksak tanpa regex/nomor baris, diterapkan hanya pada salinan staging sementara sehingga `frontend/` asli, `index.css`, `index.html`, `public/*`, `MainLayout.jsx`, `Sidebar.jsx`, dan `StatCard.jsx` tetap 100% utuh.
- **Manifest & Atomic Build (`build_ui.py`, `run.py`):** menambahkan SHA-256 `.frontend_manifest.json`, flag `--check`, `--source`, `--out`, `--spec`, `--lint`, pemeriksaan otomatis di `run.py`, dan swap atomik `.site.new` → `site/` agar build gagal tidak pernah menghapus build valid terakhir.
- **Keamanan & ketepatan visual:** menghapus fallback kata sandi `"QDEMIC-Temp123!"` dari `adminAdapter.js` (diganti `formKolomTambah` wajib minimal 8 karakter), serta memperbaiki label bobot prioritas terbalik pada binding `Visualisasi.jsx` (`LOW (1)`, `MEDIUM (2)`, `HIGH (3)`).
- **Pengujian & dokumentasi:** menambah `integration/test_frontend_bindings.py` (7 pengujian; total **91 pytest lulus**), verifikasi visual Chrome 5 viewport terhadap build mentah `frontend/`, serta dokumen `FRONTEND_BINDINGS.md`, `FRONTEND_UPDATE.md`, `VISUAL_COMPARISON.md`, `REGRESSION_TEST.md`, dan `UI_PENDING.md`.

## 24 Desember 2026 — Putaran Audit Independen & Integrasi Admin (`c23994b`)

- **Validasi server-side NIM/NIDN (`portal.py`):** menambahkan `@app.before_request` `enforce_form_patterns` untuk menolak input teks yang melanggar `pattern` (`[0-9]+`) pada `POST /api/v1/tickets` (JSON & multipart) dan `PATCH /api/v1/tickets/{id}` dengan `422 VALIDATION_ERROR`.
- **Ketahanan konkurensi & SQLite WAL (`portal.py`):**
  - Mengaktifkan `PRAGMA journal_mode=WAL` dan `PRAGMA synchronous=NORMAL` pada `portal.sqlite3`.
  - Menambahkan lock penjadwal per-app (`qdemic_tick_lock`).
  - Memperbaiki `_claim_batch` agar melewati (`continue`) tiket yang baru dibatalkan/diedit (`404`/`409`) sehingga agen AI tetap mengklaim tiket menunggu berikutnya.
  - Memperkuat `_finish_one` dengan 3× retry `sqlite3.OperationalError` dan isolasi `"DB_ERROR"` per penugasan agar batch paralel 7 agen tidak menggugurkan hasil tiket lain.
- **Estimasi seketika (`portal.py`, `web/main.jsx`):** menyertakan `estimates` dari `WaitTimeEstimator` pada `/api/v1/student/summary`.
- **Integrasi Portal Admin (`web/AdminPortal.jsx`, `web/main.jsx`, `web/portal.css`):** menyambungkan antarmuka Admin dari PR #2 (`Admin.jsx` + `Visualisasi.jsx`) ke seluruh endpoint nyata `/api/v1/admin/*`, ubah prioritas manual `/api/v1/tickets/{id}/priority`, unduhan PDF/Excel nyata, dan simulasi `LinkedQueue` FIFO vs `PriorityQueue` Binary Min-Heap tanpa memakai `data.json` statis.
- **Suite Audit Independen (`test_independent_audit.py`):** menambah 7 pengujian regresi & beban (termasuk 30 pengguna bersamaan lintas 3 prioritas, double-submit serentak, race batal-klaim, gangguan DB, restart, audit 0 kebocoran PII, dan ekspor laporan). Total pytest aktual: **84 lulus** (51 backend + 33 integrasi).

## 24 Desember 2026 — Penyempurnaan Awal (`c23994b`)

- Pembaruan manifest `originals.json` ke 152 berkas `c23994b` (arsip `originals_81f5024.json`), *worker pool* `ThreadPoolExecutor`, guard `catalog.py` & `responder.py`, kesetiaan UI mahasiswa terhadap `design (png)/halaman mahasiswa/`, dan 7 tes di `test_extended.py`.

## Baseline Historis Codex (`81f5024`)

- Pembuatan awal folder `integration/` dengan 19 pengujian integrasi dan portal mahasiswa.
