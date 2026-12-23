"""Siapkan pertanyaan dan rujukan untuk modul AI tanpa menyertakan lampiran."""

from __future__ import annotations

import re
import sqlite3
from typing import Any

from backend.core.errors import ApiError
from backend.tickets.support.validation import parse_json_value

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?:\+?62|0)\d[\d\s\-]{7,13}\d")
_LONG_ID_RE = re.compile(r"\b\d{8,20}\b")
_SENSITIVE_FORM_KEY_RE = re.compile(
    r"(nim|nip|nidn|nik|ktp|email|mail|phone|telp|hp|wa|whatsapp|nama|name|alamat|address|password)",
    re.IGNORECASE,
)


def _scrub_text(text: str) -> str:
    cleaned = _EMAIL_RE.sub("[EMAIL]", text)
    cleaned = _PHONE_RE.sub("[TELEPON]", cleaned)
    cleaned = _LONG_ID_RE.sub("[ID]", cleaned)
    return re.sub(r"\b(?:[ABC]\d{3,}|(?:MHS|DSN|ADM|PTG)\d+)\b", "[ID]", cleaned, flags=re.I)


def build_ai_payload(
    conn: sqlite3.Connection,
    *,
    ticket_id: int,
    assignment_id: int,
) -> dict[str, Any]:
    """Susun payload tersanitasi untuk Anggota 5 tanpa PII, nomor tiket, atau lampiran."""
    row = conn.execute(
        """
        SELECT
            t.service_id,
            t.description,u.login_id,u.display_name,s.form_schema,
            t.form_data,
            s.name AS service_name,
            s.requires_officer
        FROM tickets t
        JOIN services s ON s.service_id = t.service_id
        JOIN users u ON u.user_id=t.user_id
        WHERE t.ticket_id = ?
        """,
        (ticket_id,),
    ).fetchone()
    if row is None:
        raise ApiError(404, "NOT_FOUND", "Tiket tidak ditemukan.")

    kb_rows = conn.execute(
        """
        SELECT kb_id, title, source_ref, content, answer_template, revision
        FROM knowledge_base
        WHERE service_id = ? AND is_active = 1
        ORDER BY kb_id ASC
        """,
        (row["service_id"],),
    ).fetchall()

    # Sertakan hanya pilihan formulir yang dikenal dan tidak memuat identitas.
    form = parse_json_value(row["form_data"], default={})
    safe_form = {}
    for field in parse_json_value(row["form_schema"], default=[]):
        key = field["key"]
        if field["type"] not in ("select", "radio") or _SENSITIVE_FORM_KEY_RE.search(key):
            continue
        if key in form and form[key] in field.get("options", []):
            safe_form[key] = _scrub_text(str(form[key]))
    question = row["description"]
    for identifier in (row["login_id"], row["display_name"]):
        if identifier:
            question = re.sub(re.escape(identifier), "[IDENTITAS]", question, flags=re.I)
    question = _scrub_text(question)
    if re.search(
        r"\b(?:nama(?: saya)?|alamat|kata sandi|password|token|api[_ ]?key)\s*[:=]?\s+\S+",
        question,
        re.I,
    ):
        question = ""
    return {
        "assignment_id": assignment_id,
        "service_id": row["service_id"],
        "service_name": row["service_name"],
        "requires_officer": bool(row["requires_officer"]),
        "question": question,
        "safe_form_data": safe_form,
        "knowledge_base": [dict(k) for k in kb_rows],
    }
