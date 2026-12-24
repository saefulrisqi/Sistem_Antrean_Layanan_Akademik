"""Tambahan tampilan untuk respons yang sudah diotorisasi oleh backend asli."""
from datetime import datetime
from functools import wraps

from flask import g, request
from backend.core.auth import require_roles
from backend.core.db import WIB, get_db, read_snapshot
from backend.tickets.processing.snapshot import load_snapshot
import queue_bridge


def _stats(db, items, agents):
    key = "agent_id" if agents else "officer_id"
    values = {r[0]: r for r in db.execute(f"""
        SELECT {key}, sum(ended_at IS NULL), sum(outcome IN ('AI','TEMPLATE')),
          sum(outcome='ESCALATED'), sum(outcome='COMPLETED')
        FROM assignments WHERE {key} IS NOT NULL GROUP BY {key}
    """)}
    for item in items:
        if agents:
            row = values.get(item["agent_id"], (0,)*5)
            item.update(active_load=row[1], success_count=row[2] or 0, escalated_count=row[3] or 0)
        elif item["role_code"] == "OFFICER":
            row = values.get(item["user_id"], (0,)*5)
            item.update(active_count=row[1], completed_count=row[4] or 0)


def _ticket(db, item):
    category = db.execute("SELECT name FROM categories WHERE category_id=?", (item["category_id"],)).fetchone()
    item["category_name"] = category[0] if category else None
    # Ringkasan satu prodi tidak memiliki user_id. Jangan menambahkan data privat.
    if "user_id" not in item:
        return
    if g.user["role_code"] == "OFFICER":
        item["applicant_name"] = db.execute(
            "SELECT display_name FROM users WHERE user_id=?", (item["user_id"],)
        ).fetchone()[0]
    last = db.execute("""
        SELECT source,body FROM messages WHERE ticket_id=? AND source IN ('USER','OFFICER')
        ORDER BY message_id DESC LIMIT 1
    """, (item["ticket_id"],)).fetchone()
    item["needs_attention"] = bool(last and last[0] == "USER" and item["status"] == "HUMAN_PROCESSING")
    if last and last[0] == "OFFICER" and item["status"] == "COMPLETED":
        item["resolution_summary"] = last[1]
    for event in reversed(item.get("status_history", [])):
        if event["action"] in ("TICKET_ESCALATED", "TICKET_REOPENED"):
            item["escalation_reason"] = event["changes"].get("reason")
            break


def _extend(app, view, path):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if request.method not in ("GET", "HEAD"):
            return view(*args, **kwargs)
        db = get_db()
        # Snapshot luar mencakup otorisasi, data inti serta kolom tambahan.
        with read_snapshot(db):
            response = app.make_response(view(*args, **kwargs))
            if response.status_code != 200:
                return response
            data = response.get_json()
            if path.endswith("/messages"):
                for msg in data["items"]:
                    msg["sender_role"] = msg["source"]
            elif path.endswith(("/agents", "/users")):
                _stats(db, data["items"], path.endswith("/agents"))
            elif path.endswith("/officer/tickets"):
                for item in data["items"]:
                    _ticket(db, item)
            elif path.endswith("/queue"):
                data["aging_preview"] = queue_bridge.preview(load_snapshot(db), datetime.now(WIB))
            else:
                _ticket(db, data)
            return app.json.response(data)
    return wrapped


def register(app):
    targets = {"/api/v1/" + p for p in ("officer/tickets", "tickets/<int:ticket_id>",
        "tickets/<int:ticket_id>/messages", "admin/users", "admin/agents", "admin/queue")}
    for rule in app.url_map.iter_rules():
        if rule.rule in targets and "GET" in rule.methods:
            app.view_functions[rule.endpoint] = _extend(app, app.view_functions[rule.endpoint], rule.rule)

    @app.get("/api/v1/officer/peers")
    @require_roles("OFFICER")
    def peers():
        rows = get_db().execute("""
            SELECT user_id AS officer_id, display_name FROM users
            WHERE role_code='OFFICER' AND program_code=? AND is_active=1 AND user_id<>?
            ORDER BY display_name,user_id
        """, (g.user["program_code"], g.user["user_id"]))
        return {"items": [dict(r) for r in rows]}
