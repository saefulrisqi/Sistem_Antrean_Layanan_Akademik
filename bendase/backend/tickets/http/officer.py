"""Tindakan petugas yang ditunjuk. Transfer sekaligus memindahkan hak akses."""

from __future__ import annotations

import sqlite3
from typing import Any

from flask import g

from backend.core.audit import log_event
from backend.core.errors import ApiError
from backend.tickets.support.records import (
    check_version,
    create_notification,
    get_open_assignment,
    get_ticket_or_404,
)
from backend.tickets.support.responses import build_ticket_dict
from backend.tickets.support.validation import (
    now_jakarta,
    require_int,
    require_non_empty_str,
)


def accept(conn: sqlite3.Connection, ticket_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    if g.user["role_code"] != "OFFICER":
        raise ApiError(403, "FORBIDDEN", "Hanya petugas akademik yang dapat menerima tugas.")
    ticket = get_ticket_or_404(conn, ticket_id)
    open_assignment = get_open_assignment(conn, ticket_id)
    if open_assignment is None or open_assignment["officer_id"] != g.user["user_id"]:
        raise ApiError(403, "FORBIDDEN", "Anda bukan petugas yang ditunjuk untuk tiket ini.")
    version = check_version(ticket, payload)
    if ticket["status"] != "ESCALATED":
        raise ApiError(409, "INVALID_STATE", "Tiket hanya dapat diterima saat status ESCALATED.")
    now_iso = now_jakarta()

    cursor = conn.execute(
        """
        UPDATE tickets
        SET status = 'HUMAN_PROCESSING',
            started_at = COALESCE(started_at, ?),
            version = version + 1
        WHERE ticket_id = ? AND version = ? AND status = 'ESCALATED'
        """,
        (now_iso, ticket_id, version),
    )
    if cursor.rowcount != 1:
        raise ApiError(409, "STALE_VERSION", "Versi tiket sudah berubah.")
    conn.execute(
        "UPDATE assignments SET started_at = ? WHERE assignment_id = ? AND ended_at IS NULL",
        (now_iso, open_assignment["assignment_id"]),
    )
    create_notification(
        conn,
        user_id=ticket["user_id"],
        ticket_id=ticket_id,
        event_type="OFFICER_ACCEPTED",
        created_at=now_iso,
    )
    log_event(
        conn,
        actor_id=g.user["user_id"],
        ticket_id=ticket_id,
        action="OFFICER_ACCEPTED",
        changes={
            "assignment_id": open_assignment["assignment_id"],
            "officer_id": g.user["user_id"],
            "from_status": "ESCALATED",
            "to_status": "HUMAN_PROCESSING",
            "from_version": version,
            "to_version": version + 1,
        },
    )
    return build_ticket_dict(conn, ticket_id, viewer=g.user)


def transfer(conn: sqlite3.Connection, ticket_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    if g.user["role_code"] != "OFFICER":
        raise ApiError(
            403, "FORBIDDEN", "Hanya petugas penanggung jawab yang dapat mengalihkan tiket."
        )
    ticket = get_ticket_or_404(conn, ticket_id)
    open_assignment = get_open_assignment(conn, ticket_id)
    if open_assignment is None or open_assignment["officer_id"] != g.user["user_id"]:
        raise ApiError(403, "FORBIDDEN", "Anda bukan petugas penanggung jawab tiket ini.")
    version = check_version(ticket, payload)
    if ticket["status"] != "HUMAN_PROCESSING":
        raise ApiError(409, "INVALID_STATE", "Transfer hanya berlaku saat HUMAN_PROCESSING.")

    target_officer_id = require_int(payload.get("officer_id"), "officer_id", min_value=1)
    reason = require_non_empty_str(payload.get("reason"), "reason", max_length=500)
    if target_officer_id == g.user["user_id"]:
        raise ApiError(422, "VALIDATION_ERROR", "Tidak dapat mentransfer tiket ke diri sendiri.")

    target = conn.execute(
        "SELECT user_id, role_code, program_code, is_active FROM users WHERE user_id = ?",
        (target_officer_id,),
    ).fetchone()
    if target is None or target["role_code"] != "OFFICER" or not target["is_active"]:
        raise ApiError(422, "VALIDATION_ERROR", "Petugas tujuan tidak ditemukan atau nonaktif.")
    if target["program_code"] != ticket["program_code"]:
        raise ApiError(422, "VALIDATION_ERROR", "Petugas tujuan berada di program studi berbeda.")

    now_iso = now_jakarta()
    conn.execute(
        """
        UPDATE assignments
        SET ended_at = ?, outcome = 'TRANSFERRED', reason = ?
        WHERE assignment_id = ? AND ended_at IS NULL
        """,
        (now_iso, reason, open_assignment["assignment_id"]),
    )
    insert_cursor = conn.execute(
        """
        INSERT INTO assignments (
            ticket_id, agent_id, officer_id, assigned_at, started_at, ended_at, outcome, reason
        ) VALUES (?, NULL, ?, ?, ?, NULL, NULL, NULL)
        """,
        (ticket_id, target_officer_id, now_iso, now_iso),
    )
    new_assignment_id = int(insert_cursor.lastrowid)
    cursor = conn.execute(
        """
        UPDATE tickets
        SET version = version + 1
        WHERE ticket_id = ? AND version = ? AND status = 'HUMAN_PROCESSING'
        """,
        (ticket_id, version),
    )
    if cursor.rowcount != 1:
        raise ApiError(409, "STALE_VERSION", "Versi tiket sudah berubah.")

    create_notification(
        conn,
        user_id=target_officer_id,
        ticket_id=ticket_id,
        event_type="TICKET_TRANSFERRED",
        created_at=now_iso,
    )
    create_notification(
        conn,
        user_id=ticket["user_id"],
        ticket_id=ticket_id,
        event_type="TICKET_TRANSFERRED",
        created_at=now_iso,
    )
    log_event(
        conn,
        actor_id=g.user["user_id"],
        ticket_id=ticket_id,
        action="TICKET_TRANSFERRED",
        changes={
            "from_assignment_id": open_assignment["assignment_id"],
            "to_assignment_id": new_assignment_id,
            "from_officer_id": g.user["user_id"],
            "to_officer_id": target_officer_id,
            "reason": reason,
            "from_version": version,
            "to_version": version + 1,
        },
    )
    return build_ticket_dict(conn, ticket_id, viewer=g.user)


def complete(conn: sqlite3.Connection, ticket_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    if g.user["role_code"] != "OFFICER":
        raise ApiError(
            403, "FORBIDDEN", "Hanya petugas penanggung jawab yang dapat menyelesaikan tiket."
        )
    ticket = get_ticket_or_404(conn, ticket_id)
    open_assignment = get_open_assignment(conn, ticket_id)
    if open_assignment is None or open_assignment["officer_id"] != g.user["user_id"]:
        raise ApiError(403, "FORBIDDEN", "Anda bukan petugas penanggung jawab tiket ini.")
    version = check_version(ticket, payload)
    if ticket["status"] != "HUMAN_PROCESSING":
        raise ApiError(
            409, "INVALID_STATE", "Penyelesaian petugas hanya berlaku saat HUMAN_PROCESSING."
        )

    summary_text = require_non_empty_str(payload.get("summary"), "summary", max_length=10000)
    now_iso = now_jakarta()

    conn.execute(
        """
        INSERT INTO messages (ticket_id, sender_id, assignment_id, kb_id, source, body, created_at)
        VALUES (?, ?, ?, NULL, 'OFFICER', ?, ?)
        """,
        (ticket_id, g.user["user_id"], open_assignment["assignment_id"], summary_text, now_iso),
    )
    conn.execute(
        """
        UPDATE assignments
        SET ended_at = ?, outcome = 'COMPLETED', reason = NULL
        WHERE assignment_id = ? AND ended_at IS NULL
        """,
        (now_iso, open_assignment["assignment_id"]),
    )
    cursor = conn.execute(
        """
        UPDATE tickets
        SET status = 'COMPLETED', completed_at = ?, version = version + 1
        WHERE ticket_id = ? AND version = ? AND status = 'HUMAN_PROCESSING'
        """,
        (now_iso, ticket_id, version),
    )
    if cursor.rowcount != 1:
        raise ApiError(409, "STALE_VERSION", "Versi tiket sudah berubah.")

    create_notification(
        conn,
        user_id=ticket["user_id"],
        ticket_id=ticket_id,
        event_type="TICKET_COMPLETED",
        created_at=now_iso,
    )
    log_event(
        conn,
        actor_id=g.user["user_id"],
        ticket_id=ticket_id,
        action="TICKET_COMPLETED",
        changes={
            "assignment_id": open_assignment["assignment_id"],
            "officer_id": g.user["user_id"],
            "from_status": "HUMAN_PROCESSING",
            "to_status": "COMPLETED",
            "from_version": version,
            "to_version": version + 1,
        },
    )
    return build_ticket_dict(conn, ticket_id, viewer=g.user)
