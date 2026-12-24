# Laporan integrasi QDEMIC empat peran

**24 Desember 2026 • Windows • Paket untuk demonstrasi lokal**

[Instalasi](../README.md) · [Matriks API](MATRIKS.md) · [Pengujian aktual](VERIFIKASI.md) · [Desain](DESAIN.md)

## Sumber dan batas perubahan

- Remote `https://github.com/saefulrisqi/Sistem_Antrean_Layanan_Akademik.git`. Setelah fetch ulang, `origin/main` dan HEAD salinan terisolasi sama pada `b209e200934c0b23c177028113854d406c9733f2589bec7d31ef2af72ee4e057` (rapikan desain). Checkout utama sebelumnya di `bc075c0` tertinggal 28 commit. Integrasi dikerjakan di clone terpisah dengan HEAD detached. Tidak ada commit, push, atau merge ke main.
- Cadangan dari git archive sebelum penggabungan bernama `QDEMIC-55-baseline-b209e20.zip`, SHA-256 `818435493342e577c9f4b387ff392e71d1c26e92d4daf882167cc93064c83a4d`. Cadangan dan salinan frontend lama tersimpan di luar paket.
- Serah terima resmi `QDEMIC-Frontend-45.zip` dan `HANDOFF-TO-CODEX.md` menunjuk baseline yang sama. SHA-256 ZIP sumber `d20cc1c50084856d3c3c03f089c6c8099b36587df4f5f90a95d22be2600359d7`. Seluruh 32 berkas frontend dipertahankan byte demi byte. Setelah normalisasi akhir baris terdapat 17 berkas baru, 5 berubah dan 15 dihapus. Perubahan meliputi kontrak HTTP, context, router, komponen peran, CSS, entry point dan skrip lint. Lockfile tetap setara.
- Manifest lama memuat 239 berkas. Dua hash dokumentasi lama dicocokkan dengan isi Git di `192e263`. Selisih yang diperiksa berada pada `ai/INTEGRATION.md` dan `docs/AI.md`, yang kini menjelaskan konfigurasi kedua provider. Isi baru dibandingkan dengan Git di `b209e20`. Penggantian daftar frontend memakai isi ZIP yang diperiksa. Manifest saat ini memuat 209 berkas non-frontend dan 32 berkas handoff. Verifikasi sumber dan pemeriksaan bundle berdiri sendiri.
- Dibanding checkout lama, modul AI kini mencakup config, adapter tiket, dukungan Gemini dan 9Router. Cabang frontend sebelumnya sudah menjadi leluhur baseline. Perubahan desain telah dipindahkan ke `desain(png)/`. Folder `bendase/` dan `algorithms/` tetap memakai kode upstream. Dokumen PRD, API, ERD, algoritma, alur dan pembagian kerja versi terdahulu dipakai untuk aturan bisnis. Nama fungsi, rute dan kolom mengikuti kode aktual pada baseline.

## Status per bagian

| Pemilik | Hasil dan kontrak |
|---|---|
| Antigravity / antarmuka anggota 1–2 | Satu sumber UI di frontend. AppShell, PortalContext, apiAdapter dan komponen untuk keempat peran dibangun di staging. CSS memakai fallback font lokal agar tidak menghubungi Google Fonts. Fixture pengembangan tidak dipakai pada build. |
| Anggota 3 | Flask, sesi, otorisasi, SQLite, admin, tiket, unggahan dan laporan menggunakan bendase asli. Hook penonaktifan melepas penugasan sebelum akun dinonaktifkan. Uji konflik, pemulihan data dan hak akses lulus. |
| Anggota 4 | PriorityQueue, AgingManager, OperatingCalendar, MultiServerScheduler, MovingAverageTracker, WaitTimeEstimator, OfficerAssigner dan simulation diimpor melalui queue_bridge. Perbaikan sintaks lokal dijelaskan di bawah. |
| Anggota 5 | Pemilih referensi asli digunakan. Batas keluar data berlaku pada portal. Provider diuji dengan transport palsu. |
| Anggota 6 | Katalog memuat 16 layanan aktif, 9 mahasiswa dan 7 dosen. Dokumen dasar menyediakan formulir, prosedur, syarat dan respons. Tidak ada perubahan dataset. |
| Integrator | Binding staging, tampilan baca, worker dan launcher, verifikasi, QA browser, dokumentasi dan site prebuilt di integration. |

## Masalah yang diperbaiki

1. **Frontend lama.** 21 titik pengaitan mengacu ke komponen yang sudah hilang. Spesifikasi baru memeriksa 83 pengaitan unik dan membatalkan build jika kontrak bergeser. Uji propagasi teks, logo, CSS, layout, anchor hilang dan anchor ganda mengikuti nama komponen baru. Modul JS lama masih tersedia untuk riwayat kompatibilitas. Jalur aktif memakai kontrak handoff, `hooks/useLive.js`, `services/portal.js` dan `adapters/aging.js`.
2. **Sesi dan privasi.** Sesi delapan jam tetap dikelola backend. Checkbox Ingat saya membuat cookie persisten maksimal delapan jam tanpa menyimpan sandi. Rotasi CSRF, sesi kedaluwarsa, logout, pemulihan halaman dan perubahan akun antar-tab ditangani oleh binding. Server mengirim CSP, no-store dan nosniff. Profil akun terikat sesi. Backend menguji ulang hak tulis setelah memperoleh giliran transaksi.
3. **Formulir.** Pola NIM dan NIDN diperiksa saat create dan edit, juga untuk multipart. Pembacaan skema edit dibatasi ke pemilik dan status WAITING. Skema admin menerima kelas karakter sederhana, misalnya `[0-9]+`. Pola kompleks ditolak 422 untuk menghindari pencocokan tak terkendali. Penanganan multiselect, label lampiran wajib dan tautan lampiran tanpa filename disesuaikan. Sandi admin baru minimal delapan karakter.
4. **Pemohon.** Ringkasan dosen memakai endpoint terpisah. Posisi dihitung hanya untuk ID milik pemohon. Estimasi terbaru diprioritaskan. Pemutakhiran berkala berhenti ketika modal atau formulir yang relevan sedang disunting. Judul opsional tetap menjadi baris pertama deskripsi. Kuota dihitung dari status aktif termasuk AI_RESPONDED dan ESCALATED.
5. **Petugas.** Respons pesan asli memiliki `source`, sementara UI memakai `sender_role`. Pemetaan OFFICER mengaktifkan tindakan penyelesaian dengan syarat balasan di UI. Daftar transfer memakai rekan aktif satu prodi selain diri sendiri. Nama pemohon, keperluan balasan, alasan eskalasi dan ringkasan tersedia hanya pada tampilan yang diizinkan. Ringkasan petugas lain tetap disamarkan. Selesai atau transfer langsung menutup detail lama.
6. **Admin.** Statistik penugasan berasal dari assignments. Eskalasi dihitung terpisah dari jawaban otomatis. Formulir kategori mengikat operasi layanan pada modal milik frontend, termasuk skema JSON. Simpan kategori baru dahulu lalu buka Ubah untuk mengatur layanan. Revisi KB mengunci sumber dan layanan, memicu revisi baru serta mempertahankan referensi lama. Riwayat aktivitas mengambil seluruh halaman. Pengaturan dan laporan menggunakan data server.
7. **Antrean.** Nomor awal A/B/C mengikuti HIGH/MEDIUM/LOW dan tetap saat prioritas berubah. Tiga heap menggunakan FIFO menurut waktu masuk dan entry_seq. Aging menaikkan satu tingkat setiap 180 menit kerja. Edit dan prioritas manual mereset posisi dan waktu aging. Tiga agen HIGH, dua MEDIUM dan dua LOW mengikuti aturan bantuan lintas prioritas. Visualisasi menampilkan array heap prioritas terdepan hingga tujuh simpul, urutan efektif, dan proyeksi berdasarkan kalender tanpa transaksi tulis. Saat antrean kosong, simulasi memakai skenario bawaan anggota 4. Angka perbandingan FIFO dan priority queue merupakan hasil simulasi skenario tersebut.
8. **AI dan konkurensi.** Jalur lama menimpa global `_router_enabled` sementara jalur Gemini masih dapat berjalan. Katalog kini memanggil pemilih referensi lokal `_pick_reference` secara langsung. Ia memeriksa topik dan kecukupan jawaban, serta meneruskan tindakan resmi atau pertanyaan ambigu ke petugas. Pemanggilan model melalui `_call_llm` dan retry di AIService tidak dipakai untuk data tiket. Saat dipilih eksplisit, adapter hanya mengirim satu prompt tetap dengan label maksud, tanpa redirect, retry atau perpindahan provider. Provider tidak menulis isi jawaban. Perilaku ini berlaku saat dijalankan melalui integrasi.
9. **Build dan launcher.** Manifest site memeriksa berkas sumber dan hasil build. Nama staging dan cadangan unik. Penanganan read-only Windows mencegah kegagalan pembersihan setelah pergantian site. Hash dependensi menyamakan line ending. Jika build tidak cocok dan npm tidak tersedia, launcher memberi pesan pemulihan. Runtime dan database berada di luar repo secara default.

## Database dan transaksi

Migrasi asli `001_initial.sql` dan `002_integration.sql` menghasilkan user_version 2 dan 16 tabel aplikasi.

| Area | Tabel |
|---|---|
| Akun dan katalog | roles, users, categories, services, knowledge_base |
| Proses | tickets, queues, ai_agents, assignments, operational_hours, settings |
| Bukti dan audit | messages, attachments, notifications, ratings, activity_logs |

Koneksi menggunakan foreign key. Portal mengaktifkan WAL. Snapshot GET mencakup pemeriksaan hak dan data tambahan pada versi database yang sama. Transaksi tulis backend memakai BEGIN IMMEDIATE. Indeks unik melindungi satu layanan aktif per pengguna, satu assignment terbuka per tiket atau agen, dan satu jawaban otomatis per tiket. Trigger mengawal kuota, perubahan status, kepemilikan lampiran, referensi dan pelepasan petugas. Klaim dilakukan pada transaksi singkat. Pekerjaan responder berlangsung setelah koneksi klaim dilepas. Hasil yang versinya sudah kedaluwarsa tidak boleh menimpa keadaan baru.

## Hal yang perlu diketahui tim

- **Anggota 4** masih perlu membetulkan comprehension di `algorithms/multi_server_scheduler.py` baris 432. Pada Python 3.12 versi asli gagal dikompilasi. `compat.py` hanya mengganti ekspresi yang dikenali di memori bila SyntaxError terjadi pada file tersebut.
- **Anggota 5** perlu menyelaraskan `knowledge_base=` menjadi `kb=` di `ai/test_9router.py`. Skrip mandiri gagal sebelum panggilan provider. Uji kompatibilitas khusus di integration menjalankan skrip dengan alias parameter dan respons HTTP palsu. Provider live, biaya dan mutu layanan eksternal tidak diuji. Tambahkan `/ai/.env` pada .gitignore akar melalui pemilik repo.
- **Anggota 3** dapat memindahkan pemeriksaan pola ke validasi inti saat versi backend berikutnya disiapkan. Saat ini pembatasan tersebut dipasang oleh portal. Reset sandi publik, pengaturan durasi sesi dan sakelar notifikasi global belum memiliki API. Lupa sandi memberi petunjuk menghubungi administrator. KB mendukung penonaktifan dan revisi, tanpa penghapusan permanen.
- **Antigravity** dapat meninjau isian skema layanan berbasis JSON, tampilan nama lampiran sintetis, lebar tabel admin di ponsel, serta posisi toast yang dapat menutupi konten kanan ketika beberapa aksi disimpan berurutan. Desain visual dan sumber handoff tetap milik tim frontend. Pemeriksaan 99 PNG menilai fungsi, bukan kesamaan tiap piksel.
- Server lokal mengandalkan satu proses dan sesi dalam memori. Jangan menjalankan beberapa worker server berbeda pada direktori data yang sama. Rilis ini belum diuji untuk internet publik atau sistem kampus produksi.

## Berkas untuk GitHub

Gunakan [daftar perubahan](BERKAS.md) yang juga memuat penghapusan lama. Periksa `git status --short` dan `git diff --stat` di checkout tujuan. Sertakan hanya `frontend/` dan `integration/` lengkap termasuk aset terbangun, manifest tersembunyi, tes dan laporan. Hindari memasukkan ZIP, kredensial, file runtime, unggahan, virtual environment dan cache. Jika baseline berubah, bandingkan dulu perubahan upstream dan periksa ulang anchor. Jangan menyegarkan manifest secara otomatis untuk menutupi perbedaan.
