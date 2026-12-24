# API tiket QDEMIC Anggota 3

Paket ini menggunakan Blueprint tickets, database SQLite, autentikasi dan CSRF dari app factory yang sama. Mulai dari [instalasi](../core/README.md) dan [login](../core/HTTP.md). Detail konfigurasi adapter dan siklus penjadwal tersedia di [panduan integrasi](../core/INTEGRASI.md).

## Rute untuk frontend

Gunakan awalan /api/v1 tepat sekali. Semua operasi tulis memakai cookie sesi dan X-CSRF-Token. Seluruh aksi yang mengubah status atau prioritas dan setiap edit wajib menyertakan version terakhir. Baca ulang detail setelah konflik 409. Waktu dikirim dalam ISO 8601 dengan zona Asia/Jakarta. Daftar memakai page mulai 1 dan per_page bawaan 50, maksimal 100.

| Metode & Rute | Peran | Status Sukses | Ringkasan |
|---|---|---|---|
| `POST /tickets` | `STUDENT`, `LECTURER` | `201` | Ajukan tiket (JSON atau `multipart/form-data` dengan field `payload` + `file`) |
| `GET /tickets?scope=active\|history\|all&page=1` | `STUDENT`, `LECTURER` | `200` | Daftar tiket milik sendiri (`{"items": [], "page": 1, "total": 0}`) |
| `GET /tickets/{id}` | Pemilik, petugas aktif, `ADMIN` | `200` | Detail tiket + `attachments`, `rating`, `status_history`, `allowed_actions` |
| `PATCH /tickets/{id}` | Pemilik (`WAITING`) | `200` | Edit `description` dan/atau `form_data` (`service_id` tidak bisa diubah), nomor & prioritas tetap, kembali ke belakang antrean |
| `POST /tickets/{id}/attachments` | Pemilik (`WAITING`) | `201` | Unggah lampiran multipart (`version`, `file`); dihitung sebagai edit |
| `GET /attachments/{id}` | Pemilik, petugas aktif (`ADMIN` mati bawaan) | `200` | Unduhan privat dengan `X-Content-Type-Options: nosniff` |
| `POST /tickets/{id}/cancel` | Pemilik (`WAITING`) | `200` | Batalkan tiket, hapus dari `queues` |
| `POST /tickets/{id}/resolve` | Pemilik (`AI_RESPONDED`) | `200` | Tombol **Masalah selesai**, ubah ke `COMPLETED` (baru membebaskan kuota) |
| `POST /tickets/{id}/escalate` | Pemilik (`AI_RESPONDED`) | `200` | Tombol **Minta bantuan petugas**, ubah ke `ESCALATED` |
| `POST /tickets/{id}/accept` | Petugas yang ditunjuk (`ESCALATED`) | `200` | Terima penawaran menjadi `HUMAN_PROCESSING` |
| `POST /tickets/{id}/transfer` | Petugas aktif (`HUMAN_PROCESSING`) | `200` | Alihkan ke `officer_id` aktif satu prodi; cabut akses petugas lama |
| `POST /tickets/{id}/complete` | Petugas aktif (`HUMAN_PROCESSING`) | `200` | Tutup dengan `summary` sebagai balasan akhir petugas |
| `POST /tickets/{id}/reopen` | Pemilik (`COMPLETED`) | `200` | Buka kembali ke `ESCALATED` (cek kuota & duplikasi ulang) |
| `POST /tickets/{id}/priority` | `ADMIN` (`WAITING`) | `200` | Ubah `current_priority` manual (`reason` wajib), nomor tetap |
| `GET /tickets/{id}/messages?page=1` | Pemilik, petugas aktif, `ADMIN` | `200` | Riwayat percakapan berpaginasi |
| `POST /tickets/{id}/messages` | Pemilik atau petugas aktif (`HUMAN_PROCESSING`) | `201` | Kirim pesan dua arah (`body`) |
| `PUT /tickets/{id}/rating` | Pemilik (`COMPLETED`) | `200` | Simpan/perbarui satu penilaian (`score` 1–5, `comment` opsional) |
| `GET /notifications?unread_only=true&page=1` | Akun login | `200` | Daftar notifikasi milik sendiri |
| `PATCH /notifications/{id}` | Pemilik notifikasi | `200` | Tandai terbaca dengan `{"read": true}` |
| `GET /officer/tickets?scope=all\|mine\|escalated\|history&page=1` | `OFFICER` | `200` | Tugas sendiri penuh; tiket lain satu prodi berupa ringkasan tanpa isi sensitif |
| `GET /admin/queue` | `ADMIN` | `200` | Snapshot antrean, agen, eskalasi, riwayat aging, dan `ordered_queue` (dari Anggota 4 bila tersedia) |

## Masukan dan hasil

- Pengajuan baru menerima service_id, description dan form_data. Jika disertai file, kirim satu field payload yang memuat objek JSON dan field file dalam multipart/form-data. Jika gagal, berkas yang baru dibuat dibersihkan.
- Edit menerima version serta description atau form_data. Unggah sesudah terbit memakai version dan file multipart. Respons 201 berisi metadata lampiran dan objek ticket dengan versi baru. Keduanya memindahkan tiket ke belakang tingkat saat ini.
- Aksi cancel dan escalate menerima reason opsional. Resolve dan accept hanya memerlukan version. Transfer menerima officer_id dan reason wajib. Complete menerima summary wajib. Reopen menerima reason wajib. Priority menerima current_priority dan reason wajib.
- Pengguna yang boleh membaca tiket mendapat status_history berisi perubahan tiket. Aktivitas pesan dan penilaian tetap tersedia lewat audit admin. Akses chat dan lampiran petugas berakhir saat transfer, penonaktifan, atau penyelesaian.
- Jika adapter Anggota 4 belum menyediakan describe_queue, GET /admin/queue mengembalikan algorithm_available bernilai false serta ordered_queue bernilai null. waiting_tickets adalah data masukan untuk algoritma.

### Contoh JSON

**`POST /api/v1/tickets`** (JSON):
```json
{
  "service_id": 31,
  "description": "Di mana saya bisa melihat jadwal kelas contoh?",
  "form_data": {"semester": "Ganjil"}
}
```

**`201 Created`**:
```json
{
  "ticket_id": 105,
  "ticket_number": "C005",
  "user_id": 17,
  "category_id": 3,
  "service_id": 31,
  "program_code": "TI",
  "description": "Di mana saya bisa melihat jadwal kelas contoh?",
  "form_data": {"semester": "Ganjil"},
  "initial_priority": "LOW",
  "current_priority": "LOW",
  "status": "WAITING",
  "created_at": "2026-12-21T14:00:00+07:00",
  "queue_entered_at": "2026-12-21T14:00:00+07:00",
  "aging_started_at": "2026-12-21T14:00:00+07:00",
  "estimated_wait": null,
  "assigned_agent": null,
  "assigned_officer": null,
  "started_at": null,
  "completed_at": null,
  "cancelled_at": null,
  "version": 1,
  "allowed_actions": ["edit", "cancel"],
  "attachments": []
}
```

**`POST /api/v1/tickets/105/resolve`**:
```json
{"version": 3}
```

**Matriks `allowed_actions`**:
- Pemilik (`STUDENT`/`LECTURER`): `WAITING` → `["edit", "cancel"]`; `AI_RESPONDED` → `["resolve", "escalate"]`; `HUMAN_PROCESSING` → `["message"]`; `COMPLETED` → `["rate", "reopen"]`.
- Petugas yang ditunjuk (`OFFICER`): `ESCALATED` (belum diterima) → `["accept"]`; `HUMAN_PROCESSING` (aktif) → `["message", "transfer", "complete"]`.
- Administrator (`ADMIN`): `WAITING` → `["priority"]`.

---

## Hook dan kontrak integrasi

### `backend/tickets/hooks.py`

Semua fungsi menerima `conn` aktif dari `with write_tx() as conn:`, tidak melakukan `commit()` sendiri, menulis audit serta notifikasi dalam transaksi pemanggil, dan tidak menjadi endpoint publik.

| Fungsi | Kegunaan | Nilai Kembali |
|---|---|---|
| `apply_queue_update(conn, *, ticket_id, version, update)` | Simpan hasil aging/estimasi Anggota 4 (`current_priority`, `queue_entered_at`, `aging_started_at`, `estimated_wait`). Promosi memperbarui `entry_seq`, menaikkan `version`, dan mengirim notifikasi. | `dict` tiket terbaru |
| `claim(conn, *, ticket_id, version, agent_id)` | Kunci tiket `WAITING` menjadi `AI_PROCESSING`, hapus dari `queues`, set agen `BUSY`, buat penugasan terbuka. | `dict` tiket + `assignment_id` |
| `finish_ai(conn, *, assignment_id, result)` | Validasi hasil terstruktur (`kind`: `AI`, `TEMPLATE`, atau `ESCALATE`), cek `kb_id` aktif dan sesuai layanan, simpan maksimal 1 jawaban AI/TEMPLATE, lepas agen (`INACTIVE` bila `enabled=0`). | `dict` tiket terbaru |
| `assign_officer(conn, *, ticket_id, version, officer_id)` | Simpan satu tawaran penugasan aktif (`started_at=NULL`) ke petugas aktif satu prodi; status tetap `ESCALATED`. | `dict` tiket terbaru |
| `release_officer(conn, *, officer_id, actor_id)` | Dipanggil API akun saat penonaktifan petugas, menutup semua penugasan terbuka dan mengembalikan tiket ke `ESCALATED`. | `list[int]` daftar `ticket_id` |

### `backend/tickets/integration.py`

Penjadwal tunggal backend memanggil `run_once` di dalam app context:

```python
from backend.tickets.integration import run_once

result = run_once(
    now=current_jakarta_datetime,
    algorithm=member4_adapter,   # opsional
    responder=member5_adapter,   # opsional
)
```

Urutan eksekusi satu putaran (tanpa loop mandiri):
1. Bila `algorithm.queue_updates` tersedia, muat `snapshot` lalu terapkan pembaruan melalui `hooks.apply_queue_update`. Konflik versi `409` dilewati agar edit pemohon tetap menang.
2. Saat algoritma dan responder tersedia, periksa jam, kapasitas, status, versi dan agen sebelum klaim. Setelah commit, panggil responder di luar transaksi. Tiket wajib petugas, data berisiko yang terdeteksi, atau ketiadaan rujukan langsung dialihkan. Jika hasil salah maupun responder gagal, tutup tugas AI dan eskalasi tiket.
3. Bila `algorithm.choose_officer` tersedia, tawarkan petugas untuk tiket `ESCALATED` yang belum memiliki penugasan terbuka.

**Metode `algorithm` adapter (Anggota 4)**:
- `is_open(now) -> bool`
- `queue_updates(snapshot, now) -> list[{"ticket_id", "version", "update"}]`
- `select_next(snapshot, now) -> {"ticket_id", "version", "agent_id"} | None`
- `choose_officer(snapshot, ticket_id) -> int | None`
- Opsional untuk `GET /admin/queue`: `describe_queue(snapshot, now)`

**Payload tersanitasi ke `responder.answer(payload)` (Anggota 5)**:
```json
{
  "assignment_id": 81,
  "service_id": 31,
  "service_name": "Jadwal kelas contoh",
  "requires_officer": false,
  "question": "Di mana saya bisa melihat jadwal kelas?",
  "safe_form_data": {"semester": "Ganjil"},
  "knowledge_base": [
    {
      "kb_id": 301,
      "title": "Lokasi Jadwal Demo",
      "source_ref": "REF-301",
      "content": "...",
      "answer_template": "Buka menu Kelas Demo, lalu pilih Jadwal.",
      "revision": 1
    }
  ]
}
```
Payload di atas hanya untuk adapter lokal. Pertanyaan disaring terhadap pola email, telepon, angka identitas panjang, nomor tiket, login dan nama akun pemohon. safe_form_data hanya menyertakan pilihan select atau radio yang diizinkan dan tidak ditandai sensitif. Filter berbasis pola memiliki keterbatasan untuk teks bebas. Anggota 5 harus menyaring ulang dan membatasi data sebelum meneruskan ke penyedia. Jangan meneruskan ID internal, identitas atau lampiran.

## Diagram kelas dan modul

```mermaid
classDiagram
    class TicketsBlueprint {
        +create_ticket()
        +list_my_tickets()
        +get_ticket_detail(ticket_id)
        +edit_ticket(ticket_id)
        +upload_ticket_attachment(ticket_id)
        +download_attachment(attachment_id)
        +ticket_action(ticket_id,action)
        +list_messages(ticket_id)
        +post_message(ticket_id)
        +put_rating(ticket_id)
        +list_notifications()
        +mark_notification_read(notification_id)
        +officer_tickets()
        +admin_queue()
    }
    class TicketHelpers {
        +now_jakarta(value)
        +validate_iso_tz(value, field)
        +validate_form_data(schema, data, has_attachments)
        +check_quota_and_duplicate(conn, user_id, service_id)
        +compute_allowed_actions(ticket, assignment, viewer)
        +build_ticket_dict(conn, ticket_id, viewer, include_detail)
        +build_redacted_officer_summary(ticket)
        +stage_upload(file_storage)
        +cleanup_staged_files(staged)
        +resolve_attachment_path(storage_key)
    }
    class TicketHooks {
        +apply_queue_update(conn, ticket_id, version, update)
        +claim(conn, ticket_id, version, agent_id)
        +finish_ai(conn, assignment_id, result)
        +assign_officer(conn, ticket_id, version, officer_id)
        +release_officer(conn, officer_id, actor_id)
    }
    class TicketIntegration {
        +load_snapshot(conn)
        +build_ai_payload(conn, ticket_id, assignment_id)
        +run_once(now, algorithm, responder)
    }
    class CoreContracts {
        <<module>>
        +get_db()
        +write_tx()
        +next_counter(conn, key)
        +require_roles(*roles)
        +log_event(conn, actor_id, ticket_id, action, changes)
        +ApiError
    }

    TicketsBlueprint --> TicketHelpers
    TicketsBlueprint --> TicketIntegration
    TicketsBlueprint --> CoreContracts
    TicketIntegration --> TicketHooks
    TicketIntegration --> TicketHelpers
    TicketIntegration --> CoreContracts
    TicketHooks --> TicketHelpers
    TicketHooks --> CoreContracts
```

---

## Kode galat HTTP

| HTTP | Kode | Penyebab Umum | Tindakan Client |
|---|---|---|---|
| `401` | `AUTH_REQUIRED` | Belum login atau akun nonaktif | Arahkan ke halaman masuk |
| `403` | `FORBIDDEN` | Peran tidak sesuai, bukan pemilik/petugas aktif, atau admin mencoba unduh lampiran | Tolak aksi tanpa membocorkan isi |
| `404` | `NOT_FOUND` | Tiket, lampiran, notifikasi, atau aksi tidak ditemukan | Tampilkan status tidak ditemukan |
| `409` | `QUOTA_FULL` | Sudah memiliki 3 tiket aktif | Arahkan ke daftar tiket aktif |
| `409` | `DUPLICATE_SERVICE` | Masih ada tiket aktif untuk `service_id` yang sama | Arahkan ke tiket sejenis milik pemohon |
| `409` | `STALE_VERSION` | Versi tiket berubah karena proses lain | Muat ulang detail sebelum ulangi aksi |
| `409` | `INVALID_STATE` | Transisi status tidak sesuai atau jawaban AI sudah pernah disimpan | Muat ulang detail dan perbarui tombol |
| `409` | `ALREADY_ASSIGNED` | Tiket atau agen AI sudah diklaim | Muat ulang snapshot/detail |
| `422` | `VALIDATION_ERROR` | Field wajib kosong, `form_schema` tidak valid, `kb_id` salah/nonaktif, jenis/ukuran/magic-bytes lampiran ditolak | Tandai field yang salah |
| `503` | `SERVICE_UNAVAILABLE` | `UPLOAD_FOLDER` belum dikonfigurasi | Periksa konfigurasi server |

---

## Uji modul

Jalankan dari akar QDEMIC dengan interpreter lingkungan virtual.

~~~text
python -m pytest -q tests/backend_tickets
python -m pytest -q -ra -W error tests/backend_core tests/backend_tickets
~~~

Fixture memakai factory produksi, seed demo dengan kata sandi acak dan login melalui endpoint sesi. Setiap tes memiliki database sementara. Paket ini tidak memasang modul pengganti untuk backend.core.
