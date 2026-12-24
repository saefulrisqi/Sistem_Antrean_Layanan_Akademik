"""Tes hooks internal, integrasi satu putaran, sanitasi AI, notifikasi, dan ringkasan petugas."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from backend.core.db import get_db, write_tx
from backend.core.errors import ApiError
from backend.tickets import hooks, integration

from .conftest import auth_headers

JAKARTA = ZoneInfo("Asia/Jakarta")


def _create_ticket(client, login_id: str, service_id: int, desc: str = "Uji", form_data=None):
    return client.post(
        "/api/v1/tickets",
        json={
            "service_id": service_id,
            "description": desc,
            "form_data": (
                form_data
                if form_data is not None
                else ({"semester": "Ganjil"} if service_id == 31 else {})
            ),
        },
        headers=auth_headers(client, login_id),
    ).get_json()


def test_apply_queue_update_promotion_and_estimate(client, app):
    t1 = _create_ticket(client, "MHS001", 31)
    t2 = _create_ticket(client, "MHS002", 31)

    with app.app_context():
        seq1_old = (
            get_db()
            .execute("SELECT entry_seq FROM queues WHERE ticket_id = ?", (t1["ticket_id"],))
            .fetchone()["entry_seq"]
        )
        seq2 = (
            get_db()
            .execute("SELECT entry_seq FROM queues WHERE ticket_id = ?", (t2["ticket_id"],))
            .fetchone()["entry_seq"]
        )
        assert seq1_old < seq2

        # Hanya ubah estimasi -> versi tiket tetap 1
        with write_tx() as conn:
            res_est = hooks.apply_queue_update(
                conn,
                ticket_id=t1["ticket_id"],
                version=1,
                update={
                    "current_priority": "LOW",
                    "queue_entered_at": t1["queue_entered_at"],
                    "aging_started_at": t1["aging_started_at"],
                    "estimated_wait": 18,
                },
            )
        assert res_est["version"] == 1
        assert res_est["estimated_wait"] == 18

        # Promosi LOW -> MEDIUM -> entry_seq naik, versi naik, notifikasi dibuat
        with write_tx() as conn:
            res_promo = hooks.apply_queue_update(
                conn,
                ticket_id=t1["ticket_id"],
                version=1,
                update={
                    "current_priority": "MEDIUM",
                    "queue_entered_at": "2026-12-22T09:00:00+07:00",
                    "aging_started_at": "2026-12-22T09:00:00+07:00",
                    "estimated_wait": 9,
                },
            )
        assert res_promo["current_priority"] == "MEDIUM"
        assert res_promo["ticket_number"] == t1["ticket_number"]
        assert res_promo["version"] == 2
        seq1_new = (
            get_db()
            .execute("SELECT entry_seq FROM queues WHERE ticket_id = ?", (t1["ticket_id"],))
            .fetchone()["entry_seq"]
        )
        assert seq1_new > seq2

        # Penurunan prioritas melalui aging harus ditolak
        with pytest.raises(ApiError) as exc_info:
            with write_tx() as conn:
                hooks.apply_queue_update(
                    conn,
                    ticket_id=t1["ticket_id"],
                    version=2,
                    update={
                        "current_priority": "LOW",
                        "queue_entered_at": "2026-12-22T10:00:00+07:00",
                        "aging_started_at": "2026-12-22T10:00:00+07:00",
                        "estimated_wait": None,
                    },
                )
        assert exc_info.value.status == 422

    # Notifikasi promosi dapat dibaca dan ditandai terbaca
    notifs = client.get(
        "/api/v1/notifications?unread_only=true", headers=auth_headers(client, "MHS001")
    ).get_json()
    assert notifs["total"] == 1
    nid = notifs["items"][0]["notification_id"]
    assert notifs["items"][0]["event_type"] == "PRIORITY_PROMOTED"
    r_read = client.patch(
        f"/api/v1/notifications/{nid}", json={"read": True}, headers=auth_headers(client, "MHS001")
    )
    assert r_read.status_code == 200
    assert r_read.get_json()["read_at"] is not None
    assert (
        client.patch(
            f"/api/v1/notifications/{nid}",
            json={"read": True},
            headers=auth_headers(client, "MHS002"),
        ).status_code
        == 403
    )


def test_finish_ai_rejects_duplicate_mismatch_invalid_kb_and_disables_busy_agent(client, app):
    t1 = _create_ticket(client, "MHS001", 31)
    t_off = _create_ticket(client, "MHS001", 33)  # requires_officer=1

    with app.app_context():
        with write_tx() as conn:
            c1 = hooks.claim(conn, ticket_id=t1["ticket_id"], version=1, agent_id=6)
            # Nonaktifkan agen R-1 (6) saat sedang sibuk
            conn.execute("UPDATE ai_agents SET enabled = 0 WHERE agent_id = 6")

        # Salah assignment_id
        with pytest.raises(ApiError) as exc_mismatch:
            with write_tx() as conn:
                hooks.finish_ai(
                    conn,
                    assignment_id=c1["assignment_id"],
                    result={"assignment_id": 9999, "kind": "TEMPLATE", "kb_id": 301, "body": "X"},
                )
        assert exc_mismatch.value.status == 409

        # KB nonaktif (303)
        with pytest.raises(ApiError) as exc_kb:
            with write_tx() as conn:
                hooks.finish_ai(
                    conn,
                    assignment_id=c1["assignment_id"],
                    result={"kind": "TEMPLATE", "kb_id": 303, "body": "X"},
                )
        assert exc_kb.value.status == 422

        # KB salah layanan (302 milik 32, bukan 31)
        with pytest.raises(ApiError) as exc_kb2:
            with write_tx() as conn:
                hooks.finish_ai(
                    conn,
                    assignment_id=c1["assignment_id"],
                    result={"kind": "TEMPLATE", "kb_id": 302, "body": "X"},
                )
        assert exc_kb2.value.status == 422

        # Jawaban valid -> agen yang dinonaktifkan saat sibuk menjadi INACTIVE
        with write_tx() as conn:
            hooks.finish_ai(
                conn,
                assignment_id=c1["assignment_id"],
                result={"kind": "AI", "kb_id": 301, "body": "Jawaban valid"},
            )
        agent_status = (
            get_db().execute("SELECT status, enabled FROM ai_agents WHERE agent_id = 6").fetchone()
        )
        assert agent_status["enabled"] == 0
        assert agent_status["status"] == "INACTIVE"

        # Jawaban ganda / terlambat ditolak
        with pytest.raises(ApiError) as exc_dup:
            with write_tx() as conn:
                hooks.finish_ai(
                    conn,
                    assignment_id=c1["assignment_id"],
                    result={"kind": "TEMPLATE", "kb_id": 301, "body": "Duplikat"},
                )
        assert exc_dup.value.status == 409

        # Layanan requires_officer=1 menolak jawaban AI
        with write_tx() as conn:
            c2 = hooks.claim(conn, ticket_id=t_off["ticket_id"], version=1, agent_id=1)
        with pytest.raises(ApiError) as exc_req:
            with write_tx() as conn:
                hooks.finish_ai(
                    conn,
                    assignment_id=c2["assignment_id"],
                    result={"kind": "AI", "kb_id": 301, "body": "Tidak boleh"},
                )
        assert exc_req.value.status == 422


def test_integration_run_once_skips_claim_without_responder_and_scrubs_pii(client, app):
    t1 = _create_ticket(
        client,
        "MHS001",
        31,
        desc="Hubungi saya di demo@example.com atau 081234567890 NIM 2026123456 soal jadwal",
    )

    class FakeAlgo:
        def is_open(self, _now):
            return True

        def queue_updates(self, _snap, _now):
            return []

        def select_next(self, snap, _now):
            if not snap["waiting_tickets"]:
                return None
            first = snap["waiting_tickets"][0]
            return {"ticket_id": first["ticket_id"], "version": first["version"], "agent_id": 6}

        def choose_officer(self, snap, _ticket_id):
            return snap["officers"][0]["officer_id"] if snap["officers"] else None

    captured = {}

    class FakeResponder:
        def answer(self, payload):
            # Transaksi tulis tidak boleh aktif saat responder dipanggil!
            assert not get_db().in_transaction
            captured["payload"] = payload
            return {
                "assignment_id": payload["assignment_id"],
                "kind": "TEMPLATE",
                "kb_id": 301,
                "body": "Buka Kelas Demo -> Jadwal.",
            }

    with app.app_context():
        # Tanpa responder -> jangan klaim pekerjaan baru
        res_no_resp = integration.run_once(
            now=datetime(2026, 12, 23, 10, 0, tzinfo=JAKARTA), algorithm=FakeAlgo(), responder=None
        )
        assert res_no_resp["claimed_ticket_id"] is None
        status_now = (
            get_db()
            .execute("SELECT status FROM tickets WHERE ticket_id = ?", (t1["ticket_id"],))
            .fetchone()["status"]
        )
        assert status_now == "WAITING"

        # Dengan responder -> klaim, sanitasi PII, commit di luar transaksi
        res = integration.run_once(
            now=datetime(2026, 12, 23, 10, 0, tzinfo=JAKARTA),
            algorithm=FakeAlgo(),
            responder=FakeResponder(),
        )
        assert res["claimed_ticket_id"] == t1["ticket_id"]
        assert res["ai_outcome"] == "AI_RESPONDED"

    p = captured["payload"]
    assert "ticket_number" not in p
    assert "user_id" not in p
    assert "demo@example.com" not in p["question"]
    assert "081234567890" not in p["question"]
    assert "2026123456" not in p["question"]
    assert p["knowledge_base"][0]["kb_id"] == 301


def test_integration_run_once_responder_exception_escalates_and_assigns_officer(client, app):
    t1 = _create_ticket(client, "MHS001", 31, desc="Jadwal kelas")

    class FakeAlgo:
        def is_open(self, _now):
            return True

        def queue_updates(self, _snap, _now):
            return []

        def select_next(self, snap, _now):
            if not snap["waiting_tickets"]:
                return None
            w = snap["waiting_tickets"][0]
            return {"ticket_id": w["ticket_id"], "version": w["version"], "agent_id": 6}

        def choose_officer(self, snap, _ticket_id):
            return 5

    class BrokenResponder:
        def answer(self, _payload):
            raise RuntimeError("API timeout")

    with app.app_context():
        res = integration.run_once(
            now=datetime(2026, 12, 23, 10, 0, tzinfo=JAKARTA),
            algorithm=FakeAlgo(),
            responder=BrokenResponder(),
        )
        assert res["ai_outcome"] == "ESCALATED"
        assert res["officer_assignments"] == [{"ticket_id": t1["ticket_id"], "officer_id": 5}]
        agent_status = (
            get_db().execute("SELECT status FROM ai_agents WHERE agent_id = 6").fetchone()["status"]
        )
        assert agent_status == "AVAILABLE"

    # PTG001 melihat detail penuh (assigned to me), PTG002 hanya ringkasan tersensor
    list_ptg1 = client.get(
        "/api/v1/officer/tickets", headers=auth_headers(client, "PTG001")
    ).get_json()
    assert list_ptg1["total"] == 1
    assert list_ptg1["items"][0]["is_assigned_to_me"] is True
    assert "description" in list_ptg1["items"][0]

    list_ptg2 = client.get(
        "/api/v1/officer/tickets", headers=auth_headers(client, "PTG002")
    ).get_json()
    assert list_ptg2["total"] == 1
    item2 = list_ptg2["items"][0]
    assert item2["is_assigned_to_me"] is False
    assert "description" not in item2
    assert "user_id" not in item2
    assert "form_data" not in item2
    assert "attachments" not in item2

    # Admin queue tanpa adapter anggota 4 tidak memalsukan heap order
    aq = client.get("/api/v1/admin/queue", headers=auth_headers(client, "ADM001")).get_json()
    assert aq["algorithm_available"] is False
    assert aq["ordered_queue"] is None
    assert (
        client.get("/api/v1/admin/queue", headers=auth_headers(client, "MHS001")).status_code == 403
    )
