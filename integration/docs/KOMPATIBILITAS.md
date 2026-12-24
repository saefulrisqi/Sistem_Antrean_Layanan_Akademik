> **Arsip versi sebelumnya.** Untuk build empat peran, gunakan [panduan saat ini](../README.md) dan [hasil pengujian terbaru](VERIFIKASI.md).

# Catatan Kompatibilitas & Perubahan Baseline

## Lingkungan Teruji

- Sistem operasi: Windows 11
- Python: `3.12.10` (`py -3.12` / `python`)
- SQLite bawaan Python 3.12 (mendukung `STRICT` dan JSON)
- Dependensi terkunci di `integration/requirements.txt` (mengacu `../bendase/backend/requirements.txt` + `requests==2.34.2`)
- Build ulang UI (opsional, hanya untuk pengembang): Node.js `v24.24.0` + npm `11.21.3`
- Browser QA: Google Chrome (headless via Playwright pada venv pengujian terpisah — tidak masuk `integration/requirements.txt`)

## Kompatibilitas Modul Algoritma (`compat.py`)

- `algorithms/multi_server_scheduler.py` baris 431–432 masih memiliki `SyntaxError` di Python 3.12 pada commit `c23994b`:
  `for code in sorted(self._agents) if not only_enabled or (agent := self._agents[code]).enabled for agent in (self._agents[code],)`
- `integration/compat.py` mencoba impor normal lebih dulu. Jika pola `SyntaxError` tersebut ditemukan, ekspresi diperbaiki **hanya di memori** menjadi `if not only_enabled or self._agents[code].enabled`.
- Saat Anggota 4 memperbaiki file aslinya, `compat.py` otomatis memakai jalur impor normal tanpa konflik.

## Kompatibilitas Windows 11

- `integration/START.bat` dan `integration/run.py` mendukung path berspasi (`cd /d "%~dp0"`, kutip pada argumen `"run.py"`), UTF-8 (`PYTHONUTF8=1`), dan tanpa `__pycache__` (`PYTHONDONTWRITEBYTECODE=1`).
- Virtual environment dibuat di luar folder repositori (`%USERPROFILE%\.qdemic\runtime-...`) agar repositori dan ZIP tetap bersih.
- Port sibuk ditangani dengan menangkap `(OSError, SystemExit)` dan pesan ramah Bahasa Indonesia.
- File CSS Google Fonts eksternal dihapus saat staging build (`build_ui.py`) sehingga tampilan tetap konsisten tanpa akses CDN.

## Transisi Baseline `originals.json`

- Arsip historis baseline Codex: `integration/originals_81f5024.json` (150 berkas pada commit `81f5024`).
- Perubahan sah anggota di antara `81f5024` → `c23994b` (PR #2 oleh `Fyanzz55`):
  - Diubah: `frontend/src/index.css`, `frontend/src/pages/admin/Admin.jsx`, `frontend/src/pages/admin/data.json`
  - Ditambahkan: `LICENSE`, `frontend/src/pages/admin/Visualisasi.jsx`
- Manifest aktif baru: `integration/originals.json` (152 berkas pada commit `c23994b`).
- Pemeriksaan hash mengabaikan perbedaan line ending CRLF vs LF pada berkas teks (biner PNG/JPEG dihitung apa adanya).
