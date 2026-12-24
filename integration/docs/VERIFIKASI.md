# Verifikasi empat peran

[Audit dan batasan](FINAL.md) · [Rekaman HTTP](bukti/browser.json) · [Matriks API](MATRIKS.md)

Laporan ini menggunakan hasil pengujian 24 Desember 2026 yang sudah tersimpan. Finalisasi paket hanya memeriksa berkas dan integritas arsip.

| Pemeriksaan | Hasil tercatat |
|---|---|
| Regresi Python | 51 tes backend dan 61 tes integrasi lulus, total 112 |
| Sumber dan dataset | 241/241 berkas cocok, 14/14 JSON valid. Relasi mencakup 16 formulir, template jawaban, persyaratan dan prosedur, 10 informasi serta 4 template dokumen |
| Build produksi | 83 pengaitan staging, lint dan build berhasil. Vite 8.4.5 memproses 36 modul |
| Playwright | Chrome 159.0.8154.113, empat peran, 16 screenshot. Server mencatat keberhasilan untuk 54 pasangan metode dan rute melalui UI serta permintaan HTTP Playwright |
| Jaringan browser | 638 respons API, terdiri dari 615 HTTP 200, 14 HTTP 201, 2 HTTP 204 dan 7 HTTP 401 yang diharapkan. Enam pemeriksaan sesi tanpa akses dan satu login salah. Tidak ada kegagalan jaringan atau status tak terduga yang tercatat |
| Database | SQLite sementara, 16 tabel, versi 2, integritas ok, tanpa pelanggaran foreign key. Regresi mencakup 30 pengguna bersamaan, 7 agen, benturan klaim dan pelepasan petugas |
| AI | Uji lokal 5/5 pada test_ai.py. Transport palsu menguji Gemini dan 9Router, termasuk timeout, kegagalan HTTP dan jawaban tidak sah. Skrip test_9router.py asli gagal akibat argumen knowledge_base. Uji kompatibilitas dalam integration lulus memakai alias kb |
| Windows | START.bat membuka Chrome headless dari ekstraksi bersih tanpa Node di PATH. Worker mencapai AI_RESPONDED. Setelah restart melalui run.py, tiket dan katalog tetap tersimpan |

Uji browser memakai server loopback, akun latihan dan database sementara. Putaran worker dikendalikan selama uji browser agar edit dan pembatalan dapat direproduksi. Worker otomatis diuji terpisah saat pengujian launcher. Verifikasi mencakup isi respons, perubahan SQLite, berkas unduhan, filter, kuota dan akses setelah transfer. Cakupan rute tidak menjamin setiap variasi input, tombol atau ukuran layar telah diuji. Tidak ada panggilan provider berbayar.

## Bukti layar

- [01 login ditolak](bukti/01-login-ditolak.png)
- [02 mahasiswa menunggu](bukti/02-mahasiswa-menunggu.png)
- [03 dosen](bukti/03-dosen.png)
- [04 sebelum aging](bukti/04-sebelum-aging.png)
- [05 aging 180](bukti/05-aging-180.png)
- [06 aging 360](bukti/06-aging-360.png)
- [07 jawaban lokal](bukti/07-jawaban-lokal.png)
- [08 penawaran](bukti/08-penawaran.png)
- [09 percakapan](bukti/09-percakapan.png)
- [10 transfer](bukti/10-transfer.png)
- [11 penilaian](bukti/11-penilaian.png)
- [12 pengguna](bukti/12-pengguna.png)
- [13 laporan](bukti/13-laporan.png)
- [14 log](bukti/14-log.png)
- [15 mobile](bukti/15-mobile.png)
- [16 kuota](bukti/16-kuota.png)
