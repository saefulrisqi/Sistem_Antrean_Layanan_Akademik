"""Tentukan siapa yang boleh membaca tiket, mengunduh berkas, atau mengambil tindakan."""

from __future__ import annotations

import sqlite3
from typing import Any

from flask import current_app


def can_access_ticket_detail(
    ticket_row: sqlite3.Row,
    open_assignment: sqlite3.Row | None,
    user: dict[str, Any],
) -> bool:
    """Otorisasi baca detail tiket dan percakapan."""
    role = user["role_code"]
    user_id = user["user_id"]
    if role == "ADMIN":
        return True
    if role in ("STUDENT", "LECTURER"):
        return ticket_row["user_id"] == user_id
    if role == "OFFICER":
        return open_assignment is not None and open_assignment["officer_id"] == user_id
    return False


def can_download_attachment(
    ticket_row: sqlite3.Row,
    open_assignment: sqlite3.Row | None,
    user: dict[str, Any],
) -> bool:
    """Otorisasi unduh lampiran privat (admin dibatasi secara bawaan)."""
    user_id = user["user_id"]
    role = user["role_code"]
    if ticket_row["user_id"] == user_id:
        return True
    if (
        role == "OFFICER"
        and open_assignment is not None
        and open_assignment["officer_id"] == user_id
    ):
        return True
    if role == "ADMIN":
        return bool(current_app.config.get("ALLOW_ADMIN_ATTACHMENT_DOWNLOAD", False))
    return False


def compute_allowed_actions(
    ticket_row: sqlite3.Row,
    open_assignment: sqlite3.Row | None,
    viewer: dict[str, Any] | None,
) -> list[str]:
    """Hitung aksi yang diperbolehkan untuk viewer saat ini berdasarkan status dan kepemilikan."""
    if viewer is None:
        return []
    status = ticket_row["status"]
    role = viewer["role_code"]
    user_id = viewer["user_id"]

    if user_id == ticket_row["user_id"] and role in ("STUDENT", "LECTURER"):
        if status == "WAITING":
            return ["edit", "cancel"]
        if status == "AI_RESPONDED":
            return ["resolve", "escalate"]
        if status == "HUMAN_PROCESSING":
            return ["message"]
        if status == "COMPLETED":
            return ["rate", "reopen"]
        return []

    if (
        role == "OFFICER"
        and open_assignment is not None
        and open_assignment["officer_id"] == user_id
    ):
        if status == "ESCALATED" and open_assignment["started_at"] is None:
            return ["accept"]
        if status == "HUMAN_PROCESSING" and open_assignment["started_at"] is not None:
            return ["message", "transfer", "complete"]
        return []

    if role == "ADMIN":
        if status == "WAITING":
            return ["priority"]
        return []

    return []
