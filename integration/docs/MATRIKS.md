# Matriks fitur dan API

[Ringkasan integrasi](FINAL.md) · [Bukti pengujian](VERIFIKASI.md)

Semua jalur relatif terhadap `/api/v1`. Pemohon mencakup mahasiswa dan dosen. Kolom bukti merujuk pada pengujian sebelumnya. Daftar lengkap di bawah mengikuti catatan server.

| Fitur | Peran | Komponen | Endpoint | Layanan backend | Data | Algoritma atau AI | Bukti |
|---|---|---|---|---|---|---|---|
| Masuk, sesi, keluar | Semua | AuthPage, PortalContext | csrf, session, me | core.auth | users, roles, sesi memori | — | Chrome, 401 dan pemulihan |
| Ubah sandi | Semua | ProfilePage | me/password | core.auth | users | — | Chrome, 204 |
| Formulir dinamis | Pemohon | SubmissionPage | services, tickets | admin.routes, submissions | services, categories, tickets | Prioritas awal | Chrome, validasi dan kuota |
| Posisi dan estimasi | Pemohon | ApplicantPortal | student/summary, lecturer/summary | portal, queue_bridge | tickets, queues, operational_hours | PriorityQueue, WaitTimeEstimator | Chrome dan regresi |
| Edit, batal, riwayat | Pemohon | ApplicantTicketDetail | tickets/{id}, cancel | submissions, applicant | tickets, queues, activity_logs | Reset FIFO dan aging | Chrome dan SQLite |
| Lampiran privat | Pemohon, petugas berhak | Detail tiket | tickets/{id}/attachments, attachments/{id} | attachments | attachments, berkas privat | — | Unggah, unduh dan penolakan akses |
| Jawaban dan eskalasi | Pemohon | ApplicantTicketDetail | resolve, escalate | responder, applicant | knowledge_base, messages, assignments | Pencocokan lokal, penawaran petugas | Chrome dan provider palsu |
| Penawaran dan klaim | Petugas | OfficerPortal | officer/tickets, agents, accept | queue, officer | tickets, assignments, ai_agents | OfficerAssigner | Chrome dan klaim bersamaan |
| Percakapan dan notifikasi | Pemohon, petugas | TicketChat, AppShell | messages, notifications | communication | messages, notifications | — | Chrome, chat dua arah |
| Transfer dan penyelesaian | Petugas | OfficerTicketDetail | officer/peers, transfer, complete | read_models, officer | users, assignments, tickets | Filter prodi | Chrome, akses lama dicabut |
| Umpan balik dan buka kembali | Pemohon | ApplicantTicketDetail | rating, reopen | communication, applicant | ratings, tickets | Pemeriksaan kuota | Chrome dan SQLite |
| Akun dan petugas | Admin | AdminPortal | admin/users | resources, release_officer | users, assignments | Penawaran ulang | Chrome dan regresi |
| Agen, antrean dan prioritas | Admin | AdminPortal | admin/agents, admin/queue, priority | resources, queue | ai_agents, queues | MultiServerScheduler | Chrome dan regresi |
| Katalog dan template | Admin | AdminPortal | admin/categories, admin/services, admin/knowledge-base | resources | categories, services, knowledge_base | Revisi referensi | Chrome, simpan dan revisi |
| Jadwal dan konfigurasi | Admin | AdminPortal | admin/operational-hours, admin/settings | admin.routes | operational_hours, settings | OperatingCalendar | Chrome dan SQLite |
| Statistik, ekspor, audit | Admin | AdminPortal | admin/reports, admin/logs | reports, admin.routes | tickets, assignments, activity_logs | Agregasi WIB | Filter tanggal, PDF dan XLSX |
| Simulasi dan aging | Admin | VisualisasiPage | admin/simulations, admin/queue | queue_bridge | Snapshot antrean | Heap, FIFO, +180 dan +360 menit kerja | Chrome, prioritas tersimpan tetap |

## Kontrak pemanggilan

Gunakan cookie dari origin yang sama. Ambil `GET /csrf` lalu kirim nilai `csrf_token` pada header `X-CSRF-Token` untuk setiap mutasi. Login memakai `POST /session` dengan JSON `{"login_id":"MHS001","password":"<sandi latihan>"}`. Ambil token baru setelah rotasi sesi. `GET /me` mengembalikan identitas, peran dan kuota.

Kirim `POST /tickets` dengan `service_id`, `description` dan objek `form_data` sesuai skema layanan. Untuk multipart, isi `payload` dengan JSON yang sama dan ulangi bagian `file` sesuai kebutuhan. Respons 201 memuat ID, nomor, status dan versi. Gunakan `allowed_actions` serta `version` terbaru untuk transisi. Transfer menambahkan `officer_id` dan `reason`, penyelesaian memakai `summary`. Pesan memakai `body`, rating memakai `score` dan `comment`.

Daftar berhalaman menerima `page` dan `per_page`, dengan respons `items`, `page` dan `total`. Laporan menerima `from` dan `to` dalam format YYYY-MM-DD serta `format=json|pdf|xlsx`. Kesalahan API memakai `error.code` dan `error.message`. Periksa sesi pada 401, hak atau CSRF pada 403, muat ulang status pada 409 dan perbaiki input pada 422.

## Rute dengan respons sukses

Tiga tambahan integrasi ialah ringkasan mahasiswa, ringkasan dosen dan daftar rekan petugas. Sisanya berasal dari backend asli.

- `DELETE /api/v1/session`
- `GET /api/v1/admin/agents`
- `GET /api/v1/admin/categories`
- `GET /api/v1/admin/knowledge-base`
- `GET /api/v1/admin/logs`
- `GET /api/v1/admin/operational-hours`
- `GET /api/v1/admin/queue`
- `GET /api/v1/admin/reports`
- `GET /api/v1/admin/services`
- `GET /api/v1/admin/settings`
- `GET /api/v1/admin/users`
- `GET /api/v1/agents`
- `GET /api/v1/attachments/<int:attachment_id>`
- `GET /api/v1/csrf`
- `GET /api/v1/lecturer/summary`
- `GET /api/v1/me`
- `GET /api/v1/notifications`
- `GET /api/v1/officer/peers`
- `GET /api/v1/officer/tickets`
- `GET /api/v1/services`
- `GET /api/v1/student/summary`
- `GET /api/v1/tickets`
- `GET /api/v1/tickets/<int:ticket_id>`
- `GET /api/v1/tickets/<int:ticket_id>/messages`
- `PATCH /api/v1/admin/agents/<int:ident>`
- `PATCH /api/v1/admin/categories/<int:ident>`
- `PATCH /api/v1/admin/knowledge-base/<int:ident>`
- `PATCH /api/v1/admin/operational-hours/<int:ident>`
- `PATCH /api/v1/admin/services/<int:ident>`
- `PATCH /api/v1/admin/settings`
- `PATCH /api/v1/admin/users/<int:ident>`
- `PATCH /api/v1/me/password`
- `PATCH /api/v1/notifications/<int:notification_id>`
- `PATCH /api/v1/tickets/<int:ticket_id>`
- `POST /api/v1/admin/agents`
- `POST /api/v1/admin/categories`
- `POST /api/v1/admin/knowledge-base`
- `POST /api/v1/admin/operational-hours`
- `POST /api/v1/admin/services`
- `POST /api/v1/admin/simulations`
- `POST /api/v1/admin/users`
- `POST /api/v1/session`
- `POST /api/v1/tickets`
- `POST /api/v1/tickets/<int:ticket_id>/accept`
- `POST /api/v1/tickets/<int:ticket_id>/attachments`
- `POST /api/v1/tickets/<int:ticket_id>/cancel`
- `POST /api/v1/tickets/<int:ticket_id>/complete`
- `POST /api/v1/tickets/<int:ticket_id>/escalate`
- `POST /api/v1/tickets/<int:ticket_id>/messages`
- `POST /api/v1/tickets/<int:ticket_id>/priority`
- `POST /api/v1/tickets/<int:ticket_id>/reopen`
- `POST /api/v1/tickets/<int:ticket_id>/resolve`
- `POST /api/v1/tickets/<int:ticket_id>/transfer`
- `PUT /api/v1/tickets/<int:ticket_id>/rating`
