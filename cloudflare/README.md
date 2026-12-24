# Gemini untuk QDEMIC

Pengguna Windows cukup menjalankan integration/START.bat dan masuk ke akun QDEMIC seperti biasa. Basis data tetap lokal. Saat meminta panduan, aplikasi mengirim nomor layanan dan jenis pertanyaan ke Worker publik. Pertanyaan asli, identitas, dan lampiran tetap lokal. Tindakan resmi tetap memerlukan petugas.

Worker mengirim materi katalog ke Google dan dapat memakai ulang jawaban selama satu jam pada instans yang sama. Pengguna berbagi kuota Google dan Cloudflare pemilik layanan. URL publik dapat dipakai pihak lain. Pantau pemakaian dan biaya. Untuk menjalankan demo tanpa koneksi eksternal, set QDEMIC_CLOUD=0 sebelum menjalankan START.bat.

## Pemilik layanan

Dari folder cloudflare, jalankan node --test worker.test.mjs, wrangler whoami, lalu wrangler deploy. Simpan key hanya lewat prompt wrangler secret put GEMINI_API_KEY. Masukkan URL HTTPS hasil deploy tanpa garis miring akhir ke WORKER_URL di integration/responder.py. Selama URL kosong, aplikasi memakai template lokal. Deploy ulang bila materi di service_templates berubah.

Untuk uji, pilih Konsultasi Tugas Akhir lalu tanyakan "Apa syarat konsultasi tugas akhir?". Periksa log "Jawaban Gemini lolos validasi." Jika Google atau Worker gagal atau hasilnya tidak memenuhi validasi, QDEMIC memakai template lokal.
