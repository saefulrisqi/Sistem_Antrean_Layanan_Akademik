"""Peta rute tiket. Semua alamat di bawah memakai awalan /api/v1."""

from __future__ import annotations

from flask import jsonify

from backend.core.auth import require_roles
from backend.core.db import write_tx
from backend.tickets.http.applicant import cancel, escalate, reopen, resolve
from backend.tickets.http.attachments import (
    download_attachment,
    upload_ticket_attachment,
)
from backend.tickets.http.communication import (
    list_messages,
    list_notifications,
    mark_notification_read,
    post_message,
    put_rating,
)
from backend.tickets.http.officer import accept, complete, transfer
from backend.tickets.http.queue import admin_queue, officer_tickets, priority
from backend.tickets.http.submissions import (
    create_ticket,
    edit_ticket,
    get_ticket_detail,
    list_my_tickets,
)
from backend.tickets.support.validation import get_json_body

from . import bp

# Pengajuan dan riwayat pemohon
bp.add_url_rule("/tickets", view_func=create_ticket, methods=["POST"])
bp.add_url_rule("/tickets", view_func=list_my_tickets, methods=["GET"])
bp.add_url_rule("/tickets/<int:ticket_id>", view_func=get_ticket_detail, methods=["GET"])
bp.add_url_rule("/tickets/<int:ticket_id>", view_func=edit_ticket, methods=["PATCH"])

# Lampiran privat
bp.add_url_rule(
    "/tickets/<int:ticket_id>/attachments", view_func=upload_ticket_attachment, methods=["POST"]
)
bp.add_url_rule("/attachments/<int:attachment_id>", view_func=download_attachment, methods=["GET"])

# Pemantauan layanan
bp.add_url_rule("/officer/tickets", view_func=officer_tickets, methods=["GET"])
bp.add_url_rule("/admin/queue", view_func=admin_queue, methods=["GET"])

# Pesan, penilaian dan notifikasi
bp.add_url_rule("/tickets/<int:ticket_id>/messages", view_func=list_messages, methods=["GET"])
bp.add_url_rule("/tickets/<int:ticket_id>/messages", view_func=post_message, methods=["POST"])
bp.add_url_rule("/tickets/<int:ticket_id>/rating", view_func=put_rating, methods=["PUT"])
bp.add_url_rule("/notifications", view_func=list_notifications, methods=["GET"])
bp.add_url_rule(
    "/notifications/<int:notification_id>", view_func=mark_notification_read, methods=["PATCH"]
)


@require_roles()
def ticket_action(ticket_id: int, action: str):
    """Jalankan perubahan status, pencatatan dan notifikasi dalam satu transaksi."""
    handler = TICKET_ACTIONS[action]
    payload = get_json_body()
    with write_tx() as conn:
        result = handler(conn, ticket_id, payload)
    return jsonify(result), 200


# Hanya delapan aksi berikut yang dapat dipanggil melalui HTTP.
TICKET_ACTIONS = {
    "cancel": cancel,
    "resolve": resolve,
    "escalate": escalate,
    "accept": accept,
    "transfer": transfer,
    "complete": complete,
    "reopen": reopen,
    "priority": priority,
}
for name in TICKET_ACTIONS:
    bp.add_url_rule(
        f"/tickets/<int:ticket_id>/{name}",
        endpoint=f"action_{name}",
        defaults={"action": name},
        view_func=ticket_action,
        methods=["POST"],
    )
