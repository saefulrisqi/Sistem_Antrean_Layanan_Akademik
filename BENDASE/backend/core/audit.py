"""Saring data sebelum mencatat perubahan ke riwayat aktivitas."""

import json
import re

from .db import timestamp

# Batasi log pada kode status, angka dan alasan yang dikenali. Hindari teks bebas.
STATES = frozenset(
    """WAITING AI_PROCESSING AI_RESPONDED ESCALATED HUMAN_PROCESSING
    COMPLETED CANCELLED LOW MEDIUM HIGH AVAILABLE BUSY INACTIVE ERROR STUDENT LECTURER
    OFFICER ADMIN AI TEMPLATE ESCALATE OFFICER_DEACTIVATED OFFICIAL_ACTION_REQUIRED
    USER INTERRUPTED INVALID_AI_RESULT AI_RESPONDER_ERROR NO_ACTIVE_REFERENCE UNSAFE_INPUT ACCOUNT_DISABLED ADMIN_REQUEST UNAVAILABLE OTHER""".split()
)
NUMBERS = frozenset(
    """version from_version to_version from_assignment_id to_assignment_id from_officer_id to_officer_id
    message_id attachment_id attachment_count size_bytes user_id agent_id officer_id ticket_id service_id category_id
    schedule_id kb_id assignment_id revision entry_seq resource_id score is_active enabled
    is_closed is_read spm_minutes estimated_wait ai_max_concurrency estimate_sample_size""".split()
)
LABELS = frozenset(
    """status old_status new_status from_status to_status current_priority
    old_priority new_priority from_priority to_priority priority role_code reason source
    kind from to initial_priority home_priority default_priority""".split()
)


def log_event(conn, *, actor_id, ticket_id, action, changes):
    if not isinstance(changes, dict) or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_.:-]{0,79}", action):
        raise ValueError("Gunakan kode aksi dan dict perubahan")
    safe = {}
    for key, value in changes.items():
        if key in NUMBERS and (type(value) in (int, bool) or value is None):
            safe[key] = value
        elif key in LABELS and isinstance(value, str) and value in STATES:
            safe[key] = value
        elif key == "reason" and value:
            safe[key] = "OTHER"
    conn.execute(
        """INSERT INTO activity_logs(actor_id,ticket_id,action,changes,created_at)
        VALUES (?,?,?,?,?)""",
        (actor_id, ticket_id, action, json.dumps(safe), timestamp()),
    )
