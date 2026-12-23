"""Only runs with the actual Antigravity package, never a replacement blueprint."""

import pytest

from backend.core.db import write_tx
from .conftest import Client, uid


def test_registered_routes(app):
    assert not app.config["PARTIAL_MODE"]
    rules = list(app.url_map.iter_rules())
    assert all(r.rule.startswith("/api/v1/") and r.rule.count("/api/v1") == 1 for r in rules)
    adapter = app.url_map.bind("localhost")
    routes = {
        "GET": "csrf me agents services tickets tickets/1 attachments/1 tickets/1/messages notifications officer/tickets admin/queue admin/reports admin/logs admin/settings",
        "POST": "session tickets tickets/1/attachments tickets/1/messages admin/simulations",
        "PATCH": "me/password tickets/1 notifications/1 admin/settings",
        "DELETE": "session",
        "PUT": "tickets/1/rating",
    }
    for resource in (
        "users",
        "agents",
        "services",
        "categories",
        "knowledge-base",
        "operational-hours",
    ):
        for method in ("GET", "POST"):
            routes[method] += " admin/" + resource
        routes["PATCH"] += " admin/" + resource + "/1"
    for action in "cancel resolve escalate accept transfer complete reopen priority".split():
        routes["POST"] += " tickets/1/" + action
    assert sum(len(paths.split()) for paths in routes.values()) == 51
    registered = [(r.rule, m) for r in rules for m in r.methods - {"HEAD", "OPTIONS"}]
    assert len(set(registered)) == len(registered) == 51
    for method, paths in routes.items():
        for path in paths.split():
            adapter.match("/api/v1/" + path, method=method)


@pytest.mark.parametrize("human", [False, True], ids=["resolve", "escalate_complete"])
def test_merged_flow(app, password, human):
    from backend.tickets import hooks

    student = Client(app)
    assert student.login("MHS001", password).status_code == 200
    created = student.write(
        "/tickets",
        {
            "service_id": 31,
            "description": "Jadwal kelas contoh?",
            "form_data": {"semester": "Ganjil"},
        },
    )
    assert created.status_code == 201
    tid = created.json["ticket_id"]
    base = f"/tickets/{tid}"
    # Fixed test selections and response. Use the real persistence hooks, with
    # no network and separate transactions on each side of the response.
    with app.app_context(), write_tx() as conn:
        aid = conn.execute("SELECT agent_id FROM ai_agents WHERE code='R-1'").fetchone()[0]
        claimed = hooks.claim(conn, ticket_id=tid, version=created.json["version"], agent_id=aid)
    with app.app_context(), write_tx() as conn:
        hooks.finish_ai(
            conn,
            assignment_id=claimed["assignment_id"],
            result={
                "kind": "TEMPLATE",
                "kb_id": 301,
                "body": "Buka menu Kelas Demo, lalu pilih Jadwal.",
            },
        )
    current = student.get(base).json
    assert current["status"] == "AI_RESPONDED" and student.get("/me").json["active_count"] == 1
    if human:
        escalated = student.write(
            base + "/escalate", {"version": current["version"], "reason": "Uji"}
        )
        assert escalated.json["status"] == "ESCALATED"
        with app.app_context(), write_tx() as conn:
            hooks.assign_officer(
                conn,
                ticket_id=tid,
                version=escalated.json["version"],
                officer_id=uid(conn, "PTG001"),
            )
        officer = Client(app)
        assert officer.login("PTG001", password).status_code == 200
        offered = officer.get(base).json
        accepted = officer.write(base + "/accept", {"version": offered["version"]})
        assert accepted.json["status"] == "HUMAN_PROCESSING"
        done = officer.write(
            base + "/complete", {"version": accepted.json["version"], "summary": "Uji selesai."}
        )
    else:
        done = student.write(base + "/resolve", {"version": current["version"]})
    assert done.status_code == 200 and done.json["status"] == "COMPLETED"
    assert done.json["ticket_number"] == created.json["ticket_number"]
    assert student.get("/me").json["active_count"] == 0
