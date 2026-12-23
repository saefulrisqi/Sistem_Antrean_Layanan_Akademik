# SKENARIO PENGUJIAN SISTEM QDEMIC

## 1. Tujuan Pengujian

Pengujian dilakukan untuk memastikan bahwa fitur-fitur pada sistem QDEMIC berjalan sesuai dengan kebutuhan dan rancangan sistem. Pengujian mencakup fungsi mahasiswa, dosen, administrator, petugas, pengelolaan antrean, klasifikasi prioritas, estimasi waktu pelayanan, pencocokan permasalahan menggunakan AI, notifikasi, serta pengaturan hak akses pengguna.

## 2. Metode Pengujian

Metode yang digunakan adalah Black Box Testing, yaitu pengujian berdasarkan masukan dan keluaran sistem tanpa memeriksa kode program secara langsung.

Pengujian dilakukan dengan memberikan masukan tertentu, kemudian membandingkan hasil aktual dengan hasil yang diharapkan.

## 3. Skenario Pengujian Mahasiswa

| ID | Fitur | Skenario Pengujian | Hasil yang Diharapkan |
|---|---|---|---|
| MHS001 | Login | Mahasiswa memasukkan akun yang valid | Berhasil masuk ke dashboard |
| MHS002 | Login | Mahasiswa memasukkan kata sandi yang salah | Sistem menampilkan pesan kesalahan |
| MHS003 | Dashboard | Mahasiswa membuka dashboard | Informasi akun dan antrean ditampilkan |
| MHS004 | Pengajuan layanan | Mahasiswa memilih layanan akademik | Layanan berhasil dipilih |
| MHS005 | Pengajuan layanan | Mahasiswa mengirim keluhan tanpa mengisi deskripsi wajib | Sistem meminta deskripsi dilengkapi |
| MHS006 | Upload dokumen | Mahasiswa mengunggah dokumen pendukung yang sesuai | Dokumen berhasil diunggah |
| MHS007 | Nomor antrean | Mahasiswa mengajukan antrean dengan data valid | Nomor antrean dibuat |
| MHS008 | Batas antrean | Mahasiswa mengajukan antrean ketika sudah memiliki 3 antrean aktif | Pengajuan keempat ditolak |
| MHS009 | Status antrean | Mahasiswa melihat posisi antrean | Posisi antrean ditampilkan |
| MHS010 | Estimasi waktu | Mahasiswa melihat estimasi waktu tunggu | Estimasi waktu ditampilkan |
| MHS011 | Pembatalan | Mahasiswa membatalkan antrean yang memenuhi syarat | Antrean berhasil dibatalkan dan status menjadi CANCELLED |
| MHS012 | Riwayat | Mahasiswa membuka riwayat pelayanan | Riwayat antrean ditampilkan |
| MHS013 | Profil | Mahasiswa memperbarui informasi profil | Perubahan profil tersimpan |

## 4. Skenario Pengujian Dosen

| ID | Fitur | Skenario Pengujian | Hasil yang Diharapkan |
|---|---|---|---|
| DOS001 | Login | Dosen memasukkan akun yang valid | Berhasil masuk ke dashboard dosen |
| DOS002 | Dashboard | Dosen membuka dashboard | Informasi akun dan antrean ditampilkan |
| DOS003 | Pengajuan layanan | Dosen memilih kategori layanan | Kategori layanan dosen ditampilkan |
| DOS004 | Pengajuan layanan | Dosen mengirim keluhan akademik | Pengajuan berhasil diterima |
| DOS005 | Nomor antrean | Dosen mengajukan antrean dengan data valid | Nomor antrean dibuat |
| DOS006 | Prioritas | Dosen mengajukan permasalahan akademik | Sistem memberikan klasifikasi prioritas |
| DOS007 | Status antrean | Dosen memantau antrean | Posisi dan status antrean ditampilkan |
| DOS008 | Estimasi waktu | Dosen melihat perkiraan waktu tunggu | Estimasi waktu ditampilkan |
| DOS009 | Riwayat | Dosen membuka riwayat pelayanan | Riwayat pelayanan ditampilkan |
| DOS010 | Profil | Dosen memperbarui informasi profil | Perubahan profil tersimpan |

## 5. Skenario Pengujian Administrator

| ID | Fitur | Skenario Pengujian | Hasil yang Diharapkan |
|---|---|---|---|
| ADM001 | Login | Administrator memasukkan akun yang valid | Berhasil masuk ke dashboard admin |
| ADM002 | Statistik | Administrator membuka halaman statistik | Statistik sistem ditampilkan |
| ADM003 | Monitoring antrean | Administrator melihat seluruh antrean | Data antrean ditampilkan |
| ADM004 | Data pengguna | Administrator menambahkan data mahasiswa atau dosen | Data berhasil disimpan |
| ADM005 | Kategori layanan | Administrator menambahkan kategori layanan | Kategori berhasil ditambahkan |
| ADM006 | Knowledge base | Administrator mengubah data layanan atau permasalahan | Perubahan data tersimpan |
| ADM007 | Aturan prioritas | Administrator mengubah aturan prioritas | Aturan baru tersimpan |
| ADM008 | Standar durasi | Administrator mengubah durasi pelayanan | Durasi baru tersimpan |
| ADM009 | Aging | Administrator mengubah parameter Aging | Parameter baru tersimpan |
| ADM010 | Monitoring AI | Administrator membuka informasi kinerja AI | Informasi kinerja AI ditampilkan |
| ADM011 | Laporan | Administrator membuat laporan PDF | Laporan PDF berhasil dibuat |
| ADM012 | Laporan | Administrator membuat laporan Excel | Laporan Excel berhasil dibuat |
| ADM013 | Pengaturan | Administrator mengubah pengaturan sistem | Pengaturan berhasil disimpan |

## 6. Skenario Pengujian Antrean dan Prioritas

| ID | Fitur | Skenario Pengujian | Hasil yang Diharapkan |
|---|---|---|---|
| ANT001 | Prioritas | Pengguna mengajukan permasalahan dengan urgensi tinggi | Sistem memberikan rekomendasi prioritas HIGH |
| ANT002 | Prioritas | Pengguna mengajukan permasalahan dengan urgensi sedang | Sistem memberikan rekomendasi prioritas MEDIUM |
| ANT003 | Prioritas | Pengguna mengajukan permintaan informasi biasa | Sistem memberikan rekomendasi prioritas LOW |
| ANT004 | Aging | Antrean berprioritas rendah menunggu dalam waktu lama | Nilai prioritas meningkat sesuai aturan Aging |
| ANT005 | Urutan antrean | Terdapat antrean dengan tingkat prioritas berbeda | Antrean diurutkan sesuai aturan prioritas dan Aging |
| ANT006 | Non-preemptive | Antrean baru dengan prioritas tinggi masuk ketika pelayanan sedang berlangsung | Pelayanan yang sedang berlangsung tetap diselesaikan |
| ANT007 | Pemanggilan | Petugas memanggil antrean berikutnya | Antrean masuk ke proses pelayanan dengan status HUMAN_PROCESSING |
| ANT008 | Penyelesaian | Petugas menyelesaikan pelayanan | Status antrean berubah menjadi COMPLETED |

## 7. Skenario Pengujian AI dan Dataset

| ID | Fitur | Skenario Pengujian | Hasil yang Diharapkan |
|---|---|---|---|
| AI001 | Pencocokan keluhan | Pengguna memasukkan keluhan yang sesuai dengan dataset | Sistem menemukan kategori permasalahan yang sesuai |
| AI002 | Pencocokan keluhan | Pengguna memasukkan variasi kalimat dari permasalahan yang sama | Sistem dapat mengenali permasalahan yang sesuai |
| AI003 | Pencocokan keluhan | Pengguna memasukkan keluhan yang tidak terdapat dalam dataset | Sistem memberikan respons bahwa permasalahan belum dikenali atau meminta klarifikasi |
| AI004 | Identifikasi layanan | AI berhasil mengenali permasalahan | Sistem menghubungkan hasil identifikasi dengan layanan yang sesuai |
| AI005 | Klasifikasi prioritas | Keluhan mengandung kondisi mendesak dan berdampak besar | Sistem mempertimbangkan rekomendasi prioritas HIGH |
| AI006 | Asisten AI | Pengguna mengajukan pertanyaan mengenai layanan akademik | AI memberikan informasi sesuai knowledge base |

## 8. Skenario Pengujian Estimasi Waktu

| ID | Fitur | Skenario Pengujian | Hasil yang Diharapkan |
|---|---|---|---|
| EST001 | Durasi bawaan | Data transaksi pelayanan kurang dari 5 | Sistem menggunakan durasi bawaan simulasi |
| EST002 | Moving Average | Tersedia minimal 5 transaksi pelayanan | Sistem menghitung rata-rata berdasarkan data transaksi |
| EST003 | Batas data | Tersedia lebih dari 20 transaksi | Sistem menggunakan maksimal 20 transaksi terakhir |
| EST004 | Pencilan | Terdapat durasi lebih dari 3 kali median | Data pencilan tidak digunakan dalam perhitungan |
| EST005 | Estimasi antrean | Terdapat beberapa antrean yang menunggu | Sistem menghitung perkiraan waktu tunggu |
| EST006 | Banyak loket | Terdapat lebih dari satu loket aktif | Estimasi memperhitungkan jumlah loket aktif |
| EST007 | Status SPM | Estimasi tidak lebih dari 80% SPM | Status ditampilkan sebagai AMAN |
| EST008 | Status SPM | Estimasi lebih dari 80% hingga sama dengan SPM | Status ditampilkan sebagai WASPADA |
| EST009 | Status SPM | Estimasi melebihi SPM | Status ditampilkan sebagai BERISIKO |

## 9. Skenario Pengujian Kasus Khusus

| ID | Fitur | Skenario Pengujian | Hasil yang Diharapkan |
|---|---|---|---|
| KHS001 | Login | Pengguna mengirim formulir login tanpa mengisi data | Sistem meminta data login dilengkapi |
| KHS002 | Pengajuan antrean | Pengguna mengirim data pengajuan yang tidak lengkap | Sistem menolak pengajuan dan menampilkan pesan |
| KHS003 | Upload dokumen | Pengguna mengunggah berkas dengan format tidak didukung | Sistem menolak berkas |
| KHS004 | Antrean | Pengguna mencoba membatalkan antrean yang sudah selesai | Sistem menolak pembatalan |
| KHS005 | Dataset | Pengguna memasukkan keluhan kosong | Sistem meminta keluhan diisi |
| KHS006 | Dataset | Pengguna memasukkan keluhan yang tidak jelas | Sistem meminta informasi tambahan |
| KHS007 | Estimasi | Tidak terdapat data transaksi dan durasi bawaan tidak tersedia | Sistem menampilkan informasi estimasi tidak tersedia |
| KHS008 | Antrean | Tidak ada loket yang aktif | Sistem tidak melakukan pemanggilan antrean dan memberikan informasi kondisi loket |

## 10. Skenario Pengujian Petugas, Notifikasi, dan Hak Akses

### A. Pengujian Petugas

| ID | Fitur | Skenario Pengujian | Hasil yang Diharapkan |
|---|---|---|---|
| PTG001 | Login | Petugas memasukkan akun yang valid | Berhasil masuk ke dashboard petugas |
| PTG002 | Monitoring | Petugas melihat antrean yang tersedia | Daftar antrean ditampilkan |
| PTG003 | Pengambilan antrean | Petugas mengambil antrean berikutnya | Antrean berhasil diproses dengan status HUMAN_PROCESSING |
| PTG004 | Penyelesaian | Petugas menyelesaikan pelayanan | Status antrean berubah menjadi COMPLETED |

### B. Pengujian Notifikasi

| ID | Fitur | Skenario Pengujian | Hasil yang Diharapkan |
|---|---|---|---|
| NOT001 | Notifikasi | Antrean berhasil dibuat | Pengguna menerima pemberitahuan |
| NOT002 | Notifikasi | Status antrean berubah | Pengguna menerima informasi perubahan status |
| NOT003 | Notifikasi | Antrean dialihkan kepada petugas | Pengguna menerima pemberitahuan pengalihan |

### C. Pengujian Hak Akses

| ID | Fitur | Skenario Pengujian | Hasil yang Diharapkan |
|---|---|---|---|
| AKS001 | Hak akses | Mahasiswa mencoba membuka halaman administrator | Akses ditolak |
| AKS002 | Hak akses | Dosen mencoba mengakses fitur administrator | Akses ditolak |
| AKS003 | Hak akses | Petugas mencoba mengakses pengaturan administrator | Akses ditolak |
| AKS004 | Hak akses | Pengguna membuka data yang bukan miliknya | Akses ditolak |

### D. Pengujian Pengeditan dan Pengalihan AI

| ID | Fitur | Skenario Pengujian | Hasil yang Diharapkan |
|---|---|---|---|
| EDT001 | Pengeditan antrean | Pengguna mengubah informasi antrean sebelum diproses | Perubahan berhasil disimpan |
| EDT002 | Pengeditan antrean | Pengguna mengubah antrean yang sudah selesai | Sistem menolak perubahan |
| ESC001 | Pengalihan AI | AI tidak menemukan jawaban dalam knowledge base | Permasalahan dialihkan kepada petugas dengan status ESCALATED |
| ESC002 | Pengalihan AI | Pengguna meminta bantuan petugas | Permasalahan diteruskan kepada petugas dengan status ESCALATED |
| ESC003 | Pengalihan AI | Permasalahan membutuhkan persetujuan manusia | AI tidak mengambil keputusan dan mengalihkan kepada petugas dengan status ESCALATED |

## 11. Dokumentasi Hasil Pengujian

Setiap skenario pengujian akan dilaksanakan dan dicatat dalam file `hasil_pengujian.md`.

Hasil pengujian mencakup:
- ID pengujian.
- Hasil aktual.
- Status pengujian (Berhasil atau Gagal).
- Catatan kendala jika ditemukan.

Status pengujian hanya ditentukan setelah skenario benar-benar dijalankan.

## 12. Catatan Konsistensi Sistem

Seluruh skenario pengujian menggunakan kode status antrean yang telah disepakati dalam rancangan sistem QDEMIC, yaitu:

- `WAITING`
- `AI_PROCESSING`
- `AI_RESPONDED`
- `ESCALATED`
- `HUMAN_PROCESSING`
- `COMPLETED`
- `CANCELLED`

Sistem tidak menggunakan status antrean tambahan di luar daftar tersebut. Status prioritas menggunakan `HIGH`, `MEDIUM`, dan `LOW`, sedangkan status estimasi pelayanan menggunakan `AMAN`, `WASPADA`, dan `BERISIKO`.