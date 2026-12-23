"""All clients use the production factory, migration, session and CSRF checks."""

import os
import secrets
import shutil
import threading
from typing import Any
from unittest.mock import patch

import pytest

from backend import create_app
from backend.core.db import write_tx
from database.seed import seed_demo


@pytest.fixture(scope="session")
def demo(tmp_path_factory):
    folder = tmp_path_factory.mktemp("ticket-template")
    path = folder / "demo.sqlite3"
    password = secrets.token_urlsafe()
    app = create_app({"TESTING": True, "DATABASE": path, "UPLOAD_FOLDER": folder / "uploads"})
    with app.app_context(), patch.dict(os.environ, DEMO_PASSWORD=password):
        seed_demo()
        # Active reference for another service and inactive reference for 31.
        with write_tx() as conn:
            conn.executemany(
                """INSERT INTO knowledge_base VALUES
                (?,?,'Uji',?,'Uji',NULL,1,?)""",
                [(302, 32, "REF-302", 1), (303, 31, "REF-303", 0)],
            )
    return path, password


@pytest.fixture
def upload_dir(tmp_path):
    return tmp_path / "private"


@pytest.fixture
def app(tmp_path, upload_dir, demo):
    path, password = demo
    db = tmp_path / "demo.sqlite3"
    shutil.copyfile(path, db)
    app = create_app(
        {
            "TESTING": True,
            "DATABASE": db,
            "UPLOAD_FOLDER": upload_dir,
            "ALGORITHM": False,
            "RESPONDER": False,
        }
    )
    assert not app.config["PARTIAL_MODE"]
    app.test_password = password
    return app


@pytest.fixture
def client(app):
    return app.test_client()


def auth_headers(client, login_id):
    def token():
        return {"X-CSRF-Token": client.get("/api/v1/csrf").json["csrf_token"]}

    if getattr(client, "logged_in_as", None) != login_id:
        response = client.post(
            "/api/v1/session",
            json={"login_id": login_id, "password": client.application.test_password},
            headers=token(),
        )
        assert response.status_code == 200 and response.json["login_id"] == login_id
        client.logged_in_as = login_id
    return token()


def run_concurrent_threads(tasks):
    """Jalankan list callable secara serentak menggunakan Barrier dan kembalikan hasilnya."""
    barrier = threading.Barrier(len(tasks))
    results: list[Any] = [None] * len(tasks)
    errors: list[BaseException | None] = [None] * len(tasks)

    def _runner(idx: int, fn):
        try:
            barrier.wait(timeout=5)
            results[idx] = fn()
        except BaseException as exc:  # noqa: BLE001
            errors[idx] = exc

    threads = [threading.Thread(target=_runner, args=(i, fn)) for i, fn in enumerate(tasks)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)

    return results, errors
