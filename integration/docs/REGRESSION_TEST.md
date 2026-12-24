> **Arsip versi sebelumnya.** Untuk build empat peran, gunakan [panduan saat ini](../README.md) dan [hasil pengujian terbaru](VERIFIKASI.md).

# Laporan Uji Regresi (`REGRESSION_TEST.md`)

Seluruh angka di bawah berasal dari eksekusi aktual pada commit baseline `c23994b20dd106169065e578670acf5030be1ef29a5965384ce0e406f1b33d38` dengan database sementara dan tanpa mengubah satu baris pun file asli anggota.

## Ringkasan Suite Pengujian

| Suite / Pemeriksaan | Perintah / Target | Hasil Aktual | Status |
| --- | --- | --- | --- |
| Backend asli (`bendase/tests`) | `pytest -p no:cacheprovider -q tests` | `51 passed in 29.17s` | LULUS |
| Integrasi lama (`test_flow`, `test_catalog`, `test_queue_bridge`, `test_extended`, `test_independent_audit`) | Bagian dari `pytest -p no:cacheprovider -q integration` | `33 passed` | LULUS |
| Uji baru binding fungsional (`integration/test_frontend_bindings.py`) | `pytest -p no:cacheprovider -q integration/test_frontend_bindings.py` | `7 passed in 10.66s` (termasuk regression test bobot `Visualisasi`) | LULUS |
| Total pytest | `51 + 33 + 7` | **`91 passed, 0 failed, 0 skipped`** | LULUS |
| Lint frontend staging | `python integration/build_ui.py --lint` (`oxlint src`) | `0 warnings and 0 errors` (22 file, 96 aturan) | LULUS |
| Build frontend staging | `vite build` | `36 modules transformed`, `index-DIOK0U0E.css` (`6.75 kB`), `index-D5siSwFS.js` (`260.34 kB`) | LULUS |
| Validitas JSON | `python testing/cek_json.py` | `14/14` valid, `0` gagal | LULUS |
| Relasi data antarfile | `python testing/cek_relasi.py` | 16 layanan, 33 template, 165 dataset, 16 formulir/jawaban/syarat/prosedur, 10 info akademik, 4 dokumen | LULUS |
| Integritas file asli | `python integration/verify.py` | `152/152 berkas sesuai commit c23994b` | LULUS |
| E2E & perbandingan visual Playwright Chrome | `visual_compare_qa.py` (`1920×1080`, `1366×768`, `1280×720`, `390×844`, `375×667`) | 0 network error tak terduga, 0 horizontal overflow, seluruh 11 tab admin + Visualisasi + PDF `200` + XLSX `200` | LULUS |

## Rincian 7 Uji Baru (`integration/test_frontend_bindings.py`)

1. `test_real_frontend_matches_originals_and_has_no_binding_errors` — memastikan SHA-256 seluruh file `frontend/` cocok dengan `originals.json` dan seluruh 21 anchor binding berhasil diterapkan pada salinan staging.
2. `test_check_status_and_propagation_on_temp_frontend` — menyimulasikan perubahan CSS (`.qdemic-marker-css`), teks (`MARKER-TEKS-REBUILD`), logo (`qdemic-icon.png`), dan layout kompatibel (`LAYOUT-OK`) pada salinan sementara `frontend/`; memastikan `check_status()` mendeteksi keempat perubahan dan rebuild membawa semuanya ke output.
3. `test_broken_binding_reports_details_and_preserves_valid_site` — merusak anchor `masuk(e)` pada salinan sementara; memastikan `BindingError` menyebut file, komponen, `binding_id`, penyebab, dan rekomendasi, sementara `index.html` lama tetap utuh tanpa sisa `.site.new` / `.site.bak`.
4. `test_duplicate_anchor_is_rejected` — memastikan anchor yang muncul 2 kali ditolak (`count == 2`).
5. `test_admin_adapter_has_no_hardcoded_password` — memastikan tidak ada kata sandi fallback hardcode di `adminAdapter.js`.
6. `test_visualisasi_binding_keeps_high_weight_3_and_low_weight_1` — mencegah regresi label bobot prioritas terbalik pada `Visualisasi.jsx`.
7. `test_live_backend_contracts_used_by_bindings` — memverifikasi kontrak login mahasiswa/admin, `/student/summary`, pembuatan tiket, `/admin/reports` (`json`/`pdf`/`xlsx`), `/admin/agents` (7 agen), `/admin/queue`, dan `/admin/simulations`.

## Hasil Pemeriksaan Playwright (`visual_compare_qa.py`)

- `wrong_login_error`: `"Identitas atau kata sandi salah."`
- `student_dashboard_greeting`: `"Selamat datang, MHS001 !"` (`student_dashboard_no_demo_label: true`)
- `ticket_created_popup`: `"Nomor Tiket | B001 | Jenis Layanan | Konsultasi Tugas Akhir | Status | Menunggu | Prioritas | Prioritas Sedang"`
- `detail_heading`: `"Tiket B001"`
- `admin_no_demo_label`: `true`
- `admin_has_7_agents`: `true`
- `admin_tabs_loaded`: seluruh 11 tab (`pengguna`, `petugas`, `agen`, `antrean`, `kategori`, `knowledge`, `log`, `operasional`, `prioritas`, `laporan`, `sistem`)
- `admin_pdf_status`: `200`, `admin_xlsx_status`: `200`
- `visualisasi_loaded`: `true`, `visualisasi_high_weight_3`: `true`
- `console_errors`: hanya 2 entri `401 (UNAUTHORIZED)` yang memang disengaja (cek `/api/v1/me` sebelum login dan uji kata sandi salah).
- `network_errors`: `[]`
- `overflows`: `[]`

## Catatan Pengujian Lanjutan

- Suite `integration/` keseluruhan (39 tes) perlu dijalankan ulang satu kali lagi setelah penghapusan `integration/web/` dan pada hasil ekstraksi bersih `QDEMIC-Functional-Integration.zip` untuk mengonfirmasi hasil final tanpa ketergantungan pada folder lama.
