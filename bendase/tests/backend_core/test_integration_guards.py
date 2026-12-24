"""Regression tests for differences found when joining core and tickets."""

import io
import json
import os
import sqlite3
import subprocess
import sys
from types import SimpleNamespace

import pytest

from backend import create_app
from backend.core.db import MIGRATIONS, get_db, migrate, write_tx
from backend.core.integration import run_once
from backend.tickets import hooks
from backend.tickets.integration import load_snapshot
from .conftest import Client, uid


@pytest.fixture
def student(app, password):
    user = Client(app)
    assert user.login("MHS001", password).status_code == 200
    return user


def submit(student, sid=31, **kwargs):
    return student.write(
        "/tickets",
        {
            "service_id": sid,
            "description": "Jadwal demo",
            "form_data": {"semester": "Ganjil"} if sid == 31 else {},
            **kwargs,
        },
    )


def test_migrate_v1_in_place(tmp_path):
    path = tmp_path / "old.sqlite3"
    c = sqlite3.connect(path)
    c.executescript((MIGRATIONS / "001_initial.sql").read_text(encoding="utf8"))
    c.execute("INSERT INTO categories VALUES(3,'Demo',1)")
    c.execute("PRAGMA user_version=1")
    c.commit()
    c.close()
    app = create_app({"DATABASE": path, "UPLOAD_FOLDER": tmp_path / "uploads", "TESTING": True})
    with app.app_context():
        migrate()
        db = get_db()
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2
        assert db.execute("SELECT * FROM categories").fetchone()[:] == (3, "Demo", 1)
        assert (
            db.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0] == 16
        )
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_constraints_and_rollback(app, student):
    tid = submit(student).json["ticket_id"]
    with app.app_context():
        with pytest.raises(RuntimeError, match="write_tx"):
            hooks.claim(get_db(), ticket_id=tid, version=1, agent_id=6)
        with write_tx() as c:
            with pytest.raises(sqlite3.IntegrityError):
                c.execute("UPDATE tickets SET status='COMPLETED',version=2")
            with pytest.raises(sqlite3.IntegrityError):
                c.execute(
                    "INSERT INTO attachments VALUES (1,?,?, 'x','text/plain',1,'2026-12-01T08:00:00+07:00')",
                    (tid, uid(c, "MHS002")),
                )
            with pytest.raises(sqlite3.IntegrityError):
                c.execute(
                    "INSERT INTO messages VALUES(1,?,?,NULL,NULL,'USER','uji','2026-12-01T08:00:00+07:00')",
                    (tid, uid(c, "MHS002")),
                )
        assert get_db().execute("SELECT version FROM tickets").fetchone()[0] == 1


def test_inactive_category_form_contract_and_large_ids(admin, student):
    assert admin.patch("/admin/categories/3", is_active=False).status_code == 200
    assert submit(student).status_code == 422
    assert admin.patch("/admin/categories/3", is_active=True).status_code == 200
    fields = [
        {"key": k, "label": k, "type": t, "required": True}
        for k, t in (("ok", "checkbox"), ("contact", "email"))
    ]
    invalid = [dict(key="number", label="Test", type="number", required=True, min="abc")]
    assert admin.patch("/admin/services/32", form_schema=invalid).status_code == 422
    assert admin.patch("/admin/services/32", form_schema=fields).status_code == 200
    assert (
        submit(student, 32, form_data={"ok": "true", "contact": "demo@example.test"}).status_code
        == 422
    )
    assert submit(student, 32, form_data={"ok": True, "contact": "invalid"}).status_code == 422
    assert (
        submit(student, 32, form_data={"ok": True, "contact": "demo@example.test"}).status_code
        == 201
    )
    assert submit(student, 34, form_data={"unlisted": True}).status_code == 422
    assert submit(student, 2**64).status_code == 422
    assert student.get("/tickets/" + str(2**64)).status_code == 422
    assert student.get("/tickets?page=1&per_page=0").status_code == 422
    assert student.patch("/tickets/1", version=1).status_code == 422


def test_algorithm_settings_capacity_and_invalid_id(app, student, admin):
    admin.patch("/admin/settings", ai_max_concurrency=1, estimate_sample_size=1)
    first = submit(student).json
    second = submit(student, 32).json
    with app.app_context(), write_tx() as c:
        a = hooks.claim(c, ticket_id=first["ticket_id"], version=1, agent_id=6)

    def select(snapshot, now):
        return {"ticket_id": second["ticket_id"], "version": 1, "agent_id": 7}

    algo = SimpleNamespace(
        is_open=lambda now: True,
        select_next=select,
        describe_queue=lambda snapshot, now: [r["ticket_id"] for r in snapshot["waiting_tickets"]],
    )
    app.config.update(ALGORITHM=algo, RESPONDER=SimpleNamespace(answer=lambda p: None))
    assert run_once(app)["claimed_ticket_id"] is None
    assert admin.get("/admin/queue").json["ordered_queue"] == [second["ticket_id"]]
    with app.app_context(), write_tx() as c:
        hooks.finish_ai(
            c, assignment_id=a["assignment_id"], result={"kind": "AI", "body": "Uji", "kb_id": 301}
        )
    algo.is_open = lambda now: False
    assert run_once(app)["claimed_ticket_id"] is None
    algo.is_open = lambda now: True
    algo.select_next = lambda snap, now: {
        "ticket_id": second["ticket_id"],
        "version": 9,
        "agent_id": 7,
    }
    assert run_once(app)["claimed_ticket_id"] is None
    algo.select_next = select
    # No source for service 32. Do not contact the responder.
    calls = []
    app.config["RESPONDER"] = SimpleNamespace(answer=lambda p: calls.append(p))
    assert run_once(app)["ai_outcome"] == "ESCALATED"
    assert not calls


def test_invalid_response_releases_claim_and_scrubs_data(app, student, admin):
    t = submit(student, description="MHS001 C001 demo@example.test jadwal").json
    captured = []

    def wrong(payload):
        captured.append(payload)
        return {"assignment_id": 999, "kind": "AI", "kb_id": 301, "body": "Jangan simpan."}

    app.config.update(
        ALGORITHM=SimpleNamespace(
            is_open=lambda now: True,
            select_next=lambda snapshot, now: {
                "ticket_id": t["ticket_id"],
                "agent_id": 6,
                "version": 1,
            },
        ),
        RESPONDER=SimpleNamespace(answer=wrong),
    )
    assert run_once(app)["ai_outcome"] == "ESCALATED"
    assert len(captured) == 1
    for secret in ("MHS001", "C001", "demo@example.test"):
        assert secret not in json.dumps(captured)
        assert secret not in admin.get("/admin/logs").text
    with app.app_context():
        assert get_db().execute("SELECT count(*) FROM messages").fetchone()[0] == 0
        assert (
            get_db().execute("SELECT status FROM ai_agents WHERE agent_id=6").fetchone()[0]
            == "AVAILABLE"
        )
        assert load_snapshot(get_db())["escalated_tickets"][0]["ticket_id"] == t["ticket_id"]


def test_cross_program_transfer_attachment_and_disable(app, student, admin, password):
    officer = Client(app)
    officer.login("PTG001", password)
    data = {
        "payload": json.dumps(
            {"service_id": 31, "description": "Uji", "form_data": {"semester": "Genap"}}
        ),
        "file": (io.BytesIO(b"uji"), "data.txt", "text/plain"),
    }
    created = student.http.post(
        "/api/v1/tickets", data=data, headers={"X-CSRF-Token": student.csrf()}
    ).json
    tid = created["ticket_id"]
    path = f"/attachments/{created['attachments'][0]['attachment_id']}"
    with app.app_context(), write_tx() as c:
        old, new = uid(c, "PTG001"), uid(c, "PTG002")
        claim = hooks.claim(c, ticket_id=tid, version=1, agent_id=6)
        hooks.finish_ai(
            c, assignment_id=claim["assignment_id"], result={"kind": "ESCALATE", "reason": "MANUAL"}
        )
        hooks.assign_officer(c, ticket_id=tid, version=3, officer_id=old)
    assert admin.patch(f"/admin/users/{new}", program_code="OTHER").status_code == 200
    assert officer.write(f"/tickets/{tid}/accept", {"version": 4}).status_code == 200
    assert (
        officer.write(
            f"/tickets/{tid}/transfer", {"version": 5, "officer_id": new, "reason": "Uji"}
        ).status_code
        == 422
    )
    file = officer.get(path)
    assert file.status_code == 200 and file.data == b"uji"
    file.close()
    app.config["ALGORITHM"] = SimpleNamespace(choose_officer=lambda snapshot, ticket_id: new)
    assert admin.patch(f"/admin/users/{old}", is_active=False).status_code == 200
    assert officer.get(path).status_code == 401
    ticket = student.get(f"/tickets/{tid}").json
    assert ticket["status"] == "ESCALATED" and ticket["assigned_officer"] is None
    assert admin.patch(f"/admin/users/{old}", is_active=True).status_code == 200
    officer.login("PTG001", password)
    assert officer.get(path).status_code == 403
    assert admin.get(path).status_code == 403


def test_manual_recovery_is_single_use(app, student, tmp_path):
    t = submit(student).json
    with app.app_context(), write_tx() as c:
        task = hooks.claim(c, ticket_id=t["ticket_id"], version=t["version"], agent_id=6)
    # Use the CLI's standard private database name for this subprocess.
    from pathlib import Path
    import shutil

    target = tmp_path / "qdemic.sqlite3"
    shutil.copyfile(Path(app.config["DATABASE"]), target)
    cmd = [
        sys.executable,
        "-B",
        "-m",
        "backend",
        "recover-ai",
        "--assignment-id",
        str(task["assignment_id"]),
    ]
    env = dict(os.environ, QDEMIC_HOME=str(tmp_path))
    assert subprocess.run(cmd, env=env, capture_output=True).returncode == 0
    assert subprocess.run(cmd, env=env, capture_output=True).returncode != 0
    c = sqlite3.connect(target)
    assert c.execute("SELECT status FROM tickets").fetchone()[0] == "ESCALATED"
    assert c.execute("SELECT count(*) FROM assignments WHERE ended_at IS NULL").fetchone()[0] == 0
    assert (
        c.execute(
            "SELECT count(*) FROM notifications WHERE event_type='TICKET_ESCALATED'"
        ).fetchone()[0]
        == 1
    )
    c.close()


def test_core_imports_and_session_cannot_be_replaced_by_header(app):
    from pathlib import Path
    from backend.core import auth, db, audit, errors

    expected = Path(__file__).resolve().parents[2] / "backend" / "core"
    for module in (auth, db, audit, errors):
        assert Path(module.__file__).resolve().parent == expected
    client = app.test_client()
    csrf = client.get("/api/v1/csrf").json["csrf_token"]
    response = client.post(
        "/api/v1/tickets",
        json={"service_id": 31},
        headers={"X-Test-Login-Id": "MHS001", "X-CSRF-Token": csrf},
    )
    assert response.status_code == 401
    assert (
        client.post("/api/v1/tickets/1/claim", json={}, headers={"X-CSRF-Token": csrf}).status_code
        == 404
    )
