# Integrasi backend Anggota 3

## Struktur modul yang sudah terpasang

1. Paket menyertakan `backend/tickets/`, `tests/backend_tickets/` dan `docs/backend/tickets/` bersama modul inti di akar yang sama.
2. backend/tickets/__init__.py mengekspor bp bernama tickets. Factory backend.create_app memasangnya satu kali di /api/v1. Rute seperti /tickets relatif terhadap awalan tersebut. Kesalahan impor internal tetap diteruskan.
3. Semua rute tulis terlindungi CSRF secara global. Gunakan `backend.core.auth.require_roles(*roles)` untuk memeriksa akun aktif. Tanpa argumen, semua peran yang login diizinkan. `flask.g.user` memuat user_id, login_id, display_name, role_code, program_code. Pemilik rute wajib memeriksa kepemilikan, prodi dan penugasan aktif tiap objek, termasuk unduhan di `app.config["UPLOAD_FOLDER"]`.
4. Modul tiket menyediakan pengajuan, aksi dan riwayat tiket, lampiran, penilaian, percakapan, notifikasi, tiket petugas, GET /admin/queue dan POST /tickets/{id}/priority. Gunakan `backend.core.errors.ApiError(status, code, message)` dengan pesan aman. Rute inti tercantum di [HTTP.md](HTTP.md).

## Kontrak penyimpanan

`backend.core.db.get_db()` mengembalikan koneksi SQLite per konteks Flask dengan sqlite3.Row dan foreign keys aktif. Gunakan `with write_tx() as conn` untuk BEGIN IMMEDIATE. Keluar normal melakukan commit. Eksepsi memicu rollback. Jangan memulai transaksi kedua atau menjalankan commit dari fungsi penerima conn.

Untuk tiket baru, cek akun, layanan, batas tiga dan duplikasi dalam transaksi. Hanya COMPLETED dan CANCELLED membebaskan kuota. AI_RESPONDED tetap aktif. Saat buka kembali, cek lagi kuota dan duplikasi, pertahankan nomor lama dan ubah COMPLETED menjadi ESCALATED. Gunakan klausa versi dan status lama pada UPDATE. Bila rowcount nol, naikkan ApiError 409. Perbarui versi, antrean, tugas, audit dan notifikasi dalam transaksi yang sama.

Gunakan `next_counter(conn, "counter:ticket:C")` untuk LOW, B untuk MEDIUM dan A untuk HIGH. Angka mulai 1. Format minimum tiga digit, misalnya `f"C{n:03d}"`. Gunakan `next_counter(conn, "counter:queue_entry")` untuk urutan baru. Seed menyelaraskan batas bawah dengan nomor dan entri yang ada tanpa menurunkan pencacah. `updated_by` menggunakan ID bootstrap ADM001.

`backend.core.audit.log_event(conn, actor_id=..., ticket_id=..., action=..., changes=...)` tidak melakukan commit. actor_id dan ticket_id boleh None. Pakai kode aksi teknis tetap tanpa identitas. Kirim perubahan sebagai dict datar seperti `{"from":"WAITING","to":"AI_PROCESSING","version":2,"agent_id":1}`. Daftar izin di `backend/core/audit.py` menyimpan angka, status dan alasan terstruktur. Teks alasan bebas menjadi OTHER. Jangan kirim isi formulir, pesan, nama, token atau kredensial.

## Fungsi di backend.tickets.hooks

Semua fungsi menerima conn sebagai argumen pertama. Parameter berikutnya bernama. Fungsi ini dipanggil secara internal.

| Fungsi | Argumen bernama | Hasil |
|---|---|---|
| apply_queue_update | ticket_id, version, update | Tiket WAITING terbaru. update berisi current_priority, queue_entered_at, aging_started_at, estimated_wait |
| claim | ticket_id, version, agent_id | Tiket setelah klaim beserta assignment_id. Periksa ulang status, versi dan ketersediaan |
| finish_ai | assignment_id, result | Tiket setelah satu jawaban AI/TEMPLATE atau pengalihan. Gunakan kontrak AI.md |
| assign_officer | ticket_id, version, officer_id | Tiket ESCALATED dengan satu tawaran aktif |
| release_officer | officer_id, actor_id | Daftar ID tiket yang dilepas sesuai urutan pengalihan |

Saat petugas dinonaktifkan, API akun memanggil release_officer dalam transaksi yang sama. Hook menutup tugas, menjaga riwayat, mengembalikan tiket ke ESCALATED, menaikkan versi dan mencatat notifikasi. Jika ada tugas terbuka tanpa hook, API membatalkan perubahan dengan 503. Hasil hook yang tidak sesuai membatalkan transaksi dengan 409.

Sesudah commit, core memanggil choose_officer untuk setiap tiket yang dilepas. Snapshot yang sama dipakai saat penugasan reguler dan setelah penonaktifan. Snapshot berisi `escalated_tickets` dengan ticket_id, program_code, version, status serta `officers` dengan officer_id, program_code, is_active, open_assignments_count dan last_assigned_at. Hanya kandidat aktif satu prodi yang diteruskan ke assign_officer. Jika belum ada calon, tiket tetap ESCALATED. Penjadwal meninjau kembali tiket tanpa penugasan pada putaran berikutnya.

## Penjadwal dan adapter

Jalankan server dan **satu** penjadwal dari dua terminal memakai lingkungan dan QDEMIC_HOME yang sama. Penjadwal tidak dimulai otomatis saat impor, saat server berjalan atau ketika pytest membuat app.

```text
python -m backend scheduler --once
python -m backend scheduler
```

Perintah pertama menjalankan satu putaran. Perintah kedua mengulang dengan jeda lima detik hingga Ctrl+C. Tanpa modul tiket atau algoritma, proses memberi keterangan lalu berhenti. Fungsi `backend.core.integration.run_once(app, now=...)` memanggil `backend.tickets.integration.run_once(now=..., algorithm=..., responder=...)` dalam app context. Waktu bawaan berzona Asia/Jakarta.

| Pemilik | Pemasangan | Kontrak |
|---|---|---|
| Anggota 4 | `algorithms.integration` atau objek konfigurasi `ALGORITHM` | is_open(now) mengembalikan bool. select_next(snapshot, now) memberi ticket_id, version, agent_id atau None. queue_updates(snapshot, now) memberi daftar ticket_id, version, update. choose_officer(snapshot, ticket_id) memberi officer_id atau None |
| Anggota 4 | simulate(payload) pada adapter yang sama | Memproses data fiktif terisolasi. API meneruskan payload admin tanpa koneksi database. Tanpa fungsi ini API mengembalikan 503 |
| Anggota 5 | `ai.integration` atau objek konfigurasi `RESPONDER` | answer(payload) menghasilkan dict sesuai AI.md. Gunakan hanya data tersaring. Bila adapter belum ada, responder bernilai None |

Jalur impor di atas merupakan titik sambung lokal yang dipilih karena adapter lengkap belum ada. Saat responder None, integrasi tiket hanya boleh merawat antrean dan penugasan petugas, tanpa klaim AI baru. Periksa jam, kapasitas dan ketersediaan sebelum klaim. Lepaskan transaksi saat menunggu penyedia, lalu cocokkan penugasan saat menyimpan hasil. Tidak ada implementasi algoritma atau penyedia pengganti dalam kode produksi.

## Pertukaran data antaranggota

| Penerima | Data dan batas tanggung jawab |
|---|---|
| Anggota 1 dan 2 | Gunakan cookie dan token CSRF, katalog sesuai peran, allowed_actions, version dan pesan galat. Setelah 409 muat ulang detail. Antarmuka berada di luar paket ini. |
| Anggota 4 | Snapshot memuat waiting_tickets, ai_agents, officers, escalated_tickets, operational_hours, service_durations dan settings. Jadwal memakai hari ISO 1–7. Durasi adalah sampel menit penugasan AI sukses dan SPM, tanpa isi percakapan. Metode describe_queue opsional memasok urutan untuk GET /admin/queue. Modul ini juga boleh mengekspor simulate untuk data uji terisolasi. |
| Anggota 5 | Adapter lokal menerima assignment_id untuk korelasi, ID layanan dan rujukan, nama layanan, pertanyaan tersaring serta pilihan formulir terbatas. Buang semua ID internal sebelum menghubungi penyedia. Jangan teruskan lampiran atau identitas. Jika data tidak aman, kembalikan ESCALATE. Model, validasi isi, dan pilihan template dikelola oleh Anggota 5. |
| Anggota 6 | Masukkan materi resmi melalui API admin dan siapkan QA lintas modul. Data seed bersifat fiktif. Sumber baru mendapat ID revisi baru agar riwayat tetap konsisten. |

Gunakan ALGORITHM sebagai nama konfigurasi utama. ALGORITHM_ADAPTER tetap diterima bila ALGORITHM tidak diatur. Kontrak adapter mengharuskan operasi pemilihan lokal yang singkat. Pemilihan dan pemeriksaan ulang kapasitas berada di transaksi tulis. Panggilan responder dilakukan setelah commit. Hasil yang salah format, ID tidak cocok, atau rujukan nonaktif menyebabkan eskalasi pada penugasan yang masih sah. Keluaran yang datang sesudah penugasan ditutup tidak dapat menerbitkan balasan kedua.

## Verifikasi gabungan

~~~text
python -m pytest -q -ra -W error tests/backend_core tests/backend_tickets
python -m pytest -vv tests/backend_core/test_http.py
~~~

Tes HTTP menjalankan server pada port sementara di loopback. Database, sesi, CSRF, rute tiket dan hook memakai kode produksi. Hanya pilihan algoritma dan respons uji berasal dari adapter tes. Lihat [laporan hasil](PENGUJIAN.md).
