> **Arsip versi sebelumnya.** Untuk build empat peran, gunakan [panduan saat ini](../README.md) dan [hasil pengujian terbaru](VERIFIKASI.md).

# Laporan Pengujian Aktual (Audit Independen) · 24 Desember 2026

Seluruh pengujian dijalankan secara aktual pada Windows 11 (Python `3.12.10`, Node `v24.24.0`, npm `11.21.3`, Google Chrome headless via Playwright) menggunakan SQLite sementara dan data fiktif.

## Hasil Sebelum vs Sesudah Perbaikan Audit

| Suite / Pemeriksaan | Sebelum Perbaikan Audit | Sesudah Perbaikan Audit |
|---|---|---|
| Backend `bendase/tests` | 51 lulus | **51 lulus** (`0` gagal) |
| Integrasi lama + extended | 26 lulus | **26 lulus** (`0` gagal) |
| Suite audit independen baru (`test_independent_audit.py`) | 2 lulus, **5 gagal (fase RED)** | **7 lulus** (`0` gagal) |
| **Total Pytest Otomatis** | 77 lulus (sebelum suite audit baru) | **84 lulus, 0 gagal, 0 dilewati** |
| Validasi JSON & relasi (`cek_json.py`, `cek_relasi.py`) | 14/14 JSON valid, 16 layanan valid | **14/14 JSON valid, 16 layanan valid** |
| Integritas SHA-256 (`verify.py`) | `152/152` cocok `c23994b` | **`152/152` cocok `c23994b`** |
| Lint sumber UI (`npx oxlint src`) | 17 file, 0 warning, 0 error | **18 file, 0 warning, 0 error** |
| Build produksi (`build_ui.py`) | Sukses | **Sukses** (21 modul) |
| `START.bat` aktual di Windows 11 | Hanya `--help` | **Server live HTTP `200` + `/api/v1/csrf` OK** |
| E2E Browser Chrome (Mahasiswa + Admin, 5 viewport) | Mahasiswa saja (Admin masih diblokir) | **Mahasiswa + 12 tab Admin + Simulasi Algoritma lulus (`0` error, `0` overflow)** |

## Rincian 7 Pengujian Baru di `integration/test_independent_audit.py`

1. `test_server_rejects_non_numeric_nim_and_nidn_on_create_and_edit`: menolak NIM/NIDN non-angka pada JSON `POST`, multipart `POST`, dan `PATCH` (`422 VALIDATION_ERROR`), serta menerima angka berawalan nol (`"0012470501"`).
2. `test_claim_batch_continues_past_concurrently_cancelled_ticket`: pembatalan tiket pertama oleh thread HTTP lain saat klaim berlangsung tidak menghentikan pengklaiman tiket berikutnya.
3. `test_batch_finish_survives_single_ticket_db_operational_error`: kegagalan `sqlite3.OperationalError` pada satu penugasan di batch paralel di-retry 3× lalu diisolasi sebagai `"DB_ERROR"` sehingga tiket lain dalam batch tetap tersimpan ke `AI_RESPONDED`.
4. `test_student_summary_provides_immediate_wait_estimates_and_wal_enabled`: memastikan `PRAGMA journal_mode == 'wal'` dan `/api/v1/student/summary` langsung mengembalikan `estimates` dari `WaitTimeEstimator`.
5. `test_thirty_concurrent_users_three_priorities_double_submit_and_restart`:
   - Pengajuan ganda serentak dari akun yang sama → tepat `[201, 409]` (`DUPLICATE_SERVICE`) + pembatalan mengembalikan kuota.
   - **30 pengguna berbeda (`MHS001`–`MHS030`)** mengirim tiket bersamaan lewat server HTTP threaded lintas **3 tingkat prioritas (`HIGH`/`A`, `MEDIUM`/`B`, `LOW`/`C`)** → `30/30` berhasil (`201`).
   - Seluruh 30 tiket diproses habis oleh worker pool 7 agen AI tanpa klaim/jawaban ganda dan `PRAGMA foreign_key_check` bersih.
   - Aplikasi di-restart pada direktori DB yang sama → seluruh 31 rekaman tetap utuh.
6. `test_ai_unavailable_missing_template_db_error_and_zero_pii_leak`:
   - Layanan tanpa template/KB → otomatis `ESCALATED`.
   - Kegagalan koneksi 9Router (`ConnectionError`) → fallback aman ke `TEMPLATE` lokal.
   - Audit kebocoran PII: email, nomor HP, NIM, `login_id`, judul sensitif, dan nomor tiket terbukti **tidak** muncul di payload AI maupun `activity_logs`.
   - Kegagalan `sqlite3.OperationalError` pada request HTTP mengembalikan `503 SERVICE_UNAVAILABLE` JSON rapi.
7. `test_admin_api_contracts_reports_export_and_manual_priority`: promosi prioritas manual oleh Admin mempertahankan nomor tiket awal, serta konsistensi laporan JSON, PDF (`%PDF-`), dan Excel (`PK`).
