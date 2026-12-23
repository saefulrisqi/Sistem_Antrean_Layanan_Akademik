# Membaca backend QDEMIC

Mulai dari **fitur yang ingin kamu pahami**. Contohnya, untuk mencari tahu kapan kuota kembali, buka [tindakan pemohon](tickets/http/applicant.py) dan cari fungsi `resolve()`. Untuk melihat kuota yang ditampilkan di dasbor, buka [akun pengguna](core/auth.py) dan cari `me()`.

[Indeks tim](../MULAI-DI-SINI.md) · [Semua rute HTTP](../docs/backend/RUTE.md) · [Instalasi](../docs/backend/core/README.md)

## 1. Aplikasi, akun, dan admin

| Pertanyaan | File | Fungsi atau objek |
|---|---|---|
| Apa yang dijalankan oleh `python -m backend`? | [\_\_main\_\_.py](__main__.py) | `main` |
| Di mana aplikasi dan awalan `/api/v1` dipasang? | [\_\_init\_\_.py](__init__.py) | `create_app` |
| Bagaimana memeriksa login, peran, dan kata sandi? | [core/auth.py](core/auth.py) | `login`, `require_roles`, `change_password` |
| Kapan perubahan disimpan atau dibatalkan? | [core/db.py](core/db.py) | `write_tx`, `read_snapshot` |
| Bagaimana galat dan aktivitas dicatat? | [core/errors.py](core/errors.py), [core/audit.py](core/audit.py) | `register_errors`, `log_event` |
| Di mana admin mengatur akun, layanan, dan jam buka? | [admin/routes.py](admin/routes.py), [admin/resources.py](admin/resources.py) | `resource_view`, `edit_resource` |
| Bagaimana aturan akun, jadwal dan jenis kolom formulir diperiksa? | [admin/resource_rules.py](admin/resource_rules.py) | `account`, `schedule`, `form_schema` |
| Bagaimana laporan JSON, Excel dan PDF dibuat? | [admin/reports.py](admin/reports.py) | `statistics`, `report` |

## 2. Tiket dari sudut pandang pengguna

Buka [tickets/routes.py](tickets/routes.py) untuk mencocokkan alamat API dengan fungsi. Cari `TICKET_ACTIONS` untuk delapan tindakan yang mengubah status atau prioritas.

| Tindakan | Letak kode di tickets/http/ |
|---|---|
| Ajukan, lihat, atau edit tiket | [submissions.py](tickets/http/submissions.py) |
| Batalkan, terima jawaban AI, minta petugas, buka kembali | [applicant.py](tickets/http/applicant.py) |
| Terima tugas, alihkan, atau nyatakan selesai sebagai petugas | [officer.py](tickets/http/officer.py) |
| Unggah dan unduh lampiran | [attachments.py](tickets/http/attachments.py) |
| Kirim pesan, beri nilai, buka notifikasi | [communication.py](tickets/http/communication.py) |
| Lihat antrean atau ubah prioritas secara manual | [queue.py](tickets/http/queue.py) |

### Contoh alur pengajuan

1. Pemohon mengirim `POST /api/v1/tickets`. [create_ticket](tickets/http/submissions.py) membaca isian dan berkas.
2. [validate_form_data](tickets/support/forms.py) memeriksa isian. [check_quota_and_duplicate](tickets/support/records.py) menolak layanan ganda atau pengajuan keempat yang masih aktif.
3. [\_insert_waiting_ticket](tickets/http/submissions.py) menerbitkan nomor permanen dan menyimpan tiket beserta entri antrean. Keduanya berada dalam transaksi yang sama.
4. [build_ticket_dict](tickets/support/responses.py) membentuk respons. [compute_allowed_actions](tickets/support/access.py) menentukan daftar tombol sesuai pemilik dan status.

Aturan nilai dasar dan waktu ada di [validation.py](tickets/support/validation.py). Pemeriksaan isi berkas dan penyimpanan privat ada di [storage.py](tickets/support/storage.py).

## 3. Tiket dari sudut pandang penjadwal

[core/integration.py](core/integration.py) mencari modul anggota 4 dan 5. [tickets/integration.py](tickets/integration.py) menjalankan satu putaran. [tickets/hooks.py](tickets/hooks.py) tetap menjadi jalur impor operasi internal.

| Tahap | Letak kode di tickets/processing/ |
|---|---|
| Baca antrean, kapasitas dan beban petugas | [snapshot.py](tickets/processing/snapshot.py) |
| Simpan hasil perhitungan anggota 4 dan klaim tiket | [queue_updates.py](tickets/processing/queue_updates.py) |
| Saring data yang akan dikirim ke AI | [payload.py](tickets/processing/payload.py) |
| Simpan jawaban atau alihkan ke manusia | [ai_results.py](tickets/processing/ai_results.py) |
| Tawarkan atau lepaskan tugas petugas | [assignments.py](tickets/processing/assignments.py) |

### Kapan kuota kembali?

| Peristiwa | Status sesudahnya | Kuota aktif |
|---|---|---|
| Jawaban AI tersimpan | `AI_RESPONDED` | Tetap terpakai |
| Pemohon memilih **Masalah selesai** | `COMPLETED` | Kembali satu |
| Pemohon memilih **Minta bantuan petugas** | `ESCALATED` | Tetap terpakai |
| Petugas menutup tiket | `COMPLETED` | Kembali satu |
| Pemohon membatalkan saat masih menunggu | `CANCELLED` | Kembali satu |

Untuk menelusuri kedua jalur penyelesaian lewat kode yang bisa dijalankan, buka [test_merged.py](../tests/backend_core/test_merged.py). Untuk kasus dua permintaan bersamaan, buka [test_attachments_and_concurrency.py](../tests/backend_tickets/test_attachments_and_concurrency.py).
