"""Real ticket integration, plus isolated tests for missing optional imports."""

import sys
from types import SimpleNamespace

import pytest
from flask import current_app

from backend import create_app
from backend.core import integration
from backend.core.db import get_db, write_tx
from .conftest import Client, assignment, ticket, uid


def test_blueprint_and_prefix_fixture(config, password, monkeypatch):
    app = create_app(config)
    assert not app.config["PARTIAL_MODE"]
    assert all(
        rule.rule.startswith("/api/v1/") and rule.rule.count("/api/v1") == 1
        for rule in app.url_map.iter_rules()
    )
    client = Client(app)
    client.login("MHS001", password)
    assert client.write("/tickets", {}, token="bad").status_code == 403
    r = client.write(
        "/tickets", {"service_id": 31, "description": "Uji", "form_data": {"semester": "Genap"}}
    )
    assert r.status_code == 201 and r.json["user_id"] == client.get("/me").json["user_id"]


def test_missing_and_broken_import(config, monkeypatch):
    monkeypatch.setitem(sys.modules, "backend.tickets", None)
    assert create_app(config).config["PARTIAL_MODE"]

    def broken(name):
        raise ModuleNotFoundError("missing internal dependency", name="dependency_inside_tickets")

    monkeypatch.setattr(integration, "import_module", broken)
    with pytest.raises(ModuleNotFoundError):
        create_app(config)


def test_scheduler_and_simulation_fixtures(app, admin, monkeypatch):
    calls = []

    def is_open(now):
        assert current_app.testing
        calls.append(now)
        return True

    with monkeypatch.context() as m:
        m.setitem(sys.modules, "backend.tickets.integration", None)
        assert integration.run_once(app) == {"skipped": "tickets"}
    app.config["ALGORITHM"] = False
    assert admin.write("/admin/simulations", {}).status_code == 503
    assert integration.run_once(app) == {"skipped": "algorithm"}
    algo = SimpleNamespace(
        simulate=lambda payload: {"demo": payload},
        is_open=is_open,
        select_next=lambda snapshot, now: None,
    )
    app.config.update(ALGORITHM=algo, RESPONDER=False)
    assert integration.run_once(app)["claimed_ticket_id"] is None and not calls
    app.config["RESPONDER"] = SimpleNamespace(answer=lambda payload: None)
    integration.run_once(app)
    assert calls[-1].utcoffset().total_seconds() == 25200
    assert admin.write("/admin/simulations", {"example": 1}).json == {"demo": {"example": 1}}


def test_deactivate_with_active_work(app, admin, monkeypatch):
    with app.app_context(), write_tx() as c:
        officer = uid(c, "PTG001")
        other = uid(c, "PTG002")
        tid = ticket(c, status="HUMAN_PROCESSING")
        assignment(c, tid, officer=officer)
    path = f"/admin/users/{officer}"
    with monkeypatch.context() as m:
        m.setitem(sys.modules, "backend.tickets.hooks", None)
        assert admin.patch(path, is_active=False).status_code == 503

    # Force a late database conflict in the real hook, after the assignment update.
    with app.app_context(), write_tx() as c:
        c.execute("""CREATE TRIGGER fail_release BEFORE INSERT ON notifications
                  BEGIN SELECT RAISE(ABORT,'INVALID_STATE'); END""")
    assert admin.patch(path, is_active=False).status_code == 409
    with app.app_context(), write_tx() as c:
        assert (
            c.execute("SELECT is_active FROM users WHERE user_id=?", (officer,)).fetchone()[0] == 1
        )
        assert c.execute("SELECT ended_at FROM assignments").fetchone()[0] is None
        assert c.execute("SELECT status,version FROM tickets").fetchone()[:] == (
            "HUMAN_PROCESSING",
            1,
        )
        c.execute("DROP TRIGGER fail_release")
    events = []

    def choose(snapshot, ticket_id):
        assert ticket_id == tid and officer not in {r["officer_id"] for r in snapshot["officers"]}
        assert snapshot["escalated_tickets"][0]["version"] == 2
        events.append("choose")
        return other

    app.config["ALGORITHM"] = SimpleNamespace(choose_officer=choose)
    assert admin.patch(path, is_active=False, reason="UNAVAILABLE").status_code == 200
    assert events == ["choose"]
    with app.app_context():
        c = get_db()
        assert (
            c.execute("SELECT officer_id FROM assignments WHERE ended_at IS NULL").fetchone()[0]
            == other
        )
        assert c.execute("SELECT version FROM tickets").fetchone()[0] == 3
        actions = [r[0] for r in c.execute("SELECT action FROM activity_logs ORDER BY log_id")]
        assert actions == ["OFFICER_RELEASED", "PATCH.users", "OFFICER_ASSIGNED"]
