from io import BytesIO

from openpyxl import load_workbook
from pypdf import PdfReader

from backend.core.audit import log_event
from backend.core.db import write_tx
from .conftest import STAMP, assignment, ticket, uid


def test_period_and_all_report_values(app, admin):
    with app.app_context(), write_tx() as c:
        tid = ticket(
            c,
            status="COMPLETED",
            created="2026-12-20T17:00:00+00:00",
            started="2026-12-21T00:05:00+07:00",
            completed="2026-12-21T02:00:00+07:00",
        )
        assignment(
            c, tid, agent=1, start="2026-12-21T00:05:00+07:00", end="2026-12-21T00:11:00+07:00"
        )
        assignment(
            c,
            tid,
            officer=uid(c, "PTG001"),
            start="2026-12-21T01:56:00+07:00",
            end="2026-12-21T02:00:00+07:00",
        )
        ticket(c, 2, 32, "AI_RESPONDED", created="2026-12-21T23:59:59+07:00")
        ticket(c, 3, 33, "CANCELLED", created="2026-12-22T00:00:00+07:00")
        ticket(c, 4, 34, "COMPLETED", created="2026-12-20T23:59:59+07:00")
        log_event(
            c,
            actor_id=1,
            ticket_id=tid,
            action="TEST",
            changes={"status": "COMPLETED", "description": "private"},
        )
        c.execute("UPDATE activity_logs SET created_at=?", (STAMP,))
    query = "?from=2026-12-21&to=2026-12-21"
    path = "/admin/reports" + query + "&format="
    data = admin.get(path + "json").json
    assert data["total"] == 2 and data["active"] == 1
    assert data["by_status"]["AI_RESPONDED"] == data["by_status"]["COMPLETED"] == 1
    assert (
        data["avg_wait_minutes"] == 5
        and data["avg_work_minutes"] == 10
        and data["avg_close_minutes"] == 120
    )
    assert data["spm_met"] == 1 and data["spm_exceeded"] == 0
    flattened = {}
    for key, value in data.items():
        if type(value) is dict:
            flattened.update({f"{key}.{k}": v for k, v in value.items()})
        else:
            flattened[key] = value
    workbook = load_workbook(BytesIO(admin.get(path + "xlsx").data))
    assert dict(list(workbook.active.values)[1:]) == flattened
    text = PdfReader(BytesIO(admin.get(path + "pdf").data)).pages[0].extract_text()
    assert "private" not in text and "MHS001" not in text
    tokens = " ".join(text.strip().splitlines()[2:]).split()
    assert len(tokens) == 2 * len(flattened)
    assert dict(zip(tokens[::2], tokens[1::2])) == {k: str(v) for k, v in flattened.items()}
    assert admin.get("/admin/reports?from=2026-12-23").json["total"] == 0
    logs = admin.get("/admin/logs" + query + f"&actor_id=1&ticket_id={tid}")
    assert logs.json["total"] == 1 and "private" not in logs.text
    assert admin.get("/admin/logs?to=2026-12-20").json["total"] == 0
    for suffix in (
        "?from=2026-12-32",
        "?to=invalid",
        "?from=2026-12-22&to=2026-12-21",
        "?format=doc",
    ):
        assert admin.get("/admin/reports" + suffix).status_code == 422
