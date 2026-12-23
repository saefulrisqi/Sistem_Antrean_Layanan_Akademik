"""Tawarkan tiket kepada petugas atau lepas tugas saat akun dinonaktifkan."""

from __future__ import annotations

import sqlite3
from typing import Any

from backend.core.audit import log_event
from backend.core.errors import ApiError
from backend.tickets.support.records import (
    create_notification,
    get_open_assignment,
    require_transaction,
)
from backend.tickets.support.responses import build_ticket_dict
from backend.tickets.support.validation import now_jakarta, require_int


def assign_officer(
    conn: sqlite3.Connection,
    *,
    ticket_id: int,
    version: int,
    officer_id: int,
) -> dict[str, Any]:
    """Simpan satu tawaran penugasan aktif kepada petugas sah; status tetap ESCALATED."""
    require_transaction(conn)
    ticket_id = require_int(ticket_id, "ticket_id", min_value=1)
    version = require_int(version, "version", min_value=1)
    officer_id = require_int(officer_id, "officer_id", min_value=1)

    ticket = conn.execute(
        """
        SELECT ticket_id, user_id, program_code, status, version
        FROM tickets
        WHERE ticket_id = ?
        """,
        (ticket_id,),
    ).fetchone()
    if ticket is None:
        raise ApiError(404, "NOT_FOUND", "Tiket tidak ditemukan.")
    if ticket["version"] != version:
        raise ApiError(409, "STALE_VERSION", "Versi tiket sudah berubah. Muat ulang data.")
    if ticket["status"] != "ESCALATED":
        raise ApiError(409, "INVALID_STATE", "Penugasan petugas hanya untuk tiket ESCALATED.")
    if get_open_assignment(conn, ticket_id) is not None:
        raise ApiError(409, "ALREADY_ASSIGNED", "Tiket sudah memiliki penawaran/penugasan aktif.")

    officer = conn.execute(
        """
        SELECT user_id, role_code, program_code, is_active
        FROM users
        WHERE user_id = ?
        """,
        (officer_id,),
    ).fetchone()
    if officer is None:
        raise ApiError(404, "NOT_FOUND", "Petugas tidak ditemukan.")
    if officer["role_code"] != "OFFICER" or not officer["is_active"]:
        raise ApiError(422, "VALIDATION_ERROR", "Target bukan petugas akademik aktif.")
    if officer["program_code"] != ticket["program_code"]:
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            "Kode program studi petugas tidak sesuai dengan tiket.",
        )

    now_iso = now_jakarta()
    try:
        cursor = conn.execute(
            """
            UPDATE tickets
            SET version = version + 1
            WHERE ticket_id = ? AND version = ? AND status = 'ESCALATED'
            """,
            (ticket_id, version),
        )
        if cursor.rowcount != 1:
            raise ApiError(409, "STALE_VERSION", "Versi tiket sudah berubah.")

        insert_cursor = conn.execute(
            """
            INSERT INTO assignments (
                ticket_id, agent_id, officer_id, assigned_at, started_at, ended_at, outcome, reason
            ) VALUES (?, NULL, ?, ?, NULL, NULL, NULL, NULL)
            """,
            (ticket_id, officer_id, now_iso),
        )
        assignment_id = int(insert_cursor.lastrowid)
    except sqlite3.IntegrityError as exc:
        raise ApiError(409, "ALREADY_ASSIGNED", "Tiket sudah ditugaskan ke pihak lain.") from exc

    create_notification(
        conn,
        user_id=officer_id,
        ticket_id=ticket_id,
        event_type="ASSIGNMENT_OFFERED",
        created_at=now_iso,
    )
    log_event(
        conn,
        actor_id=None,
        ticket_id=ticket_id,
        action="OFFICER_ASSIGNED",
        changes={
            "assignment_id": assignment_id,
            "officer_id": officer_id,
            "status": "ESCALATED",
            "from_version": version,
            "to_version": version + 1,
        },
    )

    return build_ticket_dict(conn, ticket_id)


def release_officer(
    conn: sqlite3.Connection,
    *,
    officer_id: int,
    actor_id: int | None,
) -> list[int]:
    """Tutup seluruh penugasan terbuka petugas nonaktif dan kembalikan tiket ke ESCALATED."""
    require_transaction(conn)
    officer_id = require_int(officer_id, "officer_id", min_value=1)
    if actor_id is not None:
        actor_id = require_int(actor_id, "actor_id", min_value=1)

    officer = conn.execute(
        "SELECT user_id, role_code FROM users WHERE user_id = ?",
        (officer_id,),
    ).fetchone()
    if officer is None:
        raise ApiError(404, "NOT_FOUND", "Petugas tidak ditemukan.")
    if officer["role_code"] != "OFFICER":
        raise ApiError(422, "VALIDATION_ERROR", "Akun bukan berperan OFFICER.")

    open_rows = conn.execute(
        """
        SELECT a.assignment_id, a.ticket_id, t.user_id, t.status, t.version
        FROM assignments a
        JOIN tickets t ON t.ticket_id = a.ticket_id
        WHERE a.officer_id = ? AND a.ended_at IS NULL
        ORDER BY a.assigned_at ASC, a.assignment_id ASC
        """,
        (officer_id,),
    ).fetchall()

    now_iso = now_jakarta()
    released_ticket_ids: list[int] = []

    for row in open_rows:
        ticket_id = row["ticket_id"]
        conn.execute(
            """
            UPDATE assignments
            SET ended_at = ?, outcome = 'OFFICER_DEACTIVATED', reason = 'OFFICER_DEACTIVATED'
            WHERE assignment_id = ? AND ended_at IS NULL
            """,
            (now_iso, row["assignment_id"]),
        )
        cursor = conn.execute(
            """
            UPDATE tickets
            SET status = 'ESCALATED', version = version + 1
            WHERE ticket_id = ? AND version=? AND status IN ('HUMAN_PROCESSING','ESCALATED')
            """,
            (ticket_id, row["version"]),
        )
        if cursor.rowcount != 1:
            raise ApiError(409, "STALE_VERSION", "Status penugasan berubah.")
        create_notification(
            conn,
            user_id=row["user_id"],
            ticket_id=ticket_id,
            event_type="OFFICER_RELEASED",
            created_at=now_iso,
        )
        log_event(
            conn,
            actor_id=actor_id,
            ticket_id=ticket_id,
            action="OFFICER_RELEASED",
            changes={
                "assignment_id": row["assignment_id"],
                "officer_id": officer_id,
                "from_status": row["status"],
                "to_status": "ESCALATED",
                "from_version": row["version"],
                "to_version": row["version"] + 1,
                "reason": "OFFICER_DEACTIVATED",
            },
        )
        released_ticket_ids.append(ticket_id)

    return released_ticket_ids
