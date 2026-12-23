# Audit integrasi backend QDEMIC Anggota 3

## Ruang lingkup

Pemeriksaan mencakup kode Python, SQL, dependensi, fixture, pengujian dan dokumentasi dari paket inti Codex dan sepuluh file paket Antigravity. Paket inti lokal dibandingkan dengan ZIP sebelumnya dan isinya identik sebelum integrasi. Dua cadangan terpisah disimpan sebelum penggabungan. Cadangan dan file milik anggota lain tidak dimasukkan ke ZIP final.

## Hasil perbandingan dengan rancangan QDEMIC

| Acuan tim | Temuan dan keputusan integrasi | Verifikasi |
|---|---|---|
| README dan pembagian tugas | Satu akar proyek, satu factory Flask dan satu jalur penjadwal. Kode anggota lain tetap terpisah. | Pemeriksaan file dan paket hasil ekstraksi |
| PRD dan KEPUTUSAN | Empat peran wajib login. AI_RESPONDED tetap aktif. Nomor tetap ketika prioritas berubah, tiket dialihkan dan dibuka ulang. | test_auth, test_lifecycle_and_quota, test_http |
| API | Header identitas uji tidak menghasilkan sesi asli. Rute aksi generik diganti delapan rute eksplisit. Server memeriksa kepemilikan sebelum memberi informasi versi dan status kepada petugas. | test_merged, test_http, test_integration_guards |
| ERD | Fixture lama memiliki skema pengganti dan penomoran weekday berbeda. Semua tes sekarang memakai migrasi asli dan hari ISO 1–7. Migrasi 002 menjaga transisi, asal pesan, lampiran dan pelepasan tugas. | test_database, test_integration_guards |
| ARSITEKTUR | Pemeriksaan otorisasi diulang setelah mendapatkan kunci tulis. Respons baca memakai snapshot konsisten. Pemulihan tugas AI terputus memerlukan pemeriksaan operator per ID. | test_integration, test_attachments_and_concurrency, test_integration_guards |
| ALGORITMA | Dua jalur penawaran memakai nama kolom beban berbeda. Keduanya sekarang memakai offer_officer dan snapshot yang sama. Kapasitas dan banyak sampel mengikuti settings. Urutan dan pemilihan tetap diserahkan ke Anggota 4. | test_http, test_hooks_and_integration, test_integration_guards |
| AI | Pemanggilan responder terjadi setelah commit. Hasil dengan ID salah, hasil tidak valid atau rujukan tidak sah diarahkan ke eskalasi. Layanan wajib petugas dan layanan tanpa rujukan melewati panggilan responder. | test_hooks_and_integration, test_integration_guards |
| LAYANAN | Kategori nonaktif sebelumnya masih dapat diajukan lewat ID. Layanan kini memeriksa aktivasi kategori, peran, skema, batas angka, email, checkbox dan kolom yang diizinkan. | test_admin, test_integration_guards |
| ANTARMUKA | Detail memuat tindakan sesuai peran. Riwayat status dipisahkan dari pesan dan penilaian. Ringkasan petugas lain tidak memuat identitas, uraian, formulir, chat atau berkas. | test_http, test_lifecycle_and_quota |
| TESTING | Skenario teknis Anggota 3 meliputi kuota serentak, otorisasi, lampiran, klaim ganda, dua jalur penutupan, pengalihan dan laporan. | [Rincian hasil](core/PENGUJIAN.md) |

## Perbaikan utama

- **Harness pengujian.** Enam belas tes Antigravity pada penggabungan awal gagal karena tidak ada seed, cookie sesi dan CSRF yang sesuai dengan backend asli. Implementasi pengganti backend.core, skema kedua dan kredensial bawaan tes dihapus. Setiap klien kini login melalui API. Pengujian serentak mengautentikasi klien sebelum melepas penghalang antarutas.
- **Versi dan audit.** Perubahan status, prioritas dan penugasan mencatat versi awal dan akhir. Pembatasan log menyimpan ID teknis, angka dan kode alasan yang diizinkan. Teks bebas yang dapat memuat data pribadi dipetakan ke OTHER. Riwayat lengkap tindakan admin tetap tersedia di endpoint log.
- **Penonaktifan petugas.** Hook menutup penawaran dan tugas aktif, mengubah tiket menjadi ESCALATED, menaikkan versi dan mengirim notifikasi dalam satu transaksi. Kegagalan penulisan notifikasi mengembalikan seluruh perubahan. Setelah commit, adapter mendapat kandidat aktif dalam prodi yang sama. Bila tidak ada calon sah, tiket tetap dapat ditawarkan pada putaran berikutnya.
- **Penyimpanan privat.** Unggahan diberi nama acak, ukuran dibatasi, data gagal dibersihkan, dan akses dibaca ulang pada tiap permintaan. Pemeriksaan DOCX memeriksa keberadaan struktur dokumen. Pengunduhan oleh admin dinonaktifkan secara bawaan.
- **Pelaporan.** Semua format memakai rentang tanggal pengajuan yang sama dalam WIB. Rerata kerja menggunakan tugas yang sudah berakhir. Lama menunggu konfirmasi pemohon tidak dihitung sebagai kerja aktif.

## Batas verifikasi

Tes menggunakan data fiktif dan server lokal. Proses nyata Anggota 4 dan 5, mutu jawaban AI, ketepatan algoritma, UI, katalog resmi dan QA lintas tim berada di luar hasil ini. Penyaringan teks bebas bersifat terbatas. Adapter eksternal tetap bertanggung jawab menyaring ulang masukan sebelum menghubungi penyedia.
