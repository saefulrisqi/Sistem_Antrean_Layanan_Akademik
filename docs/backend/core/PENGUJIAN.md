# Hasil pengujian backend gabungan Anggota 3

Verifikasi pada Windows memakai Python 3.12.10, SQLite 3.49.1, Flask 3.1.3 dan pytest 9.2.0 dalam lingkungan virtual terpisah. Dependensi dikunci di backend/requirements.txt. Database uji menggunakan berkas SQLite sementara, foreign keys aktif, migrasi produksi dan seed demo dengan kata sandi acak. Server HTTP pengujian memakai loopback dan port sementara.

## Verifikasi setelah perapian

Pengujian ulang di Linux memakai Python 3.12.16, SQLite 3.55.0, dan dependensi yang dikunci di [requirements.txt](../../../backend/requirements.txt). Seluruh 51 tes awal lulus sebelum dan sesudah perapian. Berkas tes dan migrasi asli dipertahankan. Perbandingan peta Flask dan metadata SQLite menunjukkan 51 pasangan metode dan rute, nama endpoint, serta skema 16 tabel tetap sama.

Cakupan pengujian tidak mencakup modul algoritma dan penyedia AI asli milik anggota lain. Hasil Windows di bawah berasal dari laporan paket awal.

## Hasil paket awal di Windows

~~~text
python -m pip check
No broken requirements found.

python -m pytest -q -ra -W error tests/backend_core tests/backend_tickets
51 passed in 28.35s
~~~

Hasil akhir di workspace adalah 51 tes lulus, 0 gagal, 0 dilewati. Opsi -W error memperlakukan peringatan Python sebagai kegagalan. Waktu dapat berbeda pada pengulangan.

| Modul uji | Lulus | Bukti yang diperiksa |
|---|---:|---|
| backend_core/test_database.py | 5 | Setup kosong, 16 tabel, migrasi dan seed berulang, transaksi, kuota bersamaan, foreign keys, nomor dan pencacah setelah restart |
| backend_core/test_auth.py | 6 | Empat peran, sesi, CSRF, penggantian kata sandi, penggunaan ulang cookie lama, status yang memakai kuota |
| backend_core/test_admin.py | 5 | Pengelolaan akun, agen sibuk, katalog, revisi sumber, kalender, pengaturan dan akses log |
| backend_core/test_integration.py | 4 | Impor modul, prefix, scheduler, simulasi dan rollback perubahan petugas saat penulisan notifikasi gagal |
| backend_core/test_merged.py | 3 | Pencocokan 51 metode dan rute unik, hasil AI sampai resolve, eskalasi sampai complete dengan hook asli |
| backend_core/test_reports.py | 1 | Filter periode WIB dan kesamaan setiap nilai JSON, PDF, XLSX |
| backend_core/test_http.py | 3 | HTTP lewat jaringan lokal, login, edit, kuota, batal, penyelesaian, transfer serta pelepasan dan penawaran ulang |
| backend_core/test_integration_guards.py | 8 | Migrasi v1 ke v2, constraint, formulir, kapasitas, ID jawaban salah, prodi, pemulihan dan asal modul core |
| backend_tickets/test_attachments_and_concurrency.py | 5 | Unggahan, akses, pembersihan file, kuota satu slot, duplikasi, dua klaim dan edit melawan klaim |
| backend_tickets/test_hooks_and_integration.py | 4 | Penerapan hasil antrean tiruan, validasi KB, agen dinonaktifkan, kegagalan responder dan notifikasi |
| backend_tickets/test_lifecycle_and_quota.py | 7 | Validasi, nomor permanen, arsip, edit, penyelesaian AI, transfer, rating, buka ulang, penonaktifan |
| **Total** | **51** | **35 pengujian inti dan integrasi, 16 pengujian asal Antigravity** |

## Pengujian HTTP melalui soket

1. Lima klien memiliki cookie masing-masing untuk mahasiswa, dosen, dua petugas dan admin. Login tanpa CSRF ditolak. Dosen dapat membuat dan membatalkan pengajuan sesuai perannya. Mahasiswa mengedit pengajuan, mengisi kuota tiga, mendapat QUOTA_FULL untuk tiket keempat dan DUPLICATE_SERVICE untuk layanan aktif yang sama. Setelah pembatalan, pengajuan yang tersisa menerima jawaban uji, dieskalasi, diterima dan dipindahkan. Akses lama dicabut. Petugas baru membaca riwayat, menyelesaikan tiket, lalu kehilangan akses detail. Pemilik dapat menilai dan membuka ulang nomor yang sama.
2. Admin menonaktifkan petugas dengan satu tugas yang sudah diterima dan satu tawaran terbuka. Keduanya kembali ke ESCALATED, ditawarkan ulang dan tetap menggunakan dua kuota. Sesi lama gagal digunakan. Dua notifikasi pelepasan tercatat. Pemeriksaan integritas SQLite dan foreign keys berhasil.
3. Token salah ditolak saat resolve. Jawaban otomatis tetap memakai kuota. Resolve yang sah menutup tiket, pengulangan versi lama memperoleh 409, dan kuota tersisa konsisten.

## Hasil yang membedakan integrasi asli dan data uji

Factory Flask, backend.core, Blueprint tickets, koneksi SQLite, sesi, CSRF, transaksi, hook, notifikasi, audit dan laporan memakai implementasi produksi. Tes impor menguji kondisi paket hilang secara terisolasi. Tes penugasan menggunakan pilihan agen dan petugas serta jawaban fiktif sebagai keluaran adapter Anggota 4 dan 5. Tidak ada panggilan penyedia eksternal atau penjadwal latar belakang yang berjalan selama pytest.

Pengujian awal 16 kasus tiket mendeteksi masalah fixture. Setelah perbaikan, 40 kasus gabungan pertama lulus. Pada tahap HTTP, riwayat status juga memuat peristiwa rating. Pemisahan riwayat tersebut dan penambahan pengujian regresi menghasilkan angka akhir di atas. Pengujian WSL, antarmuka, sistem eksternal dan keseluruhan 30 kasus QA tim belum dilakukan.
