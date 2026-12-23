import secrets

from backend.core.db import get_db, write_tx
from .conftest import Client, assignment, ticket, uid


def test_admin_account_and_deactivation(app, admin):
    password = secrets.token_urlsafe()
    account = {
        "role_code": "OFFICER",
        "login_id": "PTG007",
        "password": password,
        "display_name": "Uji",
        "program_code": "DEMO",
    }
    r = admin.write("/admin/users", account)
    assert r.status_code == 201 and "password_hash" not in r.json
    assert admin.write("/admin/users", account).status_code == 409
    assert admin.write("/admin/users", {**account, "password": ""}).status_code == 422
    assert "password_hash" not in admin.get("/admin/users").text
    officer = Client(app)
    assert officer.login("PTG007", password).status_code == 200
    path = "/admin/users/" + str(r.json["user_id"])
    assert admin.patch(path, is_active=False).status_code == 200
    assert officer.get("/me").status_code == 401
    assert officer.login("PTG007", password).status_code == 401
    assert admin.patch(path, is_active=True).status_code == 200
    assert officer.get("/me").status_code == 401
    assert admin.patch(path, role_code="ADMIN").status_code == 422
    assert admin.patch(path, password_hash=password).status_code == 422
    logs = admin.get("/admin/logs?actor_id=1")
    assert logs.json["total"] == 3 and password not in logs.text and "PTG007" not in logs.text


def test_agent_availability_and_busy_finish(app, admin):
    r = admin.write("/admin/agents", {"code": "T-4", "home_priority": "HIGH"})
    assert r.status_code == 201 and r.json["status"] == "AVAILABLE"
    assert admin.patch("/admin/agents/2", enabled=False).json["status"] == "INACTIVE"
    assert admin.patch("/admin/agents/2", enabled=True).json["status"] == "AVAILABLE"
    with app.app_context(), write_tx() as c:
        assignment(c, ticket(c, status="AI_PROCESSING"), agent=1)
        c.execute("UPDATE ai_agents SET status='BUSY' WHERE agent_id=1")
    updated = admin.patch("/admin/agents/1", enabled=False).json
    assert not updated["enabled"] and updated["status"] == "BUSY"
    with app.app_context(), write_tx() as c:
        assert c.execute("SELECT ended_at FROM assignments").fetchone()[0] is None
        c.execute("UPDATE assignments SET ended_at=assigned_at")
        c.execute("UPDATE ai_agents SET status='AVAILABLE' WHERE agent_id=1")
    assert admin.get("/agents").json["items"][0]["status"] == "INACTIVE"


def test_catalog_validation_and_versioning(app, password, admin):
    student = Client(app)
    student.login("MHS001", password)
    service = student.get("/services").json["items"][0]
    assert service["form_schema"][0]["key"] == "semester"
    assert admin.patch("/admin/services/31", form_schema=[{}]).status_code == 422
    assert admin.patch("/admin/services/31", spm_minutes=False).status_code == 422
    assert admin.patch("/admin/services/31", role_code="ADMIN").status_code == 422
    cat = admin.write("/admin/categories", {"name": "Demo"}).json["category_id"]
    clean = {k: v for k, v in service.items() if k not in ("service_id", "category_name")}
    new = admin.write("/admin/services", {**clean, "category_id": cat})
    assert new.status_code == 201 and student.get("/services").json["total"] == 5
    assert admin.patch(f"/admin/categories/{cat}", is_active=False).status_code == 200
    assert student.get("/services").json["total"] == 4
    assert admin.patch("/admin/services/32", is_active=False).status_code == 200
    assert student.get("/services").json["total"] == 3
    with app.app_context(), write_tx() as c:
        ticket(c)
    assert admin.patch("/admin/services/31", category_id=cat).status_code == 409
    r = admin.patch("/admin/knowledge-base/301", content="Revisi demo")
    assert r.status_code == 200 and r.json["kb_id"] != 301 and r.json["revision"] == 2
    assert admin.patch("/admin/knowledge-base/301", content="Lama").status_code == 409
    rows = admin.get("/admin/knowledge-base").json["items"]
    assert not rows[0]["is_active"] and rows[0]["content"] != rows[1]["content"]
    assert (
        admin.write(
            "/admin/knowledge-base",
            dict(service_id=31, title="Demo", source_ref="Uji", content="Contoh"),
        ).status_code
        == 201
    )


def test_schedule_holiday_intervals(admin):
    path = "/admin/operational-hours"
    r = admin.write(path, {"specific_date": "2026-12-22", "is_closed": True})
    assert r.status_code == 201 and r.json["opens_at"] is None
    assert (
        admin.write(
            path, {"specific_date": "2026-12-22", "opens_at": "10:00", "closes_at": "12:00"}
        ).status_code
        == 409
    )
    assert (
        admin.write(path, {"weekday": 1, "opens_at": "15:00", "closes_at": "17:00"}).status_code
        == 409
    )
    assert (
        admin.write(path, {"weekday": 1, "opens_at": "16:00", "closes_at": "17:00"}).status_code
        == 201
    )
    assert admin.patch(path + "/1", closes_at="16:30").status_code == 409
    assert admin.patch(path + "/2", is_closed=True).json["closes_at"] is None
    for data in [
        {"weekday": 0},
        {"specific_date": "2026-02-31", "is_closed": True},
        {"weekday": 1, "specific_date": "2026-02-28", "is_closed": True},
        {"weekday": 3, "opens_at": "25:00", "closes_at": "26:00"},
        {"weekday": 7, "is_closed": False},
    ]:
        assert admin.write(path, data).status_code == 422


def test_settings_and_pagination(app, admin):
    path = "/admin/settings"
    assert "counter:" not in admin.get(path).text
    assert admin.patch(path, ai_max_concurrency=2).json["ai_max_concurrency"] == 2
    for data in [
        {"counter:ticket:A": 88},
        {"counter:queue_entry": 123},
        {"api_key": "bad"},
        {"timezone": "UTC"},
        {"ai_max_concurrency": 0},
    ]:
        assert admin.patch(path, **data).status_code == 422
    with app.app_context():
        assert (
            get_db()
            .execute("SELECT setting_value FROM settings WHERE setting_key='counter:ticket:A'")
            .fetchone()[0]
            == "0"
        )
    r = admin.get("/admin/users?page=2&per_page=3")
    assert len(r.json["items"]) == 3 and r.json["page"] == 2 and r.json["total"] == 10
    assert admin.get("/admin/users?page=0").status_code == 422
    assert admin.patch("/admin/users/999", is_active=False).status_code == 404
