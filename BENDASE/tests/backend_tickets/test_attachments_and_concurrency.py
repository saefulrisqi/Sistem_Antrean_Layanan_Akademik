"""Tes lampiran privat, pembersihan berkas gagal, dan konkurensi lintas koneksi SQLite."""

from __future__ import annotations

import io
import json
from pathlib import Path

from backend.core.db import get_db, write_tx
from backend.tickets import hooks

from .conftest import auth_headers, run_concurrent_threads

VALID_PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
VALID_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def test_attachments_initial_and_post_creation_access_and_cleanup(client, app, upload_dir: Path):
    # 1. Buat tiket dengan lampiran awal melalui multipart
    r_create = client.post(
        "/api/v1/tickets",
        data={
            "payload": json.dumps(
                {
                    "service_id": 31,
                    "description": "Dengan lampiran",
                    "form_data": {"semester": "Ganjil"},
                }
            ),
            "file": (io.BytesIO(VALID_PDF), "bukti.pdf", "application/pdf"),
        },
        content_type="multipart/form-data",
        headers=auth_headers(client, "MHS001"),
    )
    assert r_create.status_code == 201
    t = r_create.get_json()
    assert len(t["attachments"]) == 1
    att1_id = t["attachments"][0]["attachment_id"]
    assert "storage_key" not in t["attachments"][0]

    # 2. Tambah lampiran setelah terbit -> dihitung edit (version naik)
    r_add = client.post(
        f"/api/v1/tickets/{t['ticket_id']}/attachments",
        data={
            "version": str(t["version"]),
            "file": (io.BytesIO(VALID_PNG), "layar.png", "image/png"),
        },
        content_type="multipart/form-data",
        headers=auth_headers(client, "MHS001"),
    )
    assert r_add.status_code == 201
    assert r_add.get_json()["ticket"]["version"] == 2
    att2_id = r_add.get_json()["attachment_id"]

    # 3. Kontrol akses unduhan
    # Pemilik boleh
    dl_owner = client.get(f"/api/v1/attachments/{att1_id}", headers=auth_headers(client, "MHS001"))
    assert dl_owner.status_code == 200
    assert dl_owner.data == VALID_PDF
    assert dl_owner.headers.get("X-Content-Type-Options") == "nosniff"
    dl_owner.close()
    # Mahasiswa lain ditolak
    assert (
        client.get(
            f"/api/v1/attachments/{att1_id}", headers=auth_headers(client, "MHS002")
        ).status_code
        == 403
    )
    # Admin dibatasi secara bawaan
    assert (
        client.get(
            f"/api/v1/attachments/{att1_id}", headers=auth_headers(client, "ADM001")
        ).status_code
        == 403
    )
    # Petugas belum ditugaskan ditolak
    assert (
        client.get(
            f"/api/v1/attachments/{att1_id}", headers=auth_headers(client, "PTG001")
        ).status_code
        == 403
    )

    # Setelah ditugaskan ke PTG001, PTG001 boleh mengunduh
    with app.app_context():
        with write_tx() as conn:
            c = hooks.claim(conn, ticket_id=t["ticket_id"], version=2, agent_id=6)
        with write_tx() as conn:
            hooks.finish_ai(
                conn,
                assignment_id=c["assignment_id"],
                result={"kind": "ESCALATE", "reason": "CHECK_FILE"},
            )
        with write_tx() as conn:
            hooks.assign_officer(conn, ticket_id=t["ticket_id"], version=4, officer_id=5)

    with client.get(
        f"/api/v1/attachments/{att2_id}", headers=auth_headers(client, "PTG001")
    ) as response:
        assert response.status_code == 200 and response.data == VALID_PNG
    assert (
        client.get(
            f"/api/v1/attachments/{att2_id}", headers=auth_headers(client, "PTG002")
        ).status_code
        == 403
    )

    # 4. Validasi magic bytes (MIME palsu ditolak) dan file tidak tertinggal
    files_before = set(p.name for p in upload_dir.iterdir())
    r_bad_mime = client.post(
        "/api/v1/tickets",
        data={
            "payload": json.dumps({"service_id": 32, "description": "Palsu", "form_data": {}}),
            "file": (io.BytesIO(b"bukan pdf"), "palsu.pdf", "application/pdf"),
        },
        content_type="multipart/form-data",
        headers=auth_headers(client, "MHS001"),
    )
    assert r_bad_mime.status_code == 422
    assert set(p.name for p in upload_dir.iterdir()) == files_before

    # 5. Cleanup file sementara saat transaksi DB gagal (stale version / duplikasi)
    r_dup_file = client.post(
        "/api/v1/tickets",
        data={
            "payload": json.dumps(
                {"service_id": 31, "description": "Duplikat", "form_data": {"semester": "Ganjil"}}
            ),
            "file": (io.BytesIO(VALID_PDF), "dup.pdf", "application/pdf"),
        },
        content_type="multipart/form-data",
        headers=auth_headers(client, "MHS001"),
    )
    assert r_dup_file.status_code == 409
    assert set(p.name for p in upload_dir.iterdir()) == files_before


def test_concurrency_quota_last_slot_two_requests(app):
    # Isi 2 kuota dulu (tersisa 1 kuota)
    c = app.test_client()
    assert (
        c.post(
            "/api/v1/tickets",
            json={"service_id": 31, "description": "1", "form_data": {"semester": "Ganjil"}},
            headers=auth_headers(c, "MHS001"),
        ).status_code
        == 201
    )
    assert (
        c.post(
            "/api/v1/tickets",
            json={"service_id": 32, "description": "2", "form_data": {}},
            headers=auth_headers(c, "MHS001"),
        ).status_code
        == 201
    )

    clients = {sid: app.test_client() for sid in (33, 34)}
    tokens = {sid: auth_headers(tc, "MHS001") for sid, tc in clients.items()}

    def submit_service(sid: int):
        tc = clients[sid]
        return tc.post(
            "/api/v1/tickets",
            json={"service_id": sid, "description": f"Balapan {sid}", "form_data": {}},
            headers=tokens[sid],
        ).status_code

    results, errors = run_concurrent_threads(
        [lambda: submit_service(33), lambda: submit_service(34)]
    )
    assert errors == [None, None]
    assert sorted(results) == [201, 409]

    with app.app_context():
        active_cnt = (
            get_db()
            .execute(
                "SELECT COUNT(*) AS cnt FROM tickets WHERE user_id = 2 AND status NOT IN ('COMPLETED', 'CANCELLED')"
            )
            .fetchone()["cnt"]
        )
        assert active_cnt == 3


def test_concurrency_duplicate_service_submission(app):
    clients = [app.test_client(), app.test_client()]
    tokens = [auth_headers(tc, "MHS001") for tc in clients]

    def submit_31(index):
        tc = clients[index]
        r = tc.post(
            "/api/v1/tickets",
            json={"service_id": 31, "description": "Ganda", "form_data": {"semester": "Ganjil"}},
            headers=tokens[index],
        )
        return r.status_code, r.get_json()

    results, errors = run_concurrent_threads([lambda: submit_31(0), lambda: submit_31(1)])
    assert errors == [None, None]
    statuses = sorted(item[0] for item in results)
    assert statuses == [201, 409]
    loser_json = next(item[1] for item in results if item[0] == 409)
    assert loser_json["error"]["code"] == "DUPLICATE_SERVICE"


def test_concurrency_two_agents_claim_same_ticket(app):
    c = app.test_client()
    t = c.post(
        "/api/v1/tickets",
        json={"service_id": 31, "description": "Rebutan AI", "form_data": {"semester": "Ganjil"}},
        headers=auth_headers(c, "MHS001"),
    ).get_json()

    def try_claim(agent_id: int):
        with app.app_context():
            try:
                with write_tx() as conn:
                    hooks.claim(conn, ticket_id=t["ticket_id"], version=1, agent_id=agent_id)
                return 200
            except Exception as exc:  # noqa: BLE001
                return getattr(exc, "status", 500)

    results, errors = run_concurrent_threads([lambda: try_claim(6), lambda: try_claim(7)])
    assert errors == [None, None]
    assert sorted(results) == [200, 409]

    with app.app_context():
        open_cnt = (
            get_db()
            .execute(
                "SELECT COUNT(*) AS cnt FROM assignments WHERE ticket_id = ? AND ended_at IS NULL",
                (t["ticket_id"],),
            )
            .fetchone()["cnt"]
        )
        assert open_cnt == 1


def test_concurrency_edit_vs_ai_claim(app):
    c = app.test_client()
    t = c.post(
        "/api/v1/tickets",
        json={"service_id": 31, "description": "Edit vs AI", "form_data": {"semester": "Ganjil"}},
        headers=auth_headers(c, "MHS001"),
    ).get_json()

    tc = app.test_client()
    edit_token = auth_headers(tc, "MHS001")

    def do_edit():
        return tc.patch(
            f"/api/v1/tickets/{t['ticket_id']}",
            json={"version": 1, "description": "Sudah diubah", "form_data": {"semester": "Genap"}},
            headers=edit_token,
        ).status_code

    def do_claim():
        with app.app_context():
            try:
                with write_tx() as conn:
                    hooks.claim(conn, ticket_id=t["ticket_id"], version=1, agent_id=6)
                return 200
            except Exception as exc:  # noqa: BLE001
                return getattr(exc, "status", 500)

    results, errors = run_concurrent_threads([do_edit, do_claim])
    assert errors == [None, None]
    assert sorted(results) == [200, 409]
