import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from backend import create_app
from backend.core.audit import log_event
from backend.core.db import COUNTERS, get_db, migrate, next_counter, write_tx
from database.seed import seed_demo
from .conftest import STAMP, assignment, ticket, uid


def test_fresh_database(tmp_path, monkeypatch, password):
    monkeypatch.setenv("QDEMIC_HOME", str(tmp_path))
    monkeypatch.delenv("DEMO_PASSWORD", raising=False)
    app = create_app({"TESTING": True})
    with app.app_context():
        migrate()
        c = get_db()
        assert c is get_db() and c.row_factory == sqlite3.Row
        assert c.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert c.execute("PRAGMA user_version").fetchone()[0] == 2
        assert (
            c.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0] == 16
        )
        with pytest.raises(ValueError):
            seed_demo()
        monkeypatch.setenv("DEMO_PASSWORD", password)
        seed_demo()
        hashes = dict(c.execute("SELECT login_id,password_hash FROM users"))
        assert len(hashes) == 10 and len(set(hashes.values())) == 10
        assert all(password not in h for h in hashes.values())
        c.execute("UPDATE users SET display_name='Uji' WHERE login_id='ADM001'")
        c.execute("UPDATE ai_agents SET enabled=0 WHERE code='R-1'")
        c.execute("UPDATE services SET spm_minutes=90 WHERE service_id=31")
        ticket(c, num=12)
        c.execute("INSERT INTO queues VALUES (1,?,?,25,NULL)", (STAMP, STAMP))
        monkeypatch.setenv("DEMO_PASSWORD", password + "x")
        seed_demo()
        assert hashes == dict(c.execute("SELECT login_id,password_hash FROM users"))
        assert (
            c.execute("SELECT display_name FROM users WHERE login_id='ADM001'").fetchone()[0]
            == "Uji"
        )
        assert c.execute("SELECT enabled FROM ai_agents WHERE code='R-1'").fetchone()[0] == 0
        assert c.execute("SELECT spm_minutes FROM services WHERE service_id=31").fetchone()[0] == 90
        for table, n in {
            "roles": 4,
            "users": 10,
            "services": 7,
            "ai_agents": 7,
            "operational_hours": 5,
            "knowledge_base": 1,
        }.items():
            assert c.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == n
        with write_tx() as tx:
            assert next_counter(tx, "counter:ticket:C") == 13
            assert next_counter(tx, "counter:queue_entry") == 26
        assert not c.execute("PRAGMA foreign_key_check").fetchall()
        assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_restart_rollback_and_audit(app, config):
    with app.app_context():
        with pytest.raises(RuntimeError, match="bersarang"), write_tx() as c:
            next_counter(c, COUNTERS[0])
            log_event(c, actor_id=None, ticket_id=None, action="TEST", changes={})
            with write_tx():
                pass
        assert not get_db().in_transaction
        assert not get_db().execute("SELECT * FROM activity_logs").fetchall()
        with write_tx() as c:
            assert [next_counter(c, k) for k in COUNTERS] == [1] * 4
            with pytest.raises(ValueError):
                next_counter(c, "timezone")
            log_event(
                c,
                actor_id=None,
                ticket_id=None,
                action="TEST",
                changes={
                    "body": "private",
                    "login_id": "private",
                    "password": "private",
                    "reason": "private",
                    "status": "WAITING",
                    "version": 1,
                },
            )
    with create_app(config).app_context(), write_tx() as c:
        assert [next_counter(c, k) for k in COUNTERS] == [2] * 4
        assert json.loads(c.execute("SELECT changes FROM activity_logs").fetchone()[0]) == {
            "status": "WAITING",
            "version": 1,
            "reason": "OTHER",
        }


def test_concurrent_quota_and_sequence(app):
    with app.app_context(), write_tx() as c:
        ticket(c)
        ticket(c, 2, 32, "AI_RESPONDED")

    def submit(i):
        with app.app_context():
            with write_tx() as c:
                value = next_counter(c, COUNTERS[0])
            try:
                with write_tx() as c:
                    ticket(c, num=i, service=30 + i)
            except sqlite3.IntegrityError as exc:
                return value, str(exc)
            return value, "ok"

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(submit, [3, 4]))
    assert sorted(n for n, _ in results) == [1, 2]
    assert sorted(msg for _, msg in results) == ["QUOTA_FULL", "ok"]


def test_active_duplicate_quota_reopen_and_version(app):
    with app.app_context(), write_tx() as c:
        a = ticket(c, status="AI_RESPONDED")
        with pytest.raises(sqlite3.IntegrityError):
            ticket(c, 2)
        with pytest.raises(sqlite3.IntegrityError):
            ticket(c, 1, 32)
        with pytest.raises(sqlite3.IntegrityError, match="STALE_VERSION"):
            c.execute("UPDATE tickets SET status='COMPLETED'")
        c.execute("UPDATE tickets SET status='COMPLETED',version=2")
        ticket(c, 2, 32, "ESCALATED")
        ticket(c, 3, 33, "HUMAN_PROCESSING")
        ticket(c, 4, 34, "AI_PROCESSING")
        with pytest.raises(sqlite3.IntegrityError, match="QUOTA_FULL"):
            c.execute("UPDATE tickets SET status='ESCALATED',version=3 WHERE ticket_id=?", (a,))
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("UPDATE tickets SET ticket_number='C100'")
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("UPDATE services SET role_code='LECTURER' WHERE service_id=31")
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("UPDATE tickets SET form_data='[]'")


def test_assignment_and_message_integrity(app):
    with app.app_context(), write_tx() as c:
        first = ticket(c)
        second = ticket(c, 2, 32)
        agent = assignment(c, first, agent=1)
        officer = uid(c, "PTG001")
        for tid, kwargs in [
            (first, {"agent": 2}),
            (second, {"agent": 1}),
            (second, {}),
            (second, {"agent": 2, "officer": officer}),
            (second, {"officer": uid(c, "ADM001")}),
        ]:
            with pytest.raises(sqlite3.IntegrityError):
                assignment(c, tid, **kwargs)

        def answer(tid, source):
            c.execute(
                """INSERT INTO messages(ticket_id,assignment_id,kb_id,source,body,created_at)
                VALUES (?,?,301,?,'uji',?)""",
                (tid, agent, source, STAMP),
            )

        with pytest.raises(sqlite3.IntegrityError):
            answer(second, "AI")
        answer(first, "AI")
        with pytest.raises(sqlite3.IntegrityError):
            answer(first, "TEMPLATE")
        c.execute("UPDATE assignments SET ended_at=?", (STAMP,))
        assignment(c, first, officer=officer)
        assignment(c, second, officer=officer)
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("INSERT INTO ratings VALUES (?,?,5,NULL,?)", (first, uid(c, "MHS002"), STAMP))
