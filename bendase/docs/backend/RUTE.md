# Indeks 51 rute API QDEMIC

Cari alamat API dengan **Ctrl+F**, klik nama file, lalu cari nama fungsi di dalamnya. Tabel mengikuti rute Flask yang terdaftar. Metode otomatis HEAD dan OPTIONS tidak dihitung.

[Peta backend](../../backend/README.md) · [Contoh login](core/HTTP.md) · [Contoh tiket](tickets/README.md)

## Akun dan sesi

| Metode | Alamat | File dalam backend | Fungsi |
|---|---|---|---|
| `GET` | `/api/v1/csrf` | [core/auth.py](../../backend/core/auth.py) | `csrf` |
| `GET` | `/api/v1/me` | [core/auth.py](../../backend/core/auth.py) | `me` |
| `PATCH` | `/api/v1/me/password` | [core/auth.py](../../backend/core/auth.py) | `change_password` |
| `DELETE` | `/api/v1/session` | [core/auth.py](../../backend/core/auth.py) | `logout` |
| `POST` | `/api/v1/session` | [core/auth.py](../../backend/core/auth.py) | `login` |

## Katalog dan administrasi

| Metode | Alamat | File dalam backend | Fungsi |
|---|---|---|---|
| `GET` | `/api/v1/admin/agents` | [admin/routes.py](../../backend/admin/routes.py) | `resource_view` |
| `POST` | `/api/v1/admin/agents` | [admin/routes.py](../../backend/admin/routes.py) | `resource_view` |
| `PATCH` | `/api/v1/admin/agents/<int:ident>` | [admin/routes.py](../../backend/admin/routes.py) | `resource_view` |
| `GET` | `/api/v1/admin/categories` | [admin/routes.py](../../backend/admin/routes.py) | `resource_view` |
| `POST` | `/api/v1/admin/categories` | [admin/routes.py](../../backend/admin/routes.py) | `resource_view` |
| `PATCH` | `/api/v1/admin/categories/<int:ident>` | [admin/routes.py](../../backend/admin/routes.py) | `resource_view` |
| `GET` | `/api/v1/admin/knowledge-base` | [admin/routes.py](../../backend/admin/routes.py) | `resource_view` |
| `POST` | `/api/v1/admin/knowledge-base` | [admin/routes.py](../../backend/admin/routes.py) | `resource_view` |
| `PATCH` | `/api/v1/admin/knowledge-base/<int:ident>` | [admin/routes.py](../../backend/admin/routes.py) | `resource_view` |
| `GET` | `/api/v1/admin/logs` | [admin/routes.py](../../backend/admin/routes.py) | `logs` |
| `GET` | `/api/v1/admin/operational-hours` | [admin/routes.py](../../backend/admin/routes.py) | `resource_view` |
| `POST` | `/api/v1/admin/operational-hours` | [admin/routes.py](../../backend/admin/routes.py) | `resource_view` |
| `PATCH` | `/api/v1/admin/operational-hours/<int:ident>` | [admin/routes.py](../../backend/admin/routes.py) | `resource_view` |
| `GET` | `/api/v1/admin/reports` | [admin/reports.py](../../backend/admin/reports.py) | `report` |
| `GET` | `/api/v1/admin/services` | [admin/routes.py](../../backend/admin/routes.py) | `resource_view` |
| `POST` | `/api/v1/admin/services` | [admin/routes.py](../../backend/admin/routes.py) | `resource_view` |
| `PATCH` | `/api/v1/admin/services/<int:ident>` | [admin/routes.py](../../backend/admin/routes.py) | `resource_view` |
| `GET` | `/api/v1/admin/settings` | [admin/routes.py](../../backend/admin/routes.py) | `settings` |
| `PATCH` | `/api/v1/admin/settings` | [admin/routes.py](../../backend/admin/routes.py) | `settings` |
| `POST` | `/api/v1/admin/simulations` | [admin/routes.py](../../backend/admin/routes.py) | `simulations` |
| `GET` | `/api/v1/admin/users` | [admin/routes.py](../../backend/admin/routes.py) | `resource_view` |
| `POST` | `/api/v1/admin/users` | [admin/routes.py](../../backend/admin/routes.py) | `resource_view` |
| `PATCH` | `/api/v1/admin/users/<int:ident>` | [admin/routes.py](../../backend/admin/routes.py) | `resource_view` |
| `GET` | `/api/v1/agents` | [admin/routes.py](../../backend/admin/routes.py) | `agents` |
| `GET` | `/api/v1/services` | [admin/routes.py](../../backend/admin/routes.py) | `services` |

## Tiket, antrean dan notifikasi

| Metode | Alamat | File dalam backend | Fungsi |
|---|---|---|---|
| `GET` | `/api/v1/admin/queue` | [tickets/http/queue.py](../../backend/tickets/http/queue.py) | `admin_queue` |
| `GET` | `/api/v1/attachments/<int:attachment_id>` | [tickets/http/attachments.py](../../backend/tickets/http/attachments.py) | `download_attachment` |
| `GET` | `/api/v1/notifications` | [tickets/http/communication.py](../../backend/tickets/http/communication.py) | `list_notifications` |
| `PATCH` | `/api/v1/notifications/<int:notification_id>` | [tickets/http/communication.py](../../backend/tickets/http/communication.py) | `mark_notification_read` |
| `GET` | `/api/v1/officer/tickets` | [tickets/http/queue.py](../../backend/tickets/http/queue.py) | `officer_tickets` |
| `GET` | `/api/v1/tickets` | [tickets/http/submissions.py](../../backend/tickets/http/submissions.py) | `list_my_tickets` |
| `POST` | `/api/v1/tickets` | [tickets/http/submissions.py](../../backend/tickets/http/submissions.py) | `create_ticket` |
| `GET` | `/api/v1/tickets/<int:ticket_id>` | [tickets/http/submissions.py](../../backend/tickets/http/submissions.py) | `get_ticket_detail` |
| `PATCH` | `/api/v1/tickets/<int:ticket_id>` | [tickets/http/submissions.py](../../backend/tickets/http/submissions.py) | `edit_ticket` |
| `POST` | `/api/v1/tickets/<int:ticket_id>/accept` | [tickets/http/officer.py](../../backend/tickets/http/officer.py) | `accept` |
| `POST` | `/api/v1/tickets/<int:ticket_id>/attachments` | [tickets/http/attachments.py](../../backend/tickets/http/attachments.py) | `upload_ticket_attachment` |
| `POST` | `/api/v1/tickets/<int:ticket_id>/cancel` | [tickets/http/applicant.py](../../backend/tickets/http/applicant.py) | `cancel` |
| `POST` | `/api/v1/tickets/<int:ticket_id>/complete` | [tickets/http/officer.py](../../backend/tickets/http/officer.py) | `complete` |
| `POST` | `/api/v1/tickets/<int:ticket_id>/escalate` | [tickets/http/applicant.py](../../backend/tickets/http/applicant.py) | `escalate` |
| `GET` | `/api/v1/tickets/<int:ticket_id>/messages` | [tickets/http/communication.py](../../backend/tickets/http/communication.py) | `list_messages` |
| `POST` | `/api/v1/tickets/<int:ticket_id>/messages` | [tickets/http/communication.py](../../backend/tickets/http/communication.py) | `post_message` |
| `POST` | `/api/v1/tickets/<int:ticket_id>/priority` | [tickets/http/queue.py](../../backend/tickets/http/queue.py) | `priority` |
| `PUT` | `/api/v1/tickets/<int:ticket_id>/rating` | [tickets/http/communication.py](../../backend/tickets/http/communication.py) | `put_rating` |
| `POST` | `/api/v1/tickets/<int:ticket_id>/reopen` | [tickets/http/applicant.py](../../backend/tickets/http/applicant.py) | `reopen` |
| `POST` | `/api/v1/tickets/<int:ticket_id>/resolve` | [tickets/http/applicant.py](../../backend/tickets/http/applicant.py) | `resolve` |
| `POST` | `/api/v1/tickets/<int:ticket_id>/transfer` | [tickets/http/officer.py](../../backend/tickets/http/officer.py) | `transfer` |
