"""Tindakan pemilik tiket. Jawaban AI baru melepas kuota saat pemohon memilih selesai."""

from __future__ import annotations

import sqlite3
from typing import Any

from flask import g

from backend.core.audit import log_event
from backend.core.errors import ApiError
from backend.tickets.support.records import (
    check_quota_and_duplicate,
    check_version,
    create_notification,
    get_ticket_or_404,
)
from backend.tickets.support.responses import build_ticket_dict
from backend.tickets.support.validation import (
    now_jakarta,
    optional_str,
    require_non_empty_str,
)


def cancel(conn: sqlite3.Connection, ticket_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    if g.user["role_code"] not in ("STUDENT", "LECTURER"):
        raise ApiError(403, "FORBIDDEN", "Hanya pemilik yang dapat membatalkan tiket.")
    ticket = get_ticket_or_404(conn, ticket_id)
    if ticket["user_id"] != g.user["user_id"]:
        raise ApiError(403, "FORBIDDEN", "Hanya pemilik yang dapat membatalkan tiket.")
    version = check_version(ticket, payload)
    if ticket["status"] != "WAITING":
        raise ApiError(409, "INVALID_STATE", "Tiket hanya dapat dibatalkan saat WAITING.")
    reason = optional_str(payload.get("reason"), "reason", max_length=500)
    now_iso = now_jakarta()

    cursor = conn.execute(
        """
        UPDATE tickets
        SET status = 'CANCELLED', cancelled_at = ?, version = version + 1
        WHERE ticket_id = ? AND version = ? AND status = 'WAITING'
        """,
        (now_iso, ticket_id, version),
    )
    if cursor.rowcount != 1:
        raise ApiError(409, "STALE_VERSION", "Versi tiket sudah berubah.")
    conn.execute("DELETE FROM queues WHERE ticket_id = ?", (ticket_id,))
    return _record_change(
        conn,
        ticket,
        now_iso,
        status="CANCELLED",
        action="TICKET_CANCELLED",
        notification="TICKET_CANCELLED",
        reason=reason,
    )


def resolve(conn: sqlite3.Connection, ticket_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    if g.user["role_code"] not in ("STUDENT", "LECTURER"):
        raise ApiError(403, "FORBIDDEN", "Hanya pemilik yang dapat menyelesaikan dari jawaban AI.")
    ticket = get_ticket_or_404(conn, ticket_id)
    if ticket["user_id"] != g.user["user_id"]:
        raise ApiError(403, "FORBIDDEN", "Hanya pemilik yang dapat menyelesaikan tiket ini.")
    version = check_version(ticket, payload)
    if ticket["status"] != "AI_RESPONDED":
        raise ApiError(409, "INVALID_STATE", "Aksi resolve hanya berlaku pada status AI_RESPONDED.")
    now_iso = now_jakarta()

    cursor = conn.execute(
        """
        UPDATE tickets
        SET status = 'COMPLETED', completed_at = ?, version = version + 1
        WHERE ticket_id = ? AND version = ? AND status = 'AI_RESPONDED'
        """,
        (now_iso, ticket_id, version),
    )
    if cursor.rowcount != 1:
        raise ApiError(409, "STALE_VERSION", "Versi tiket sudah berubah.")
    return _record_change(
        conn,
        ticket,
        now_iso,
        status="COMPLETED",
        action="TICKET_RESOLVED",
        notification="TICKET_COMPLETED",
    )


def escalate(conn: sqlite3.Connection, ticket_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    if g.user["role_code"] not in ("STUDENT", "LECTURER"):
        raise ApiError(403, "FORBIDDEN", "Hanya pemilik yang dapat meminta eskalasi.")
    ticket = get_ticket_or_404(conn, ticket_id)
    if ticket["user_id"] != g.user["user_id"]:
        raise ApiError(403, "FORBIDDEN", "Hanya pemilik yang dapat meminta eskalasi.")
    version = check_version(ticket, payload)
    if ticket["status"] != "AI_RESPONDED":
        raise ApiError(409, "INVALID_STATE", "Eskalasi hanya berlaku pada status AI_RESPONDED.")
    reason = optional_str(payload.get("reason"), "reason", max_length=500)
    now_iso = now_jakarta()

    cursor = conn.execute(
        """
        UPDATE tickets
        SET status = 'ESCALATED', version = version + 1
        WHERE ticket_id = ? AND version = ? AND status = 'AI_RESPONDED'
        """,
        (ticket_id, version),
    )
    if cursor.rowcount != 1:
        raise ApiError(409, "STALE_VERSION", "Versi tiket sudah berubah.")
    return _record_change(
        conn,
        ticket,
        now_iso,
        status="ESCALATED",
        action="TICKET_ESCALATED",
        notification="TICKET_ESCALATED",
        reason=reason,
    )


def reopen(conn: sqlite3.Connection, ticket_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    if g.user["role_code"] not in ("STUDENT", "LECTURER"):
        raise ApiError(403, "FORBIDDEN", "Hanya pemilik tiket yang dapat membuka kembali tiket.")
    ticket = get_ticket_or_404(conn, ticket_id)
    if ticket["user_id"] != g.user["user_id"]:
        raise ApiError(403, "FORBIDDEN", "Hanya pemilik tiket yang dapat membuka kembali tiket.")
    version = check_version(ticket, payload)
    if ticket["status"] != "COMPLETED":
        raise ApiError(409, "INVALID_STATE", "Hanya tiket COMPLETED yang dapat dibuka kembali.")
    reason = require_non_empty_str(payload.get("reason"), "reason", max_length=500)

    check_quota_and_duplicate(
        conn,
        user_id=g.user["user_id"],
        service_id=ticket["service_id"],
        exclude_ticket_id=ticket_id,
    )
    now_iso = now_jakarta()
    cursor = conn.execute(
        """
        UPDATE tickets
        SET status = 'ESCALATED', completed_at = NULL, version = version + 1
        WHERE ticket_id = ? AND version = ? AND status = 'COMPLETED'
        """,
        (ticket_id, version),
    )
    if cursor.rowcount != 1:
        raise ApiError(409, "STALE_VERSION", "Versi tiket sudah berubah.")
    return _record_change(
        conn,
        ticket,
        now_iso,
        status="ESCALATED",
        action="TICKET_REOPENED",
        notification="TICKET_REOPENED",
        reason=reason,
    )


def _record_change(conn, ticket, now_iso, *, status, action, notification, **details):
    """Catat perubahan dan notifikasi sebelum transaksi pemilik tiket berakhir."""
    ticket_id = ticket["ticket_id"]
    create_notification(
        conn,
        user_id=ticket["user_id"],
        ticket_id=ticket_id,
        event_type=notification,
        created_at=now_iso,
    )
    log_event(
        conn,
        actor_id=g.user["user_id"],
        ticket_id=ticket_id,
        action=action,
        changes={
            "from_status": ticket["status"],
            "to_status": status,
            **details,
            "from_version": ticket["version"],
            "to_version": ticket["version"] + 1,
        },
    )
    return build_ticket_dict(conn, ticket_id, viewer=g.user)
