# QDEMIC: Sistem Antrean Layanan Akademik

**Queue and Digital Management for Education and Campus**

QDEMIC adalah aplikasi web layanan akademik. Mahasiswa dan dosen mengajukan keperluan dalam bentuk tiket. Sistem mengurutkan tiket menurut prioritas, menjawab otomatis bila ada panduan yang sesuai, dan meneruskan sisanya kepada petugas.

> **Penting sebelum menjalankan.** Di branch `main` saat ini (diperiksa pada `4ed99a6`), tampilan di `frontend/` belum tersambung ke backend, dan `python integration/run.py` gagal saat membangun ulang UI. Untuk menjalankan web lengkap, gunakan commit `e100992`. Lihat [Cara Menjalankan](#cara-menjalankan).

## Daftar Isi

- [Latar Belakang dan Tujuan](#latar-belakang-dan-tujuan)
- [Fitur per Peran](#fitur-per-peran)
- [Arsitektur](#arsitektur)
- [Alur Layanan](#alur-layanan)
- [Logika Sistem](#logika-sistem)
- [Cara Menjalankan](#cara-menjalankan)
- [Basis Data dan API](#basis-data-dan-api)
- [Keamanan](#keamanan)
- [Struktur Repositori](#struktur-repositori)
- [Pengujian](#pengujian)
- [Status dan Batasan](#status-dan-batasan)
- [Desain dan Lisensi](#desain-dan-lisensi)

## Latar Belakang dan Tujuan

Layanan akademik yang antreannya hanya berdasarkan urutan datang membuat keperluan mendesak menunggu sama lama dengan keperluan biasa, dan pemohon tidak tahu kapan akan dilayani. QDEMIC menjawabnya dengan:

- antrean tiga tingkat prioritas yang tetap adil bagi prioritas rendah,
- jawaban otomatis untuk pertanyaan panduan yang sudah ada rujukannya,
- pengalihan ke petugas untuk hal yang butuh tindakan resmi,
- posisi antrean dan perkiraan waktu tunggu yang terlihat oleh pemohon.

## Fitur per Peran

| Peran | Yang dapat dilakukan |
| --- | --- |
| **Mahasiswa** | Mengajukan tiket dan lampiran, mengubah atau membatalkan tiket yang masih menunggu, melihat posisi dan estimasi, menerima jawaban, meminta bantuan petugas, memberi nilai, membuka kembali kasus |
| **Dosen** | Sama seperti mahasiswa, dengan katalog layanan khusus dosen |
| **Petugas** | Mengambil tiket eskalasi, membalas pemohon, mengalihkan ke rekan satu program, menyelesaikan dengan ringkasan |
| **Administrator** | Mengelola pengguna, agen, kategori, layanan, basis pengetahuan, jam operasional, dan pengaturan; melihat antrean, visualisasi algoritma, log, serta laporan (termasuk Excel dan PDF) |

Katalog awal berisi 16 layanan aktif: 9 untuk mahasiswa (misalnya konsultasi KRS, surat aktif kuliah, konsultasi tugas akhir) dan 7 untuk dosen (misalnya surat tugas, konsultasi beban mengajar).

## Arsitektur

```mermaid
flowchart LR
    U[Browser<br/>React] -->|HTTP /api/v1| P[Portal lokal<br/>integration/]
    P --> B[Backend Flask<br/>bendase/]
    B --> DB[(SQLite)]
    P --> W[Worker penjadwal]
    W --> A[Algoritma<br/>algorithms/]
    W --> AI[Penjawab<br/>integration/catalog.py + ai/]
    AI --> K[(knowledge_base/<br/>service_templates/)]
    W --> DB
```

| Lapisan | Teknologi | Tanggung jawab |
| --- | --- | --- |
| Antarmuka | React 19, Vite | Halaman untuk empat peran |
| Portal | Python, Werkzeug | Menyatukan UI, API, dan worker dalam satu server lokal |
| Backend | Flask | Login, otorisasi, tiket, unggahan, laporan |
| Data | SQLite | Penyimpanan dan aturan integritas |
| Algoritma | Python murni | Antrean, aging, penjadwalan, estimasi |
| AI | Pencocokan lokal; Gemini atau 9Router opsional | Menjawab pertanyaan panduan |

## Alur Layanan

```mermaid
flowchart TD
    A[Login] --> B[Isi formulir layanan]
    B --> C{Kuota dan duplikasi<br/>lolos?}
    C -->|Tidak| X[Ditolak]
    C -->|Ya| D[WAITING: masuk antrean]
    D --> E[AI_PROCESSING saat jam buka]
    E --> F{Bisa dijawab<br/>dari panduan?}
    F -->|Ya| G[AI_RESPONDED]
    F -->|Tidak| H[ESCALATED]
    G -->|Masalah selesai| I[COMPLETED]
    G -->|Minta petugas| H
    H -->|Petugas mengambil| J[HUMAN_PROCESSING]
    J --> I
    D -->|Dibatalkan| Y[CANCELLED]
    I -->|Dibuka kembali| H
```

Worker berjalan otomatis bersama server. Pada setiap putaran ia memperbarui antrean, mengambil tiket sesuai kapasitas agen, menyimpan jawaban, lalu menawarkan tiket eskalasi kepada petugas. Saat tidak ada pekerjaan, ia menunggu 4 detik.

## Logika Sistem

### 1. Pengajuan

- Pemohon memiliki paling banyak **3 tiket aktif**. Status `WAITING`, `AI_PROCESSING`, `AI_RESPONDED`, `ESCALATED`, dan `HUMAN_PROCESSING` dihitung aktif.
- Satu layanan tidak boleh memiliki dua tiket aktif dari pengguna yang sama.
- Nomor tiket mengikuti prioritas awal: `A` (HIGH), `B` (MEDIUM), `C` (LOW). Nomor tidak berubah walaupun prioritas naik.
- Lampiran: PDF, PNG, JPG, TXT, atau DOCX, maksimal 5 MB per berkas. Isi berkas diperiksa, lalu disimpan dengan nama acak.

### 2. Antrean Prioritas

Ada tiga **Binary Min-Heap**, satu untuk tiap tingkat. `HIGH` dilayani sebelum `MEDIUM`, lalu `LOW`. Di tingkat yang sama, yang masuk lebih dulu didahulukan.

Layanan pada katalog awal hanya berprioritas `LOW` atau `MEDIUM`. Tiket menjadi `HIGH` melalui aging, perubahan oleh administrator, atau pengaturan layanan.

### 3. Aging

Setiap **180 menit kerja** menunggu, tiket naik satu tingkat (`LOW → MEDIUM → HIGH`). Tiket yang naik berada di belakang tiket yang sudah lebih dulu ada di tingkat tujuan. Ini mencegah tiket prioritas rendah terabaikan terus-menerus.

### 4. Jam Operasional

Layanan demo secara default buka 24 jam setiap hari (00:00–23:59 WIB, termasuk menit terakhir). Tiket dapat diajukan kapan saja, tetapi baru diproses saat layanan buka. Administrator dapat menambahkan hari libur atau jadwal khusus.

### 5. Penjadwalan Agen

| Agen | Prioritas utama | Membantu jika antreannya kosong |
| --- | --- | --- |
| `T-1`, `T-2`, `T-3` | HIGH | MEDIUM, lalu LOW |
| `S-1`, `S-2` | MEDIUM | HIGH, lalu LOW |
| `R-1`, `R-2` | LOW | HIGH, lalu MEDIUM |

Data awal mengatur hingga 7 tiket diproses bersamaan (`ai_max_concurrency`).

### 6. Jawaban Otomatis

Penjawab sengaja dibuat hati-hati. Tiket **diteruskan ke petugas** jika:

- layanannya wajib ditangani petugas,
- pertanyaan meminta tindakan resmi (misalnya mengubah atau memperbaiki data), menyebut petugas, atau mendesak,
- pertanyaan menyangkut jadwal, batas waktu, biaya, atau galat yang tidak didukung panduan,
- tidak ada rujukan yang cocok.

Jawaban otomatis hanya diberikan untuk permintaan syarat atau prosedur pada topik KRS, kendala perkuliahan, tugas akhir, sistem akademik, dan beban mengajar.

Secara bawaan tidak ada data yang dikirim ke layanan luar. Jika Gemini atau 9Router diaktifkan pada portal, yang dikirim hanya instruksi tetap untuk memilih urutan bagian jawaban, bukan isi tiket.

### 7. Penugasan Petugas

Petugas dipilih dari yang aktif dan satu program dengan tiket, lalu yang bebannya paling sedikit, kemudian yang paling lama tidak mendapat tugas. Petugas harus **mengambil** tiket sebelum dapat membalas. Jika akun petugas dinonaktifkan, tugasnya dilepas dan dialihkan.

### 8. Estimasi Waktu Tunggu

Sistem mensimulasikan antrean ke depan menggunakan rata-rata 10 durasi AI terakhir tiap layanan, atau standar durasi bila belum ada data. Hasilnya dalam menit kalender, sehingga jam tutup ikut terhitung.

Penjelasan struktur data dan kompleksitas ada di folder [`algorithms/`](algorithms/).

## Cara Menjalankan

**Kebutuhan:** Git, Python 3.12 atau lebih baru, dan internet untuk pemasangan pertama.

```bash
git clone https://github.com/saefulrisqi/Sistem_Antrean_Layanan_Akademik.git
cd Sistem_Antrean_Layanan_Akademik
git checkout e100992
python integration/run.py
```

Di Windows, setelah `git checkout`, `integration/START.bat` juga dapat diklik dua kali.

Saat pertama kali dijalankan, buat kata sandi latihan (minimal 8 karakter). Buka `http://127.0.0.1:8000/#login`. Gunakan `--port 8010` bila port terpakai, dan `Ctrl+C` untuk berhenti.

| Peran | ID login |
| --- | --- |
| Mahasiswa | `MHS001`, `MHS002` |
| Dosen | `DSN001` |
| Petugas | `PTG001` – `PTG006` |
| Administrator | `ADM001` |

Data tersimpan di `~/.qdemic/integration`, di luar repositori.

**Contoh demo:** masuk sebagai `MHS001`, ajukan **Konsultasi Tugas Akhir** dengan deskripsi "Apa syarat konsultasi tugas akhir?". Pada jam buka, jawaban akan muncul otomatis. Pilih **Minta bantuan petugas**, lalu masuk sebagai petugas penerima tawaran di jendela privat.

### Melihat tampilan terbaru saja

Tampilan di `main` dapat dilihat sebagai prototipe tanpa backend (memerlukan Node.js):

```bash
git checkout main
cd frontend
npm ci
npm run dev
```

Login pada prototipe ini hanya simulasi: kata sandi apa pun diterima. Gunakan `admin@uinsgd.ac.id`, `petugas@uinsgd.ac.id`, `dosen@uinsgd.ac.id`, atau NIM berupa angka minimal 8 digit.

## Basis Data dan API

SQLite dengan 16 tabel:

| Area | Tabel |
| --- | --- |
| Akun dan katalog | `roles`, `users`, `categories`, `services`, `knowledge_base` |
| Proses | `tickets`, `queues`, `ai_agents`, `assignments`, `operational_hours`, `settings` |
| Bukti dan audit | `messages`, `attachments`, `notifications`, `ratings`, `activity_logs` |

API berada di `/api/v1`, mencakup sesi, tiket, antrean, notifikasi, dan administrasi. Daftar lengkapnya ada di [`bendase/docs/backend/RUTE.md`](bendase/docs/backend/RUTE.md).

## Keamanan

- Kata sandi disimpan dalam bentuk hash.
- Sesi berlaku maksimal 8 jam; permintaan yang mengubah data wajib membawa token CSRF.
- Akses dibatasi menurut peran dan kepemilikan tiket.
- Nomor versi tiket mencegah perubahan yang saling menimpa.
- Portal mengirim header Content Security Policy.

Jangan menyimpan API key di repositori. `ai/.env` **belum** tercantum di `.gitignore`; tambahkan `/ai/.env` sebelum memakainya.

## Struktur Repositori

| Folder | Isi |
| --- | --- |
| `frontend/` | Antarmuka React |
| `integration/` | Server portal, penghubung modul, build UI, dan tes integrasi |
| `bendase/` | Backend Flask, skema database, dan tes backend |
| `algorithms/` | Struktur data, penjadwalan, simulasi, benchmark |
| `ai/`, `docs/AI.md` | Modul AI dan dokumentasinya |
| `knowledge_base/` | Kategori, layanan, prosedur, standar durasi |
| `service_templates/` | Formulir, persyaratan, dan templat jawaban |
| `testing/` | Skenario dan pemeriksaan data |
| `desain(png)/` | Rancangan tampilan |

## Pengujian

Pada commit `e100992`:

```bash
python integration/run.py --test
```

Hasil pemeriksaan pada 24 Desember 2026 (Linux, Python 3.13): 51 tes backend dan 61 tes integrasi lulus.

## Status dan Batasan

| Hal | Keterangan |
| --- | --- |
| Integrasi `main` | Berkas UI berubah setelah build portal, sehingga pengikatan gagal (contoh: `offline-font` di `src/index.css`) |
| Lingkup | Untuk demonstrasi lokal, belum untuk internet publik atau produksi |
| Server | Satu proses; sesi login hilang saat server dimulai ulang |
| Isi akademik | Data contoh, perlu verifikasi resmi kampus |
| AI eksternal | Belum diuji dengan API asli |
| Lupa kata sandi | Belum ada reset mandiri; hubungi administrator |

## Desain dan Lisensi

- Prototipe Figma: [QDEMIC UI/UX Design](https://www.figma.com/design/WWwQ80DCmtN50tyYpiYCr5/QDEMIC---UI-UX-Design?node-id=9-68&t=stNFbZuYYRYLIYGo-1)
- Lisensi: [GNU GPL v3](LICENSE)


\# QDEMIC - UI/UX Design



\## Deskripsi

QDEMIC merupakan rancangan antarmuka

website layanan akademik.



\## Design Tool

Figma



\## Figma Prototype

https://www.figma.com/design/WWwQ80DCmtN50tyYpiYCr5/QDEMIC---UI-UX-Design?node-id=9-68\&t=stNFbZuYYRYLIYGo-1(LINK\_FIGMA)





