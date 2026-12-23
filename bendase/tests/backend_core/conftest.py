import os
import secrets
import shutil
from unittest.mock import patch

import pytest

from backend import create_app
from database.seed import seed_demo

API = "/api/v1"


@pytest.fixture(scope="session")
def password():
    return secrets.token_urlsafe()


@pytest.fixture(scope="session")
def template(tmp_path_factory, password):
    folder = tmp_path_factory.mktemp("demo")
    path = folder / "sample.sqlite"
    app = create_app({"TESTING": True, "DATABASE": path, "UPLOAD_FOLDER": folder / "uploads"})
    with patch.dict(os.environ, DEMO_PASSWORD=password), app.app_context():
        seed_demo()
    return path


@pytest.fixture()
def config(tmp_path, template):
    path = tmp_path / "test.sqlite"
    shutil.copyfile(template, path)
    return {"DATABASE": path, "UPLOAD_FOLDER": tmp_path / "private", "TESTING": True}


@pytest.fixture()
def app(config):
    return create_app(config)


class Client:
    def __init__(self, app):
        self.http = app.test_client()

    def get(self, path):
        return self.http.get(API + path)

    def csrf(self):
        return self.get("/csrf").json["csrf_token"]

    def write(self, path, payload=None, method="POST", token=None):
        return self.http.open(
            API + path,
            method=method,
            json=payload,
            headers={"X-CSRF-Token": self.csrf() if token is None else token},
        )

    def login(self, login_id, password):
        return self.write("/session", {"login_id": login_id, "password": password})

    def patch(self, path, **data):
        return self.write(path, data, "PATCH")


@pytest.fixture()
def admin(app, password):
    client = Client(app)
    assert client.login("ADM001", password).status_code == 200
    return client


def uid(c, login):
    return c.execute("SELECT user_id FROM users WHERE login_id=?", (login,)).fetchone()[0]


STAMP = "2026-12-21T10:00:00+07:00"


def ticket(
    c,
    num=1,
    service=31,
    status="WAITING",
    user="MHS001",
    created=STAMP,
    started=None,
    completed=None,
):
    return c.execute(
        """INSERT INTO tickets
        (ticket_number,user_id,service_id,program_code,description,form_data,initial_priority,current_priority,
        status,created_at,started_at,completed_at) VALUES (?,?,?,'DEMO','uji','{}','LOW','LOW',?,?,?,?)""",
        (f"C{num:03}", uid(c, user), service, status, created, started, completed),
    ).lastrowid


def assignment(c, tid, *, officer=None, agent=None, start=None, end=None):
    return c.execute(
        """INSERT INTO assignments(ticket_id,officer_id,agent_id,assigned_at,started_at,ended_at)
        VALUES (?,?,?,?,?,?)""",
        (tid, officer, agent, STAMP, start, end),
    ).lastrowid
