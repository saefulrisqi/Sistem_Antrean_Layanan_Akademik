"""Exercise a bound HTTP port, real sessions, SQLite and real tickets hooks."""

import json
from http.cookiejar import CookieJar
from threading import Thread
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener

import pytest
from werkzeug.serving import make_server

from backend.core.db import get_db
from backend.core.integration import run_once


class Browser:
    def __init__(self, url):
        self.base = url
        self.opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))
        self.csrf = None

    def call(self, method, path, data=None, expected=200):
        headers = {}
        if self.csrf and method != "GET":
            headers["X-CSRF-Token"] = self.csrf
        body = None
        if data is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(data).encode()
        req = Request(self.base + path, body, headers, method=method)
        try:
            response = self.opener.open(req, timeout=10)
        except HTTPError as exc:
            response = exc
        with response:
            raw = response.read()
            assert response.status == expected, (method, path, response.status)
            assert b"password_hash" not in raw and b"storage_key" not in raw
            if expected >= 400:
                assert set(json.loads(raw)["error"]) == {"code", "message"}
            return json.loads(raw) if raw else None

    def get(self, path, expected=200):
        return self.call("GET", path, expected=expected)

    def login(self, login, password):
        self.csrf = self.get("/csrf")["csrf_token"]
        user = self.call("POST", "/session", {"login_id": login, "password": password})
        fresh = self.get("/csrf")["csrf_token"]
        assert fresh != self.csrf
        self.csrf = fresh
        assert self.get("/me")["user_id"] == user["user_id"]
        return user

    def submit(self, sid, expected=201):
        return self.call(
            "POST",
            "/tickets",
            {
                "description": "Jadwal demo",
                "service_id": sid,
                "form_data": {"semester": "Ganjil"} if sid == 31 else {},
            },
            expected,
        )

    def action(self, ticket, name, expected=200, **fields):
        return self.call(
            "POST",
            f"/tickets/{ticket['ticket_id']}/{name}",
            {"version": ticket["version"], **fields},
            expected,
        )


@pytest.fixture
def server(app):
    # Use an ephemeral loopback socket, never the developer's server or data.
    http = make_server("127.0.0.1", 0, app, threaded=True)
    thread = Thread(target=http.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{http.server_port}/api/v1"
    finally:
        http.shutdown()
        thread.join(5)
        http.server_close()
        assert not thread.is_alive()


def adapters(app, officer):
    def select(snapshot, now):
        if not snapshot["waiting_tickets"]:
            return None
        first = snapshot["waiting_tickets"][0]
        return {"ticket_id": first["ticket_id"], "version": first["version"], "agent_id": 6}

    def answer(payload):
        assert not get_db().in_transaction
        source = payload["knowledge_base"][0]
        return {"kind": "TEMPLATE", "kb_id": source["kb_id"], "body": source["answer_template"]}

    app.config.update(
        ALGORITHM=SimpleNamespace(
            is_open=lambda now: True,
            select_next=select,
            choose_officer=lambda snapshot, tid: officer,
        ),
        RESPONDER=SimpleNamespace(answer=answer),
    )


def test_http_four_roles_quota_edit_cancel_transfer_complete(app, server, password):
    student, lecturer, first, second, admin = [Browser(server) for _ in range(5)]
    student.call("POST", "/session", {"login_id": "MHS001", "password": password}, 403)
    assert student.login("MHS001", password)["role_code"] == "STUDENT"
    assert lecturer.login("DSN001", password)["role_code"] == "LECTURER"
    a = first.login("PTG001", password)
    b = second.login("PTG002", password)
    assert a["role_code"] == b["role_code"] == "OFFICER"
    assert admin.login("ADM001", password)["role_code"] == "ADMIN"
    assert [t["service_id"] for t in lecturer.get("/services")["items"]] == [41, 42, 43]
    lecturer.submit(31, 403)
    lecturer.action(lecturer.submit(41), "cancel")
    student.get("/admin/users", 403)
    student.call("POST", "/tickets", {"service_id": 31, "description": "Tanpa semester"}, 422)
    t = student.submit(31)
    path = f"/tickets/{t['ticket_id']}"
    lecturer.get(path, 403)
    edited = student.call(
        "PATCH",
        path,
        {"version": 1, "description": "Jadwal demo terbaru", "form_data": {"semester": "Genap"}},
    )
    assert edited["version"] == 2 and t["ticket_number"] == edited["ticket_number"]
    assert student.action(t, "cancel", 409)["error"]["code"] == "STALE_VERSION"
    t2 = student.submit(32)
    t3 = student.submit(33)
    assert student.submit(34, 409)["error"]["code"] == "QUOTA_FULL"
    assert student.submit(31, 409)["error"]["code"] == "DUPLICATE_SERVICE"
    assert student.action(t2, "cancel")["status"] == "CANCELLED"
    student.action(t3, "cancel")
    assert student.get("/me")["active_count"] == 1
    adapters(app, a["user_id"])
    assert run_once(app)["ai_outcome"] == "AI_RESPONDED"
    answered = student.get(path)
    assert student.get("/me")["active_count"] == 1
    assert student.action(answered, "escalate", reason="Perlu bantuan")["status"] == "ESCALATED"
    assert run_once(app)["officer_assignments"] == [
        {"ticket_id": t["ticket_id"], "officer_id": a["user_id"]}
    ]
    offered = first.get(path)
    second.action(offered, "accept", 403)
    working = first.action(offered, "accept")
    first.call("POST", path + "/messages", {"body": "Pesan petugas"}, 201)
    student.call("POST", path + "/messages", {"body": "Balasan pemohon"}, 201)
    transferred = first.action(
        working, "transfer", officer_id=b["user_id"], reason="Pergantian tugas"
    )
    first.get(path, 403)
    first.get(path + "/messages", 403)
    first.action(transferred, "complete", 403, summary="Ditolak")
    assert second.get(path + "/messages")["total"] == 3
    done = second.action(transferred, "complete", summary="Selesai diperiksa")
    assert done["status"] == "COMPLETED" and done["ticket_number"] == t["ticket_number"]
    second.get(path, 403)
    assert student.get("/me")["active_count"] == 0
    assert student.call("PUT", path + "/rating", {"score": 5})["score"] == 5
    assert student.get(path + "/messages")["total"] == 4
    assert admin.get("/admin/reports")["by_status"]["COMPLETED"] == 1
    history = student.get(path)["status_history"]
    assert history[-1]["changes"]["to_version"] == done["version"]
    assert student.action(done, "reopen", reason="Uji buka kembali")["status"] == "ESCALATED"
    student.call("DELETE", "/session", expected=204)
    student.get("/me", 401)


def test_http_release_active_and_pending_and_reassign(app, server, password):
    student, admin, first, second = [Browser(server) for _ in range(4)]
    student.login("MHS001", password)
    admin.login("ADM001", password)
    old = first.login("PTG001", password)["user_id"]
    new = second.login("PTG002", password)["user_id"]
    adapters(app, old)
    tickets = []
    for sid in (33, 32):
        t = student.submit(sid)
        result = run_once(app)
        assert result["ai_outcome"] == "ESCALATED"
        tickets.append(f"/tickets/{t['ticket_id']}")
    first.action(first.get(tickets[0]), "accept")
    before = [student.get(p) for p in tickets]
    adapters(app, new)
    assert not admin.call(
        "PATCH", f"/admin/users/{old}", {"is_active": False, "reason": "UNAVAILABLE"}
    )["is_active"]
    first.get("/me", 401)
    assert student.get("/me")["active_count"] == 2
    for i, path in enumerate(tickets):
        updated = second.get(path)
        assert updated["assigned_officer"] == new and updated["status"] == "ESCALATED"
        assert updated["version"] == before[i]["version"] + 2
        assert updated["ticket_number"] == before[i]["ticket_number"]
        assert [e["action"] for e in updated["status_history"][-2:]] == [
            "OFFICER_RELEASED",
            "OFFICER_ASSIGNED",
        ]
    assert (
        sum(n["event_type"] == "OFFICER_RELEASED" for n in student.get("/notifications")["items"])
        == 2
    )
    with app.app_context():
        c = get_db()
        assert not c.execute("PRAGMA foreign_key_check").fetchall()
        assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert (
            c.execute(
                "SELECT count(*) FROM assignments WHERE ended_at IS NULL AND officer_id=?", (old,)
            ).fetchone()[0]
            == 0
        )


def test_http_resolve_and_csrf_replay(app, server, password):
    student = Browser(server)
    student.login("MHS001", password)
    t = student.submit(31)
    adapters(app, None)
    assert run_once(app)["ai_outcome"] == "AI_RESPONDED"
    answered = student.get(f"/tickets/{t['ticket_id']}")
    real = student.csrf
    student.csrf = "invalid"
    student.action(answered, "resolve", 403)
    student.csrf = real
    assert student.get("/me")["active_count"] == 1
    assert student.action(answered, "resolve")["status"] == "COMPLETED"
    student.action(answered, "resolve", 409)
    assert student.get("/me")["active_count"] == 0
