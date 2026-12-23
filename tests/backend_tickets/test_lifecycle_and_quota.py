"""Tes siklus hidup tiket, kuota, duplikasi, kepemilikan, transfer, dan penonaktifan."""

from __future__ import annotations

from backend.core.db import get_db, write_tx
from backend.tickets import hooks

from .conftest import auth_headers


def _create_ticket(
    client, login_id: str, service_id: int, desc: str = "Pertanyaan uji", form_data=None
):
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
    )


def test_role_and_form_schema_validation(client):
    # Mahasiswa tidak boleh mengajukan layanan dosen (41)
    r_wrong_role = _create_ticket(client, "MHS001", 41, "Coba layanan dosen")
    assert r_wrong_role.status_code == 403
    assert r_wrong_role.get_json()["error"]["code"] == "FORBIDDEN"

    # Layanan 31 wajib semester Ganjil/Genap
    r_missing = _create_ticket(client, "MHS001", 31, "Tanpa semester", form_data={})
    assert r_missing.status_code == 422
    assert r_missing.get_json()["error"]["code"] == "VALIDATION_ERROR"

    r_bad_opt = _create_ticket(
        client, "MHS001", 31, "Semester salah", form_data={"semester": "Pendek"}
    )
    assert r_bad_opt.status_code == 422

    # Valid
    r_ok = _create_ticket(
        client, "MHS001", 31, "Lihat jadwal demo", form_data={"semester": "Ganjil"}
    )
    assert r_ok.status_code == 201
    data = r_ok.get_json()
    assert data["ticket_number"] == "C001"
    assert data["category_id"] == 3
    assert data["status"] == "WAITING"
    assert data["initial_priority"] == "LOW"
    assert data["current_priority"] == "LOW"
    assert data["version"] == 1
    assert data["allowed_actions"] == ["edit", "cancel"]
    assert data["created_at"].endswith("+07:00")


def test_permanent_numbering_by_prefix_and_scope_listing(client):
    r1 = _create_ticket(client, "MHS001", 31)  # LOW -> C001
    r2 = _create_ticket(client, "MHS001", 32)  # MEDIUM -> B001
    r3 = _create_ticket(client, "MHS001", 33)  # HIGH -> A001
    assert r1.get_json()["ticket_number"] == "C001"
    assert r2.get_json()["ticket_number"] == "B001"
    assert r3.get_json()["ticket_number"] == "A001"

    # Kuota ke-4 ditolak
    r4 = _create_ticket(client, "MHS001", 34)
    assert r4.status_code == 409
    assert r4.get_json()["error"]["code"] == "QUOTA_FULL"

    # Duplikasi layanan aktif ditolak
    r_dup = _create_ticket(client, "MHS001", 31)
    assert r_dup.status_code == 409
    assert r_dup.get_json()["error"]["code"] == "DUPLICATE_SERVICE"

    # Daftar aktif milik MHS001 berisi 3 tiket, MHS002 tidak bisa melihatnya
    active = client.get(
        "/api/v1/tickets?scope=active&page=1", headers=auth_headers(client, "MHS001")
    )
    assert active.status_code == 200
    assert active.get_json()["total"] == 3

    other_detail = client.get(
        f"/api/v1/tickets/{r1.get_json()['ticket_id']}", headers=auth_headers(client, "MHS002")
    )
    assert other_detail.status_code == 403

    # Batalkan C001 -> masuk history dan kuota tersisa 1
    c_id = r1.get_json()["ticket_id"]
    r_cancel = client.post(
        f"/api/v1/tickets/{c_id}/cancel",
        json={"version": 1, "reason": "Salah isi"},
        headers=auth_headers(client, "MHS001"),
    )
    assert r_cancel.status_code == 200
    assert r_cancel.get_json()["status"] == "CANCELLED"
    assert r_cancel.get_json()["cancelled_at"] is not None

    # Ulangi cancel dengan versi lama -> 409 STALE_VERSION
    r_cancel_again = client.post(
        f"/api/v1/tickets/{c_id}/cancel",
        json={"version": 1},
        headers=auth_headers(client, "MHS001"),
    )
    assert r_cancel_again.status_code == 409
    assert r_cancel_again.get_json()["error"]["code"] == "STALE_VERSION"

    # Sekarang layanan 34 bisa diajukan; nomor tetap berlanjut (C002)
    r4_ok = _create_ticket(client, "MHS001", 34)
    assert r4_ok.status_code == 201
    assert r4_ok.get_json()["ticket_number"] == "C002"

    hist = client.get("/api/v1/tickets?scope=history", headers=auth_headers(client, "MHS001"))
    assert hist.status_code == 200
    assert hist.get_json()["total"] == 1
    assert hist.get_json()["items"][0]["ticket_number"] == "C001"


def test_edit_preserves_number_and_moves_to_back_of_queue(client, app):
    t1 = _create_ticket(client, "MHS001", 31, "Pertama").get_json()
    t2 = _create_ticket(client, "MHS002", 31, "Kedua").get_json()

    with app.app_context():
        seq1_before = (
            get_db()
            .execute("SELECT entry_seq FROM queues WHERE ticket_id = ?", (t1["ticket_id"],))
            .fetchone()["entry_seq"]
        )
        seq2 = (
            get_db()
            .execute("SELECT entry_seq FROM queues WHERE ticket_id = ?", (t2["ticket_id"],))
            .fetchone()["entry_seq"]
        )
        assert seq1_before < seq2

    # Ganti layanan ditolak
    r_bad = client.patch(
        f"/api/v1/tickets/{t1['ticket_id']}",
        json={"version": 1, "service_id": 32},
        headers=auth_headers(client, "MHS001"),
    )
    assert r_bad.status_code == 422

    # Edit sah memindahkan entry_seq ke belakang dan menjaga nomor
    r_edit = client.patch(
        f"/api/v1/tickets/{t1['ticket_id']}",
        json={
            "version": 1,
            "description": "Pertama diperbarui",
            "form_data": {"semester": "Genap"},
        },
        headers=auth_headers(client, "MHS001"),
    )
    assert r_edit.status_code == 200
    edited = r_edit.get_json()
    assert edited["ticket_number"] == t1["ticket_number"]
    assert edited["current_priority"] == "LOW"
    assert edited["version"] == 2

    with app.app_context():
        seq1_after = (
            get_db()
            .execute("SELECT entry_seq FROM queues WHERE ticket_id = ?", (t1["ticket_id"],))
            .fetchone()["entry_seq"]
        )
        assert seq1_after > seq2


def test_ai_responded_keeps_quota_until_resolve_and_idempotent_stale_check(client, app):
    t1 = _create_ticket(client, "MHS001", 31).get_json()
    _create_ticket(client, "MHS001", 32)
    _create_ticket(client, "MHS001", 33)

    with app.app_context():
        with write_tx() as conn:
            claimed = hooks.claim(conn, ticket_id=t1["ticket_id"], version=1, agent_id=6)
        with write_tx() as conn:
            responded = hooks.finish_ai(
                conn,
                assignment_id=claimed["assignment_id"],
                result={
                    "assignment_id": claimed["assignment_id"],
                    "kind": "TEMPLATE",
                    "kb_id": 301,
                    "body": "Buka menu Kelas Demo, lalu pilih Jadwal.",
                },
            )
        assert responded["status"] == "AI_RESPONDED"
        assert responded["version"] == 3

    # Sebelum tombol Masalah selesai ditekan, kuota masih 3/3!
    r_full = _create_ticket(client, "MHS001", 34)
    assert r_full.status_code == 409
    assert r_full.get_json()["error"]["code"] == "QUOTA_FULL"

    # Cek allowed_actions pemilik saat AI_RESPONDED
    detail = client.get(
        f"/api/v1/tickets/{t1['ticket_id']}", headers=auth_headers(client, "MHS001")
    ).get_json()
    assert detail["allowed_actions"] == ["resolve", "escalate"]

    # Resolve pertama berhasil -> COMPLETED, kuota turun jadi 2/3
    r_res = client.post(
        f"/api/v1/tickets/{t1['ticket_id']}/resolve",
        json={"version": 3},
        headers=auth_headers(client, "MHS001"),
    )
    assert r_res.status_code == 200
    assert r_res.get_json()["status"] == "COMPLETED"
    assert r_res.get_json()["version"] == 4
    assert r_res.get_json()["completed_at"] is not None

    # Resolve kedua dengan versi 3 ditolak tanpa mengubah apa pun
    r_res2 = client.post(
        f"/api/v1/tickets/{t1['ticket_id']}/resolve",
        json={"version": 3},
        headers=auth_headers(client, "MHS001"),
    )
    assert r_res2.status_code == 409
    assert r_res2.get_json()["error"]["code"] == "STALE_VERSION"

    # Kini layanan 34 dapat diajukan
    assert _create_ticket(client, "MHS001", 34).status_code == 201


def test_escalate_accept_chat_transfer_complete_rate_and_reopen(client, app):
    t1 = _create_ticket(client, "MHS001", 31, "Butuh bantuan lebih lanjut").get_json()

    with app.app_context():
        with write_tx() as conn:
            claimed = hooks.claim(conn, ticket_id=t1["ticket_id"], version=1, agent_id=6)
        with write_tx() as conn:
            hooks.finish_ai(
                conn,
                assignment_id=claimed["assignment_id"],
                result={"kind": "AI", "kb_id": 301, "body": "Jawaban awal AI."},
            )

    # Pemilik meminta bantuan petugas -> ESCALATED (nomor dan kuota tetap)
    r_esc = client.post(
        f"/api/v1/tickets/{t1['ticket_id']}/escalate",
        json={"version": 3, "reason": "Perlu konfirmasi manual"},
        headers=auth_headers(client, "MHS001"),
    )
    assert r_esc.status_code == 200
    assert r_esc.get_json()["status"] == "ESCALATED"
    assert r_esc.get_json()["ticket_number"] == "C001"
    ver = r_esc.get_json()["version"]

    # Tawarkan kepada PTG003 (user_id=7)
    with app.app_context():
        with write_tx() as conn:
            assigned = hooks.assign_officer(
                conn, ticket_id=t1["ticket_id"], version=ver, officer_id=7
            )
        ver = assigned["version"]
        assert assigned["status"] == "ESCALATED"
        assert assigned["assigned_officer"] == 7

    # Petugas lain (PTG002) tidak berhak menerima
    r_wrong_acc = client.post(
        f"/api/v1/tickets/{t1['ticket_id']}/accept",
        json={"version": ver},
        headers=auth_headers(client, "PTG002"),
    )
    assert r_wrong_acc.status_code == 403

    # PTG003 menerima tugas -> HUMAN_PROCESSING
    r_acc = client.post(
        f"/api/v1/tickets/{t1['ticket_id']}/accept",
        json={"version": ver},
        headers=auth_headers(client, "PTG003"),
    )
    assert r_acc.status_code == 200
    ver = r_acc.get_json()["version"]
    assert r_acc.get_json()["status"] == "HUMAN_PROCESSING"
    assert r_acc.get_json()["allowed_actions"] == ["message", "transfer", "complete"]

    # Percakapan dua arah
    r_m1 = client.post(
        f"/api/v1/tickets/{t1['ticket_id']}/messages",
        json={"body": "Halo, saya sudah cek."},
        headers=auth_headers(client, "PTG003"),
    )
    assert r_m1.status_code == 201
    r_m2 = client.post(
        f"/api/v1/tickets/{t1['ticket_id']}/messages",
        json={"body": "Terima kasih."},
        headers=auth_headers(client, "MHS001"),
    )
    assert r_m2.status_code == 201

    # Transfer ke PTG002 (user_id=6)
    r_tr = client.post(
        f"/api/v1/tickets/{t1['ticket_id']}/transfer",
        json={"version": ver, "officer_id": 6, "reason": "Oper shift"},
        headers=auth_headers(client, "PTG003"),
    )
    assert r_tr.status_code == 200
    ver = r_tr.get_json()["version"]

    # Akses PTG003 harus dicabut sepenuhnya!
    assert (
        client.get(
            f"/api/v1/tickets/{t1['ticket_id']}", headers=auth_headers(client, "PTG003")
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/tickets/{t1['ticket_id']}/messages", headers=auth_headers(client, "PTG003")
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/tickets/{t1['ticket_id']}/messages",
            json={"body": "Coba kirim lagi"},
            headers=auth_headers(client, "PTG003"),
        ).status_code
        == 403
    )

    # PTG002 bisa membaca riwayat dan menyelesaikan tiket
    msgs = client.get(
        f"/api/v1/tickets/{t1['ticket_id']}/messages", headers=auth_headers(client, "PTG002")
    ).get_json()
    assert msgs["total"] == 3  # 1 AI + 2 human messages
    r_done = client.post(
        f"/api/v1/tickets/{t1['ticket_id']}/complete",
        json={"version": ver, "summary": "Permasalahan telah diverifikasi."},
        headers=auth_headers(client, "PTG002"),
    )
    assert r_done.status_code == 200
    assert r_done.get_json()["status"] == "COMPLETED"
    ver = r_done.get_json()["version"]

    # Penilaian tunggal (upsert)
    r_rate1 = client.put(
        f"/api/v1/tickets/{t1['ticket_id']}/rating",
        json={"score": 4, "comment": "Baik"},
        headers=auth_headers(client, "MHS001"),
    )
    assert r_rate1.status_code == 200
    r_rate2 = client.put(
        f"/api/v1/tickets/{t1['ticket_id']}/rating",
        json={"score": 5, "comment": "Sangat membantu"},
        headers=auth_headers(client, "MHS001"),
    )
    assert r_rate2.status_code == 200
    with app.app_context():
        cnt = (
            get_db()
            .execute("SELECT COUNT(*) AS c FROM ratings WHERE ticket_id = ?", (t1["ticket_id"],))
            .fetchone()["c"]
        )
        assert cnt == 1

    # Buka ulang tiket -> ESCALATED, completed_at kosong, nomor tetap C001
    r_reopen = client.post(
        f"/api/v1/tickets/{t1['ticket_id']}/reopen",
        json={"version": ver, "reason": "Masalah muncul lagi"},
        headers=auth_headers(client, "MHS001"),
    )
    assert r_reopen.status_code == 200
    reopened = r_reopen.get_json()
    assert reopened["status"] == "ESCALATED"
    assert reopened["completed_at"] is None
    assert reopened["ticket_number"] == "C001"


def test_reopen_respects_quota_and_admin_priority_change(client):
    t1 = _create_ticket(client, "MHS001", 31).get_json()
    # Selesaikan t1 lewat AI -> resolve
    app = client.application
    with app.app_context():
        with write_tx() as conn:
            c = hooks.claim(conn, ticket_id=t1["ticket_id"], version=1, agent_id=6)
        with write_tx() as conn:
            hooks.finish_ai(
                conn,
                assignment_id=c["assignment_id"],
                result={"kind": "TEMPLATE", "kb_id": 301, "body": "OK"},
            )
    ver_done = client.post(
        f"/api/v1/tickets/{t1['ticket_id']}/resolve",
        json={"version": 3},
        headers=auth_headers(client, "MHS001"),
    ).get_json()["version"]

    # Penuhi 3 kuota dengan layanan 32, 33, 34
    t32 = _create_ticket(client, "MHS001", 32).get_json()
    _create_ticket(client, "MHS001", 33)
    _create_ticket(client, "MHS001", 34)

    # Reopen t1 saat kuota penuh -> 409 QUOTA_FULL
    r_reopen = client.post(
        f"/api/v1/tickets/{t1['ticket_id']}/reopen",
        json={"version": ver_done, "reason": "Belum tuntas"},
        headers=auth_headers(client, "MHS001"),
    )
    assert r_reopen.status_code == 409
    assert r_reopen.get_json()["error"]["code"] == "QUOTA_FULL"

    # Admin ubah prioritas manual wajib alasan; mahasiswa ditolak 403
    assert (
        client.post(
            f"/api/v1/tickets/{t32['ticket_id']}/priority",
            json={"version": 1, "current_priority": "HIGH", "reason": "Coba sendiri"},
            headers=auth_headers(client, "MHS001"),
        ).status_code
        == 403
    )

    assert (
        client.post(
            f"/api/v1/tickets/{t32['ticket_id']}/priority",
            json={"version": 1, "current_priority": "HIGH", "reason": "   "},
            headers=auth_headers(client, "ADM001"),
        ).status_code
        == 422
    )

    r_prio = client.post(
        f"/api/v1/tickets/{t32['ticket_id']}/priority",
        json={"version": 1, "current_priority": "HIGH", "reason": "Tenggat mendesak"},
        headers=auth_headers(client, "ADM001"),
    )
    assert r_prio.status_code == 200
    assert r_prio.get_json()["current_priority"] == "HIGH"
    assert r_prio.get_json()["ticket_number"] == t32["ticket_number"]


def test_release_officer_returns_offered_and_active_tickets_to_escalated(client, app):
    t1 = _create_ticket(client, "MHS001", 31).get_json()
    t2 = _create_ticket(client, "MHS001", 32).get_json()

    with app.app_context():
        for t, aid in ((t1, 6), (t2, 4)):
            with write_tx() as conn:
                c = hooks.claim(conn, ticket_id=t["ticket_id"], version=1, agent_id=aid)
            with write_tx() as conn:
                hooks.finish_ai(
                    conn,
                    assignment_id=c["assignment_id"],
                    result={"kind": "ESCALATE", "reason": "MANUAL"},
                )
        with write_tx() as conn:
            hooks.assign_officer(conn, ticket_id=t1["ticket_id"], version=3, officer_id=5)
            hooks.assign_officer(conn, ticket_id=t2["ticket_id"], version=3, officer_id=5)

    # Terima t1 agar HUMAN_PROCESSING, biarkan t2 sebagai tawaran ESCALATED
    assert (
        client.post(
            f"/api/v1/tickets/{t1['ticket_id']}/accept",
            json={"version": 4},
            headers=auth_headers(client, "PTG001"),
        ).status_code
        == 200
    )

    with app.app_context():
        with write_tx() as conn:
            released = hooks.release_officer(conn, officer_id=5, actor_id=1)
        assert released == [t1["ticket_id"], t2["ticket_id"]]

    # Kedua tiket kembali ESCALATED tanpa petugas, nomor tetap, kuota tetap
    d1 = client.get(
        f"/api/v1/tickets/{t1['ticket_id']}", headers=auth_headers(client, "MHS001")
    ).get_json()
    d2 = client.get(
        f"/api/v1/tickets/{t2['ticket_id']}", headers=auth_headers(client, "MHS001")
    ).get_json()
    assert (
        d1["status"] == "ESCALATED"
        and d1["assigned_officer"] is None
        and d1["ticket_number"] == t1["ticket_number"]
    )
    assert (
        d2["status"] == "ESCALATED"
        and d2["assigned_officer"] is None
        and d2["ticket_number"] == t2["ticket_number"]
    )
