"""Operasi database bersama. Transaksi dikelola oleh pemanggil."""

from __future__ import annotations

import sqlite3
from typing import Any

from backend.core.errors import ApiError
from backend.tickets.support.validation import (
    QUOTA_LIMIT,
    TERMINAL_STATUSES,
    require_int,
)


def create_notification(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    ticket_id: int | None,
    event_type: str,
    created_at: str,
) -> None:
    """Catat notifikasi baru tanpa commit."""
    conn.execute(
        """
        INSERT INTO notifications (user_id, ticket_id, event_type, created_at, read_at)
        VALUES (?, ?, ?, ?, NULL)
        """,
        (user_id, ticket_id, event_type, created_at),
    )


def check_quota_and_duplicate(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    service_id: int,
    exclude_ticket_id: int | None = None,
) -> None:
    """Periksa duplikasi layanan aktif dan batas kuota 3 tiket aktif di dalam write_tx."""
    placeholders = ",".join("?" for _ in TERMINAL_STATUSES)
    params: list[Any] = [user_id, *TERMINAL_STATUSES]
    sql = f"SELECT ticket_id, service_id FROM tickets WHERE user_id = ? AND status NOT IN ({placeholders})"
    if exclude_ticket_id is not None:
        sql += " AND ticket_id != ?"
        params.append(exclude_ticket_id)
    active_rows = conn.execute(sql, params).fetchall()

    for row in active_rows:
        if row["service_id"] == service_id:
            raise ApiError(
                409,
                "DUPLICATE_SERVICE",
                "Anda masih memiliki pengajuan aktif untuk layanan yang sama.",
            )

    if len(active_rows) >= QUOTA_LIMIT:
        raise ApiError(
            409,
            "QUOTA_FULL",
            "Kamu sudah punya 3 pengajuan aktif. Selesaikan atau batalkan salah satunya dulu.",
        )


def get_open_assignment(conn: sqlite3.Connection, ticket_id: int) -> sqlite3.Row | None:
    """Ambil penugasan aktif (ended_at IS NULL) untuk sebuah tiket."""
    return conn.execute(
        """
        SELECT assignment_id, ticket_id, agent_id, officer_id, assigned_at, started_at, ended_at, outcome, reason
        FROM assignments
        WHERE ticket_id = ? AND ended_at IS NULL
        LIMIT 1
        """,
        (ticket_id,),
    ).fetchone()


def get_ticket_or_404(conn: sqlite3.Connection, ticket_id: int) -> sqlite3.Row:
    row = conn.execute(
        """
        SELECT t.*, s.category_id, s.form_schema, s.name AS service_name
        FROM tickets t
        JOIN services s ON s.service_id = t.service_id
        WHERE t.ticket_id = ?
        """,
        (ticket_id,),
    ).fetchone()
    if row is None:
        raise ApiError(404, "NOT_FOUND", "Tiket tidak ditemukan.")
    return row


def check_version(ticket_row: sqlite3.Row, payload: dict[str, Any]) -> int:
    if "version" not in payload:
        raise ApiError(422, "VALIDATION_ERROR", "Kolom version wajib dikirim.")
    version = require_int(payload["version"], "version", min_value=1)
    if ticket_row["version"] != version:
        raise ApiError(
            409,
            "STALE_VERSION",
            "Versi tiket sudah berubah. Muat ulang detail sebelum mencoba lagi.",
        )
    return version


def require_transaction(conn):
    if not conn.in_transaction:
        raise RuntimeError("Hook tiket harus dipanggil di dalam write_tx().")


def reset_wait(conn, ticket_id, now_iso, entry_seq):
    """Edit, unggahan, dan perubahan prioritas mengulang waktu tunggu."""
    conn.execute(
        """
        UPDATE queues
        SET queue_entered_at = ?, aging_started_at = ?, entry_seq = ?, estimated_wait = NULL
        WHERE ticket_id = ?
        """,
        (now_iso, now_iso, entry_seq, ticket_id),
    )


def record_attachment(conn, ticket_id, user_id, item, now_iso):
    """Simpan metadata berkas yang sudah lolos validasi dan kembalikan ID-nya."""
    cursor = conn.execute(
        """
        INSERT INTO attachments
            (ticket_id, uploaded_by, storage_key, mime_type, size_bytes, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (ticket_id, user_id, item["storage_key"], item["mime_type"], item["size_bytes"], now_iso),
    )
    return int(cursor.lastrowid)
