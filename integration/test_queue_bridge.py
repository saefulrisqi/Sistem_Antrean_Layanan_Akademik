"""Uji kontrak adapter terhadap snapshot kecil yang dapat direproduksi."""
from copy import deepcopy
from datetime import datetime

import pytest
import queue_bridge as q
from backend.core.errors import ApiError


def at(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=q.create_default_calendar().tz)


def ticket(i, priority="LOW", entered=at(18, 15)):
    return dict(ticket_id=i, ticket_number=f"C{i}", category_id=3, service_id=31,
                program_code="TI", current_priority=priority, initial_priority=priority,
                status="WAITING", version=2, created_at=entered.isoformat(),
                queue_entered_at=entered.isoformat(), aging_started_at=entered.isoformat(),
                entry_seq=i, estimated_wait=None)


@pytest.fixture()
def snap():
    return dict(
        operational_hours=[dict(weekday=i, opens_at="08:00", closes_at="16:00", is_closed=False)
                           for i in range(1, 6)],
        settings=dict(ai_max_concurrency=1),
        waiting_tickets=[ticket(2), ticket(1), ticket(3, "HIGH")],
        service_durations={31:dict(spm_minutes=8, recent_ai_minutes=[0, 2, 4])},
        ai_agents=[dict(agent_id=13, code="T-1", home_priority="HIGH", status="AVAILABLE",
                        enabled=True, active_assignment_id=None)],
    )


def test_order_and_version(snap):
    original = deepcopy(snap)
    now = at(21, 9, 59)
    rows = q.describe_queue(snap, now)
    assert [r["ticket_id"] for r in rows] == [3, 1, 2]
    assert [r["estimated_wait"] for r in rows] == [0, 3, 6]
    assert rows[1]["current_priority"] == "LOW"
    assert q.select_next(snap, now) == dict(ticket_id=3, version=2, agent_id=13)
    assert snap == original


def test_working_minutes(snap):
    assert q.select_next(snap, at(19, 10)) is None
    assert q.select_next(snap, at(18, 16)) is None
    assert q.is_open(at(21, 8))
    assert not q.is_open(at(20, 8))
    changes = q.queue_updates(snap, at(21, 10))
    promotion = next(r for r in changes if r["ticket_id"] == 1)
    assert promotion["update"]["current_priority"] == "MEDIUM"
    assert promotion["update"]["aging_started_at"] == at(21, 10).isoformat()
    assert promotion["version"] == 2
    assert q.describe_queue(snap, at(21, 13))[1]["current_priority"] == "HIGH"
    snap["operational_hours"].append(dict(weekday=None, specific_date="2026-12-21", is_closed=True))
    assert q.select_next(snap, at(21, 13)) is None
    assert q.describe_queue(snap, at(21, 13))[1]["current_priority"] == "LOW"


def test_no_capacity(snap):
    snap["ai_agents"][0].update(status="BUSY", active_assignment_id=42, active_ticket_id=10,
                                active_service_id=31, active_started_at=at(21, 8).isoformat())
    assert q.select_next(snap, at(21, 8)) is None
    assert q.describe_queue(snap, at(21, 8))[0]["estimated_wait"] == 3
    snap["ai_agents"] = []
    assert q.describe_queue(snap, at(21, 8))[0]["estimated_wait"] is None


def test_officer(snap):
    snap["escalated_tickets"] = [dict(ticket_id=4, ticket_number="A4", service_id=31,
        current_priority="HIGH", status="ESCALATED", version=3, program_code="TI",
        created_at=at(21, 8).isoformat())]
    snap["officers"] = [dict(officer_id=i, program_code=program, is_active=active,
                              open_assignments_count=count, last_assigned_at=None)
                        for i, program, active, count in [
                            (1, "TI", True, 3), (2, "SI", True, 0),
                            (3, "TI", False, 0), (4, "TI", True, 1)]]
    assert q.choose_officer(snap, 4) == 4
    snap["officers"] = []
    assert q.choose_officer(snap, 4) is None


def test_simulate():
    assert {"fifo", "priority_queue", "charts"} <= q.simulate({}).keys()
    with pytest.raises(ApiError) as err:
        q.simulate({"tickets": []})
    assert err.value.status == 422


def test_home_priority_and_help(snap):
    snap["ai_agents"][0].update(home_priority="LOW", code="R-1")
    now = at(21, 8)
    assert q.select_next(snap, now)["ticket_id"] == 1
    snap["waiting_tickets"] = [ticket(3, "HIGH")]
    assert q.select_next(snap, now)["ticket_id"] == 3


def test_calendar_database():
    from flask import Flask

    app = Flask(__name__)
    app.config["DATABASE"] = ":memory:"
    with app.app_context():
        db = q.get_db()
        db.execute("CREATE TABLE operational_hours(weekday, specific_date, opens_at, closes_at, is_closed)")
        db.execute("INSERT INTO operational_hours VALUES(7, NULL, '09:00', '12:00', 0)")
        assert q.is_open(at(20, 9))
        assert not q.is_open(at(20, 12))
        db.execute("INSERT INTO operational_hours VALUES(NULL, '2026-12-20', NULL, NULL, 1)")
        assert not q.is_open(at(20, 9))
        db.close()


def test_no_unnecessary_updates(snap):
    snap["waiting_tickets"] = [dict(ticket(1), estimated_wait=0)]
    assert q.queue_updates(snap, at(21, 8)) == []


def test_finite_schedule(snap):
    snap["operational_hours"] = [dict(weekday=None, specific_date="2026-12-21",
                                     opens_at="08:00", closes_at="08:30", is_closed=False)]
    assert q.select_next(snap, at(21, 8))["ticket_id"] == 3
    assert q.describe_queue(snap, at(21, 8))[1]["current_priority"] == "LOW"
