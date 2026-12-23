"""Percakapan, penilaian setelah selesai, dan notifikasi pribadi."""

from __future__ import annotations

from typing import Any

from flask import g, jsonify, request

from backend.core.audit import log_event
from backend.core.auth import require_roles
from backend.core.db import get_db, write_tx
from backend.core.errors import ApiError
from backend.tickets.support.access import can_access_ticket_detail
from backend.tickets.support.records import (
    create_notification,
    get_open_assignment,
    get_ticket_or_404,
)
from backend.tickets.support.responses import serialize_message
from backend.tickets.support.validation import (
    get_json_body,
    get_page_param,
    now_jakarta,
    optional_str,
    require_int,
    require_non_empty_str,
)


@require_roles()
def list_messages(ticket_id: int):
    db = get_db()
    ticket = get_ticket_or_404(db, ticket_id)
    open_assignment = get_open_assignment(db, ticket_id)
    if not can_access_ticket_detail(ticket, open_assignment, g.user):
        raise ApiError(403, "FORBIDDEN", "Anda tidak memiliki akses ke percakapan tiket ini.")

    page, page_size, offset = get_page_param()
    total = db.execute(
        "SELECT COUNT(*) AS cnt FROM messages WHERE ticket_id = ?",
        (ticket_id,),
    ).fetchone()["cnt"]
    rows = db.execute(
        """
        SELECT message_id, ticket_id, sender_id, assignment_id, kb_id, source, body, created_at
        FROM messages
        WHERE ticket_id = ?
        ORDER BY created_at ASC, message_id ASC
        LIMIT ? OFFSET ?
        """,
        (ticket_id, page_size, offset),
    ).fetchall()
    return (
        jsonify({"items": [serialize_message(r) for r in rows], "page": page, "total": total}),
        200,
    )


@require_roles("STUDENT", "LECTURER", "OFFICER")
def post_message(ticket_id: int):
    payload = get_json_body()
    body = require_non_empty_str(payload.get("body"), "body", max_length=10000)

    with write_tx() as conn:
        ticket = get_ticket_or_404(conn, ticket_id)
        open_assignment = get_open_assignment(conn, ticket_id)
        role = g.user["role_code"]
        user_id = g.user["user_id"]

        if role in ("STUDENT", "LECTURER"):
            if ticket["user_id"] != user_id:
                raise ApiError(403, "FORBIDDEN", "Hanya pemilik tiket yang dapat mengirim pesan.")
            notify_user_id = open_assignment["officer_id"] if open_assignment else None
            assignment_id = None
        else:
            if open_assignment is None or open_assignment["officer_id"] != user_id:
                raise ApiError(403, "FORBIDDEN", "Anda bukan petugas penanggung jawab tiket ini.")
            notify_user_id = ticket["user_id"]
            assignment_id = open_assignment["assignment_id"]

        if ticket["status"] != "HUMAN_PROCESSING":
            raise ApiError(
                409,
                "INVALID_STATE",
                "Pesan hanya dapat dikirim saat tiket berstatus HUMAN_PROCESSING.",
            )
        source = "OFFICER" if role == "OFFICER" else "USER"
        now_iso = now_jakarta()
        insert_cursor = conn.execute(
            """
            INSERT INTO messages (ticket_id, sender_id, assignment_id, kb_id, source, body, created_at)
            VALUES (?, ?, ?, NULL, ?, ?, ?)
            """,
            (ticket_id, user_id, assignment_id, source, body, now_iso),
        )
        message_id = int(insert_cursor.lastrowid)
        message_row = conn.execute(
            """
            SELECT message_id, ticket_id, sender_id, assignment_id, kb_id, source, body, created_at
            FROM messages
            WHERE message_id = ?
            """,
            (message_id,),
        ).fetchone()

        if notify_user_id is not None:
            create_notification(
                conn,
                user_id=notify_user_id,
                ticket_id=ticket_id,
                event_type="MESSAGE_RECEIVED",
                created_at=now_iso,
            )
        log_event(
            conn,
            actor_id=user_id,
            ticket_id=ticket_id,
            action="MESSAGE_SENT",
            changes={"message_id": message_id, "source": source},
        )

    return jsonify(serialize_message(message_row)), 201


@require_roles("STUDENT", "LECTURER")
def put_rating(ticket_id: int):
    payload = get_json_body()
    score = require_int(payload.get("score"), "score", min_value=1, max_value=5)
    comment = optional_str(payload.get("comment"), "comment", max_length=1000)

    with write_tx() as conn:
        ticket = get_ticket_or_404(conn, ticket_id)
        if ticket["user_id"] != g.user["user_id"]:
            raise ApiError(403, "FORBIDDEN", "Hanya pemilik tiket yang dapat memberi penilaian.")
        if ticket["status"] != "COMPLETED":
            raise ApiError(
                409, "INVALID_STATE", "Penilaian hanya dapat diberikan saat tiket COMPLETED."
            )

        now_iso = now_jakarta()
        existing = conn.execute(
            "SELECT ticket_id FROM ratings WHERE ticket_id = ?",
            (ticket_id,),
        ).fetchone()
        if existing is None:
            conn.execute(
                """
                INSERT INTO ratings (ticket_id, user_id, score, comment, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (ticket_id, g.user["user_id"], score, comment, now_iso),
            )
            action = "RATING_CREATED"
        else:
            conn.execute(
                """
                UPDATE ratings
                SET user_id = ?, score = ?, comment = ?, updated_at = ?
                WHERE ticket_id = ?
                """,
                (g.user["user_id"], score, comment, now_iso, ticket_id),
            )
            action = "RATING_UPDATED"

        log_event(
            conn,
            actor_id=g.user["user_id"],
            ticket_id=ticket_id,
            action=action,
            changes={"score": score},
        )
        rating_row = conn.execute(
            "SELECT ticket_id, user_id, score, comment, updated_at FROM ratings WHERE ticket_id = ?",
            (ticket_id,),
        ).fetchone()

    return jsonify(dict(rating_row)), 200


@require_roles()
def list_notifications():
    unread_only = (request.args.get("unread_only") or "").strip().lower() in ("1", "true", "yes")
    page, page_size, offset = get_page_param()

    db = get_db()
    where = "WHERE user_id = ?"
    params: list[Any] = [g.user["user_id"]]
    if unread_only:
        where += " AND read_at IS NULL"

    total = db.execute(f"SELECT COUNT(*) AS cnt FROM notifications {where}", params).fetchone()[
        "cnt"
    ]
    rows = db.execute(
        f"""
        SELECT notification_id, user_id, ticket_id, event_type, created_at, read_at
        FROM notifications
        {where}
        ORDER BY created_at DESC, notification_id DESC
        LIMIT ? OFFSET ?
        """,
        [*params, page_size, offset],
    ).fetchall()
    return jsonify({"items": [dict(r) for r in rows], "page": page, "total": total}), 200


@require_roles()
def mark_notification_read(notification_id: int):
    payload = get_json_body()
    if payload.get("read") is not True:
        raise ApiError(422, "VALIDATION_ERROR", "Kolom read harus bernilai true.")

    with write_tx() as conn:
        row = conn.execute(
            """
            SELECT notification_id, user_id, ticket_id, event_type, created_at, read_at
            FROM notifications
            WHERE notification_id = ?
            """,
            (notification_id,),
        ).fetchone()
        if row is None:
            raise ApiError(404, "NOT_FOUND", "Notifikasi tidak ditemukan.")
        if row["user_id"] != g.user["user_id"]:
            raise ApiError(403, "FORBIDDEN", "Tidak dapat mengubah notifikasi pengguna lain.")
        if row["read_at"] is None:
            now_iso = now_jakarta()
            conn.execute(
                "UPDATE notifications SET read_at = ? WHERE notification_id = ?",
                (now_iso, notification_id),
            )
            row = conn.execute(
                """
                SELECT notification_id, user_id, ticket_id, event_type, created_at, read_at
                FROM notifications
                WHERE notification_id = ?
                """,
                (notification_id,),
            ).fetchone()

    return jsonify(dict(row)), 200
