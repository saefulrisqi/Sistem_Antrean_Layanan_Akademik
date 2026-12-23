# Desain database dan modul inti

## ERD skema versi 2

Diagram berikut diambil dari metadata SQLite hasil [migrasi awal](../../../database/001_initial.sql). [Migrasi integrasi](../../../database/002_integration.sql) menambahkan trigger untuk transisi status, prioritas, penonaktifan petugas, asal pesan dan kepemilikan lampiran. Jumlah tabel dan kolom tetap. Setiap tabel memiliki satu definisi lengkap. Tabel yang muncul lagi sebagai ujung relasi mengacu ke tabel yang sama. Seluruh 16 tabel memakai STRICT. TEXT menyimpan waktu ISO 8601 berzona, tanggal khusus, jam lokal dan JSON. INTEGER menyimpan ID, hitungan dan boolean 0/1. Kolom dengan keterangan nullable dapat diisi NULL.

### Akun dan katalog

```mermaid
erDiagram
    roles {
        text role_code PK
        text label
    }
    users {
        integer user_id PK
        text role_code FK
        text login_id UK
        text display_name
        text password_hash
        text program_code
        integer is_active
    }
    roles ||--o{ users : "role_code"
    categories {
        integer category_id PK
        text name UK
        integer is_active
    }
    services {
        integer service_id PK
        integer category_id FK
        text role_code FK
        text name
        text default_priority
        integer spm_minutes
        text difficulty
        text success_criteria
        text form_schema
        integer requires_officer
        integer is_active
    }
    roles ||--o{ services : "role_code"
    categories ||--o{ services : "category_id"
    knowledge_base {
        integer kb_id PK
        integer service_id FK
        text title
        text source_ref
        text content
        text answer_template "nullable"
        integer revision
        integer is_active
    }
    services ||--o{ knowledge_base : "service_id"
    tickets {
        integer ticket_id PK
        text ticket_number UK
        integer user_id FK
        integer service_id FK
        text program_code
        text description
        text form_data
        text initial_priority
        text current_priority
        text status
        integer version
        text created_at
        text started_at "nullable"
        text completed_at "nullable"
        text cancelled_at "nullable"
    }
    services ||--o{ tickets : "service_id"
    users ||--o{ tickets : "user_id"
```

### Antrean dan pengaturan

```mermaid
erDiagram
    queues {
        integer ticket_id PK, FK
        text queue_entered_at
        text aging_started_at
        integer entry_seq UK
        integer estimated_wait "nullable"
    }
    tickets ||--o| queues : "ticket_id"
    assignments {
        integer assignment_id PK
        integer ticket_id FK
        integer agent_id FK "nullable"
        integer officer_id FK "nullable"
        text assigned_at
        text started_at "nullable"
        text ended_at "nullable"
        text outcome "nullable"
        text reason "nullable"
    }
    users |o--o{ assignments : "officer_id"
    ai_agents |o--o{ assignments : "agent_id"
    tickets ||--o{ assignments : "ticket_id"
    ai_agents {
        integer agent_id PK
        text code UK
        text home_priority
        text status
        integer enabled
    }
    operational_hours {
        integer schedule_id PK
        integer weekday "nullable"
        text specific_date "nullable"
        text opens_at "nullable"
        text closes_at "nullable"
        integer is_closed
        integer updated_by FK
    }
    users ||--o{ operational_hours : "updated_by"
    settings {
        text setting_key PK
        text setting_value
        integer updated_by FK
        text updated_at
    }
    users ||--o{ settings : "updated_by"
```

### Percakapan dan jejak layanan

```mermaid
erDiagram
    messages {
        integer message_id PK
        integer ticket_id FK
        integer sender_id FK "nullable"
        integer assignment_id FK "nullable"
        integer kb_id FK "nullable"
        text source
        text body
        text created_at
    }
    assignments |o--o{ messages : "assignment_id"
    knowledge_base |o--o{ messages : "kb_id"
    users |o--o{ messages : "sender_id"
    tickets ||--o{ messages : "ticket_id"
    attachments {
        integer attachment_id PK
        integer ticket_id FK
        integer uploaded_by FK
        text storage_key UK
        text mime_type
        integer size_bytes
        text created_at
    }
    users ||--o{ attachments : "uploaded_by"
    tickets ||--o{ attachments : "ticket_id"
    notifications {
        integer notification_id PK
        integer user_id FK
        integer ticket_id FK
        text event_type
        text created_at
        text read_at "nullable"
    }
    tickets ||--o{ notifications : "ticket_id"
    users ||--o{ notifications : "user_id"
    ratings {
        integer ticket_id PK, FK
        integer user_id FK
        integer score
        text comment "nullable"
        text updated_at
    }
    tickets ||--o| ratings : "ticket_id"
    users ||--o{ ratings : "user_id"
    activity_logs {
        integer log_id PK
        integer actor_id FK "nullable"
        integer ticket_id FK "nullable"
        text action
        text changes
        text created_at
    }
    tickets |o--o{ activity_logs : "ticket_id"
    users |o--o{ activity_logs : "actor_id"
```


## Aturan yang melibatkan beberapa kolom

- Nomor tiket permanen mengikuti awalan prioritas awal. Indeks unik bersyarat membatasi satu tiket aktif per kombinasi pemohon dan layanan. Trigger kuota mencakup pembuatan serta pembukaan kembali. Setiap perubahan status atau prioritas menaikkan versi satu langkah. Pemanggil memeriksa versi klien dan menulis riwayat dalam transaksi yang sama.
- `queues.ticket_id` hanya menerima tiket WAITING saat penyisipan. Modul tiket membuat atau membuang baris antrean secara atomik. `entry_seq` dan waktu masuk menentukan urutan.
- Setiap tugas memiliki tepat satu pelaksana. Dua indeks parsial membatasi tugas terbuka per tiket serta per agen AI. Beberapa tiket boleh ditangani petugas yang sama. Agen nonaktif yang masih sibuk menuntaskan tugasnya.
- Versi sumber unik pada `service_id, source_ref, revision`. Jawaban AI atau TEMPLATE muncul paling banyak sekali per tiket dan terikat pada rujukan aktif dari layanan yang sama. FK gabungan mencegah penugasan lintas tiket dan penilaian oleh akun lain.
- Jadwal memilih satu antara weekday dan specific_date. Hari tutup tidak memakai jam. Interval bertumpuk ditolak saat pembuatan dan pembaruan. Penulis settings serta operational_hours harus ADMIN.
- Indeks mendukung pencarian tiket per pemohon/status/layanan, antrean per status/prioritas, waktu aging, penugasan petugas, notifikasi, riwayat pesan dan log. Nilai internal `counter:*` dipisahkan dari daftar kunci API.

## Diagram kelas dan modul

Diagram ini menampilkan kelas Python serta modul fungsi yang diberi penanda module. Blueprint tickets terpasang dalam paket final. Lihat [diagram modul tiket](../tickets/README.md). Flask menyediakan objek aplikasi dan Blueprint.

```mermaid
classDiagram
    class Backend {
        <<module>>
        +create_app(config)
    }
    class Sessions {
        +dict records
        +rotate(user_id)
        +revoke(user_id)
        +user_id()
    }
    class Auth {
        <<module>>
        +csrf_check()
        +require_roles(roles)
        +login()
        +logout()
        +me()
        +change_password()
    }
    class DB {
        <<module>>
        +get_db()
        +write_tx()
        +migrate()
        +next_counter(conn, key)
        +save_setting(conn, key, value, actor)
    }
    class ApiError {
        +int status
        +str code
        +str message
    }
    class Audit {
        <<module>>
        +log_event(conn, actor_id, ticket_id, action, changes)
    }
    class Admin {
        <<module>>
        +resource_view(resource, ident)
        +settings()
        +logs()
        +simulations()
    }
    class Resources {
        <<module>>
        +edit_resource(conn, resource, payload, ident)
    }
    class Reports {
        <<module>>
        +statistics()
        +report()
    }
    class Integration {
        <<module>>
        +run_once(app, now)
        +release(conn, officer_id, actor_id)
        +reassign(ids)
    }
    class Tickets {
        <<module>>
    }
    Backend *-- Sessions
    Backend --> Auth
    Backend --> Admin
    Backend --> DB
    Backend ..> Tickets
    Auth --> Sessions
    Auth --> DB
    Auth --> ApiError
    Auth --> Audit
    Admin --> Auth
    Admin --> Resources
    Admin --> Reports
    Admin --> Audit
    Admin --> Integration
    Resources --> Integration
    Reports --> DB
    Integration ..> Tickets
    Integration --> DB
```
