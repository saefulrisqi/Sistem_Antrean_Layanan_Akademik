"""Adapter AI untuk backend tiket: kontrak ai.integration.answer(payload)."""

from __future__ import annotations

import re

_STOPWORDS = {
    "yang", "dan", "di", "ke", "dari", "untuk", "saya", "tidak", "bisa",
    "ini", "itu", "atau", "dengan", "pada", "ada", "sudah", "belum",
    "karena", "agar", "dalam", "akan", "juga", "kami", "kita",
}


def _tokens(text):
    return {
        w for w in re.findall(r"[a-z0-9]+", str(text).lower())
        if len(w) >= 3 and w not in _STOPWORDS
    }


def _pick_reference(question, rows):
    q = _tokens(question)
    best = None
    best_score = 0
    for row in rows:
        if not isinstance(row, dict) or type(row.get("kb_id")) is not int:
            continue
        text = f"{row.get('title', '')} {row.get('content', '')} {row.get('answer_template', '')}"
        score = len(q & _tokens(text))
        if score > best_score or (
            score == best_score and score > 0 and row["kb_id"] < best["kb_id"]
        ):
            best, best_score = row, score
    return best


def _escalate(assignment_id, reason):
    return {"assignment_id": assignment_id, "kind": "ESCALATE", "reason": reason}


def answer(payload):
    if not isinstance(payload, dict) or type(payload.get("assignment_id")) is not int:
        return {"kind": "ESCALATE", "reason": "INVALID_PAYLOAD"}
    assignment_id = payload["assignment_id"]

    if payload.get("requires_officer"):
        return _escalate(assignment_id, "OFFICIAL_ACTION_REQUIRED")

    rows = payload.get("knowledge_base") or []
    if not rows:
        return _escalate(assignment_id, "NO_ACTIVE_REFERENCE")

    question = str(payload.get("question") or "").strip()
    if not question:
        return _escalate(assignment_id, "UNSAFE_INPUT")

    row = _pick_reference(question, rows)
    if row is None:
        return _escalate(assignment_id, "NO_MATCHING_REFERENCE")

    template = (row.get("answer_template") or "").strip()
    content = (row.get("content") or "").strip()
    body = template or content
    if not body:
        return _escalate(assignment_id, "NO_ACTIVE_REFERENCE")

    return {
        "assignment_id": assignment_id,
        "kind": "TEMPLATE" if template else "AI",
        "kb_id": row["kb_id"],
        "body": body[:10000],
    }
