# Instalasi backend final QDEMIC Anggota 3

Paket ini menggabungkan sesi, hak akses, database, layanan, administrasi, siklus tiket, penugasan, percakapan, lampiran, audit, laporan dan satu penjadwal. Jalankan dari **akar QDEMIC**, tempat direktori `backend/` dan `database/` sejajar. Jika menerima ZIP, ekstrak isinya ke akar tersebut. Pertahankan direktori milik anggota lain.

- [Kontrak HTTP dan contoh login](HTTP.md)
- [Skema aktual dan diagram kelas](DESAIN.md)
- [Pemasangan modul tiket, algoritma, dan AI](INTEGRASI.md)
- [Hasil pengujian dan batas verifikasi](PENGUJIAN.md)

- [Rute tiket dan lampiran](../tickets/README.md)
- [Hasil audit integrasi](../AUDIT.md)

## Persiapan

Gunakan Python 3.11 atau lebih baru dengan SQLite 3.38+ yang mendukung JSON dan tabel STRICT. Dependensi aplikasi dan tes dikunci di [requirements.txt](../../../backend/requirements.txt). Pengujian Windows dilakukan pada Python 3.12.10. Untuk memeriksa versi SQLite, jalankan `python -c "import sqlite3; print(sqlite3.sqlite_version)"`.

### Windows PowerShell

Buka PowerShell di akar QDEMIC. Perintah berikut memakai interpreter lingkungan virtual secara langsung sehingga tidak perlu mengubah kebijakan eksekusi.

```powershell
py -3.12 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r backend/requirements.txt
& $python -m pip check
& $python -m backend migrate
$env:DEMO_PASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host "Kata sandi demo" -AsSecureString)).Password
try { & $python -m backend seed } finally { Remove-Item Env:DEMO_PASSWORD }
& $python -m pytest -q -ra tests/backend_core tests/backend_tickets
& $python -m backend
```

Jika memakai versi Python lain, sesuaikan pilihan `py -3.12`. Di terminal baru, tetapkan lagi `$python` atau gunakan `.\.venv\Scripts\python.exe` secara langsung.

### WSL dengan Bash

Gunakan lingkungan terpisah dari Windows. Pastikan interpreter Linux menyediakan modul `venv`. Contoh ini menempatkan lingkungan di direktori pengguna Linux.

```bash
python3 -m venv "$HOME/.venvs/qdemic"
source "$HOME/.venvs/qdemic/bin/activate"
python -m pip install -r backend/requirements.txt
python -m pip check
python -m backend migrate
read -rsp "Kata sandi demo: " DEMO_PASSWORD
echo
DEMO_PASSWORD="$DEMO_PASSWORD" python -m backend seed
unset DEMO_PASSWORD
python -m pytest -q -ra tests/backend_core tests/backend_tickets
python -m backend
```

## Menjalankan demo

Server mendengarkan di `http://127.0.0.1:8000`. Cek `GET /api/v1/csrf` melalui peramban. Akar `/` tidak memiliki halaman. Gunakan [contoh login](HTTP.md) dari terminal kedua. Tekan Ctrl+C untuk menghentikan server. Untuk menjalankannya kembali, cukup jalankan `python -m backend` dengan lingkungan yang sama.

Migrasi berjalan otomatis saat aplikasi dibuat. `python -m backend migrate` juga tersedia untuk pemeriksaan terpisah. Skema versi 2 menggunakan `PRAGMA user_version`. Seed hanya dijalankan lewat perintah `seed`. Kata sandi awal diambil dari `DEMO_PASSWORD` untuk akun yang belum ada. Mengulangi seed mempertahankan kata sandi, status akun, konfigurasi dan materi yang sudah ada.

| Peran | Identitas demo | Akses awal |
|---|---|---|
| Mahasiswa | MHS001, MHS002 | Layanan 31–34 |
| Dosen | DSN001 | Layanan 41–43 |
| Petugas | PTG001–PTG006 | Tugas, percakapan dan pemantauan AI |
| Admin | ADM001 | Pengelolaan dan laporan |

Seluruh akun demo menggunakan kode prodi fiktif `DEMO`. Katalog memakai kasus uji dari LAYANAN.md. Hanya layanan 31 yang mempunyai formulir semester dan rujukan 301. Layanan lain memakai isian contoh terbatas, penanda kesulitan `demo` dan daftar kolom kosong. Materi final menjadi tanggung jawab Anggota 6. Kalender uji Senin–Jumat pukul 08.00–16.00 WIB. Tujuh agen awal terdiri dari T-1 sampai T-3, S-1 sampai S-2 dan R-1 sampai R-2.

## Konfigurasi lokal dan pemulihan

| Nama | Penggunaan |
|---|---|
| `QDEMIC_HOME` | Direktori privat. Nilai bawaan `~/.qdemic` menyimpan `qdemic.sqlite3` dan `uploads/` di luar proyek. Gunakan direktori yang sama untuk seed, server dan penjadwal. |
| `DEMO_PASSWORD` | Hanya saat seed. Jangan menyimpan nilai ini dalam kode, arsip atau riwayat perintah. |
| `DATABASE`, `UPLOAD_FOLDER` | Kunci pengganti melalui `create_app(config)` untuk lokasi database berkas SQLite dan lampiran. Akses berkas melalui rute berizin milik modul tiket. |
| `SECRET_KEY` | Aplikasi membuat kunci acak di memori saat mulai. Sesi lokal berakhir saat proses dimulai ulang atau setelah delapan jam. Jalankan satu proses server lokal. |
| `ALGORITHM`, `RESPONDER` | Objek adapter opsional di konfigurasi Flask. Detail di panduan integrasi. Tanpa penyedia, backend inti tidak memanggil layanan AI eksternal. |

Untuk mengulang demo dari kondisi kosong, hentikan server dan penjadwal. Pilih direktori privat baru sebelum migrasi dan seed. Contoh PowerShell memakai `$env:QDEMIC_HOME = Join-Path $HOME ('.qdemic-demo-' + [guid]::NewGuid())`. Di Bash, gunakan `export QDEMIC_HOME="$(mktemp -d "$HOME/.qdemic-demo-XXXXXXXX")"`. Untuk kembali, gunakan lagi direktori sebelumnya. Tidak perlu menghapus database lama.

## Urutan proses dan penanganan gangguan

Di terminal kedua dengan lingkungan yang sama, periksa bahwa perintah berikut menampilkan False. Nilai True menunjukkan bahwa instalasi kehilangan paket tiket.

~~~text
python -c "from backend import create_app; print(create_app().config['PARTIAL_MODE'])"
~~~

Pada demo yang sudah memiliki adapter Anggota 4 dan 5, gunakan satu terminal tambahan dengan lingkungan yang sama. Jalankan `python -m backend scheduler --once` untuk satu putaran atau `python -m backend scheduler` untuk mengulang sampai Ctrl+C. Tanpa adapter algoritma proses berhenti dengan pemberitahuan. Tanpa responder, tidak ada klaim AI baru. Tiket menunggu tetap tersimpan. Gunakan pytest untuk mencoba alur dengan adapter uji.

Jika proses terputus sesudah klaim AI, hentikan penjadwal dan tinjau `python -m backend recover-ai`. Perintah tanpa ID hanya menampilkan ID dan waktu penugasan AI yang masih terbuka. Setelah memastikan tugas tersebut benar-benar terputus dan penanganan cadangan Anggota 5 tidak tersedia, jalankan `python -m backend recover-ai --assignment-id 81` dengan mengganti 81 menggunakan ID aktual. Perintah mengakhiri tugas itu dan mengeskalasi tiket ke manusia. Hasil terlambat dan pemulihan ulang ditolak. Aktifkan kembali penjadwal setelah pemeriksaan.

## Batas unggahan dan akses

Konfigurasi Flask memakai `MAX_CONTENT_LENGTH` 16 MiB untuk seluruh permintaan, `MAX_ATTACHMENT_BYTES` 5 MiB per file dan `ALLOWED_ATTACHMENT_MIMES` untuk PDF, PNG, JPEG, TXT UTF-8 dan DOCX. Nama fisik dibuat acak. Server memeriksa jenis, ukuran dan penanda dasar format. File unggahan tetap perlu diperlakukan sebagai data tidak tepercaya. `ALLOW_ADMIN_ATTACHMENT_DOWNLOAD` bawaan False. Lokasi upload sebaiknya hanya dapat diakses oleh akun yang menjalankan backend.
