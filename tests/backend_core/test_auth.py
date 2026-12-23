import secrets

import pytest

from backend.core.db import write_tx
from .conftest import API, Client, ticket


@pytest.mark.parametrize(
    "login,role,allowed",
    [
        ("MHS001", "STUDENT", [31, 32, 33, 34]),
        ("DSN001", "LECTURER", [41, 42, 43]),
        ("PTG001", "OFFICER", []),
        ("ADM001", "ADMIN", []),
    ],
)
def test_authentication_all_roles(app, password, login, role, allowed):
    client = Client(app)
    assert client.get("/me").status_code == 401
    assert client.login("", password).status_code == 422
    assert client.login(login, " ").status_code == 422
    assert client.login(login, password + "bad").status_code == 401
    csrf = client.csrf()
    response = client.login(login, password)
    assert response.status_code == 200 and response.json["role_code"] == role
    assert "HttpOnly" in response.headers["Set-Cookie"]
    assert "password_hash" not in response.json
    assert csrf != client.csrf()
    me = client.get("/me").json
    assert me["role_code"] == role and me["active_count"] == 0 and me["program_code"] == "DEMO"
    assert me["quota_limit"] == (3 if allowed else 0)
    services = client.get("/services")
    if allowed:
        assert [s["service_id"] for s in services.json["items"]] == allowed
        assert client.get("/agents").status_code == 403
    else:
        assert services.status_code == 403
        assert client.get("/agents").json["total"] == 7
    if role != "ADMIN":
        for path in (
            "reports",
            "users",
            "settings",
            "logs",
            "agents",
            "categories",
            "services",
            "operational-hours",
            "knowledge-base",
        ):
            assert client.get("/admin/" + path).status_code == 403
        assert client.write("/admin/simulations", {}).status_code == 403
        assert client.patch("/admin/settings", ai_max_concurrency=3).status_code == 403
    new = secrets.token_urlsafe()
    assert client.patch("/me/password", old_password=new, new_password=password).status_code == 401
    assert client.patch("/me/password", old_password=password, new_password="").status_code == 422
    token = client.csrf()
    assert client.patch("/me/password", old_password=password, new_password=new).status_code == 204
    assert client.csrf() != token
    assert client.get("/me").status_code == 200
    key = app.config["SESSION_COOKIE_NAME"]
    previous = client.http.get_cookie(key)
    assert client.write("/session", method="DELETE").status_code == 204
    assert client.get("/me").status_code == 401
    client.http.set_cookie(key, previous.value)
    assert client.get("/me").status_code == 401
    assert client.login(login, password).status_code == 401
    assert client.login(login, new).status_code == 200


def test_csrf_global_and_json_errors(app, password):
    client = Client(app)
    original = client.csrf()
    assert (
        client.http.post(
            API + "/session", json={"login_id": "MHS001", "password": password}
        ).status_code
        == 403
    )
    assert client.login("MHS001", password).status_code == 200
    for method in ("POST", "PATCH", "PUT", "DELETE"):
        r = client.write("/session", {}, method, original)
        assert r.status_code == 403 and r.json["error"]["code"] == "CSRF_INVALID"
    assert client.get("/nonexistent").json["error"]["code"] == "NOT_FOUND"
    assert client.get("/session").status_code == 405
    assert client.write("/session", []).status_code == 422


def test_me_counts_from_database(app, password):
    client = Client(app)
    client.login("MHS001", password)
    with app.app_context(), write_tx() as c:
        ticket(c, status="AI_RESPONDED")
        ticket(c, 2, 32, "ESCALATED")
        ticket(c, 3, 33, "CANCELLED")
        ticket(c, 4, 34, "COMPLETED")
        ticket(c, 5, user="MHS002")
    assert client.get("/me").json["active_count"] == 2
    with app.app_context(), write_tx() as c:
        c.execute("UPDATE tickets SET status='COMPLETED',version=2 WHERE status='AI_RESPONDED'")
    assert client.get("/me").json["active_count"] == 1
