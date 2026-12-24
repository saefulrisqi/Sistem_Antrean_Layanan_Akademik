# QDEMIC • Portal empat peran

Paket `QDEMIC-Frontend-Integration-FINAL.zip` membawa dua folder pengganti untuk repositori [Sistem Antrean Layanan Akademik](https://github.com/saefulrisqi/Sistem_Antrean_Layanan_Akademik) pada commit `b209e200934c0b23c177028113854d406c9733f2589bec7d31ef2af72ee4e057`.

## Cara memasang

1. Pakai salinan bersih commit tersebut. Simpan cadangan jika ada pekerjaan lokal. Ekstrak ZIP ke direktori kosong.
2. Pindahkan `frontend/` dan `integration/` lama ke luar salinan kerja, lalu salin dua folder dari ZIP ke akar repo. Penggantian utuh penting agar 15 halaman atau aset lama dan bundle sebelumnya tidak tertinggal. Pertahankan berkas bertitik seperti `site/.frontend_manifest.json`.
3. Pastikan `ai/`, `algorithms/`, `bendase/`, `knowledge_base/`, `service_templates/`, `testing/` dan `desain(png)/` tetap ada dari repo. Paket ini memerlukan repo tersebut.
4. Gunakan Python 3.12 dengan pip dan venv. Di Windows klik dua kali **integration/START.bat**. Alternatif dari akar repo adalah `python integration/run.py`. Pemasangan pertama memerlukan akses ke indeks paket Python. Node hanya diperlukan untuk membangun ulang UI dan tes yang membangun UI.
5. Buat sandi latihan saat diminta (minimal delapan karakter). Server lokal membuka [halaman login](http://127.0.0.1:8000/#login). Gunakan Ctrl+C untuk berhenti. Jika port terpakai, jalankan `python integration/run.py --port 8010`. Opsi `--no-browser` menonaktifkan pembukaan otomatis.

| Peran | ID login demo | Langkah awal |
|---|---|---|
| Mahasiswa | MHS001, MHS002 | Buat Pengajuan → Akademik dan Perkuliahan → Konsultasi Tugas Akhir |
| Dosen | DSN001 | Ajukan Konsultasi Beban Mengajar |
| Petugas | PTG001 sampai PTG006 | Periksa Antrean Eskalasi pada akun yang menerima penawaran |
| Administrator | ADM001 | Periksa Antrean, Visualisasi Algoritma, Pengaturan dan Laporan |

Semua akun awal memakai sandi latihan yang dibuat pada inisialisasi. Gunakan profil terpisah atau konteks privat terpisah untuk demo lintas peran. Tab dalam profil yang sama berbagi cookie. Pada restart, masuk lagi menggunakan sandi terakhir. Data pengguna dan tiket tetap ada. Gunakan data fiktif untuk demonstrasi lokal.

## Contoh demo

Masukkan NIM numerik, isi seluruh kolom wajib, lalu tulis “Apa syarat konsultasi tugas akhir?” pada deskripsi. Pada jam buka, tunggu worker mengisi jawaban. Pilih **Masalah selesai** untuk mengembalikan kuota, atau **Minta bantuan petugas** untuk eskalasi. Pada akun yang menerima penawaran pilih **Ambil**, kirim balasan, lalu transfer ke rekan aktif. Penerima baru dapat membalas dan mengisi ringkasan penyelesaian. Pemohon dapat memberi nilai atau membuka kembali kasus.

Layanan demo buka setiap hari 24 jam WIB. Pasangan 00:00-23:59 mencakup menit terakhir hingga tengah malam. Saat pertama dijalankan, jadwal bawaan lama Senin-Jumat 08:00-16:00 diperbarui otomatis. Jadwal kustom dan pengecualian tanggal khusus tetap berlaku. Grafik +180 dan +360 memproyeksikan menit kerja bila tiket tetap menunggu. Proyeksi tidak memodifikasi antrean.

## Konfigurasi proses

| Variabel | Fungsi |
|---|---|
| `QDEMIC_INTEGRATION_HOME` | Direktori data. Default `~/.qdemic/integration` berisi `portal.sqlite3` dan `uploads/`. Saat membuat cadangan, hentikan server lalu salin seluruh direktori termasuk berkas WAL bila ada. |
| `QDEMIC_RUNTIME_HOME` | Direktori induk lingkungan Python otomatis. Default `~/.qdemic`. |
| `DEMO_PASSWORD` | Opsional untuk inisialisasi otomatis database kosong. Hapus dari lingkungan setelah penggunaan. |
| `QDEMIC_GEMINI`, `QDEMIC_9ROUTER` | Default keduanya 0. Pilih tepat satu bernilai 1 hanya bila memang perlu klasifikasi gaya eksternal. |
| `AI_MODE`, `AI_PROVIDER` | Untuk pilihan eksplisit, isi keduanya dengan `gemini` atau `9router` sesuai sakelar. Mode `live` juga diizinkan untuk AI_MODE. |
| `GEMINI_API_KEY` atau `ROUTER_API_KEY` | Hanya di lingkungan proses server bila provider diaktifkan. Hindari menyimpan di dalam repo. |

Tanpa provider, responder memilih template dan persyaratan lokal. Jika provider diaktifkan, isi permintaan keluar hanya instruksi tetap dengan pilihan “persyaratan” atau “panduan”. Respons eksternal hanya dapat menentukan urutan bagian jawaban. Timeout, kegagalan provider, atau format yang tidak dikenali mempertahankan jawaban lokal. Batas waktu permintaan dikendalikan `AI_TIMEOUT_SECONDS` dengan rentang 1–15 detik di adapter.

**Perhatian** — `ai/.env` masih belum diabaikan oleh aturan Git di akar. Pemilik repo perlu menambahkan pola `/ai/.env`. Jangan menyalin kunci ke frontend, Git, ZIP, tangkapan layar, atau perintah yang tercatat di riwayat.

## Verifikasi dan pengembangan

Dari akar repo jalankan perintah berikut.

```powershell
python integration/verify.py
python integration/build_ui.py --check
python testing/cek_json.py
python testing/cek_relasi.py
python integration/run.py --test
```

Pakai `python integration/build_ui.py --lint` untuk menghasilkan ulang build lewat npm ci, npm run lint dan npm run build di staging. Jalankan regresi dengan Node.js, npm serta akses ke cache atau registry npm. `--current-env` hanya untuk lingkungan yang sudah memiliki seluruh dependensi Python. Bila aset sumber berubah, bangun ulang dan pastikan `--check` lulus sebelum demo.

Uji browser menggunakan Python dengan dependensi `integration/requirements.txt`, paket `playwright` dan Chrome. Jalankan `python integration/browser_qa.py`. Skrip memakai data latihan sementara, menulis ulang bukti di `integration/docs/bukti/` dan mengatur putaran worker sendiri. Saat uji launcher, worker berjalan otomatis.

## Panduan tim

- [Audit integrasi, batasan dan daftar perubahan Git](docs/FINAL.md)
- [Matriks fitur, kontrak request dan respons](docs/MATRIKS.md)
- [Hasil pengujian dan screenshot](docs/VERIFIKASI.md)
- [Inventaris desain dan jalur uji](docs/DESAIN.md)
- [Daftar rute asli](../bendase/docs/backend/RUTE.md)
