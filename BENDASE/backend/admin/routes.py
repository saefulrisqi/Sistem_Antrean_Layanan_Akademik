"""Rute katalog, agen, pengelolaan data kampus, laporan dan simulasi."""

import json

from flask import Blueprint, g, request

from ..core.audit import log_event
from ..core.auth import body, require_roles, sessions
from ..core.db import get_db, save_setting, write_tx
from ..core.errors import ApiError, invalid
from ..core.integration import algorithm, reassign
from .reports import period, report
from .resources import RESOURCES, edit_resource, positive, public_record

bp = Blueprint("admin", __name__)
admin_only = require_roles("ADMIN")
SETTINGS = ("timezone", "ai_max_concurrency", "estimate_sample_size")


def number_arg(name, default=None):
    value = request.args.get(name)
    if value is None:
        return default
    if not value.isascii() or not value.isdigit() or len(value) > 10:
        invalid()
    return positive(int(value))


def listing(query, args=()):
    page = number_arg("page", 1)
    size = min(number_arg("per_page", 50), 100)
    conn = get_db()
    total = conn.execute("SELECT count(*) FROM (" + query + ")", args).fetchone()[0]
    rows = conn.execute(query + " LIMIT ? OFFSET ?", (*args, size, (page - 1) * size))
    return {"items": [public_record(r) for r in rows], "page": page, "total": total}


@bp.get("/services")
@require_roles("STUDENT", "LECTURER")
def services():
    return listing(
        """SELECT s.*,c.name AS category_name FROM services s JOIN categories c USING(category_id)
        WHERE s.is_active=1 AND c.is_active=1 AND s.role_code=? ORDER BY service_id""",
        (g.user["role_code"],),
    )


@bp.get("/agents")
@require_roles("OFFICER", "ADMIN")
def agents():
    return listing(
        "SELECT agent_id,code,home_priority,status,enabled FROM ai_agents ORDER BY agent_id"
    )


@admin_only
def resource_view(resource, ident=None):
    table, pk, _ = RESOURCES[resource]
    if request.method in ("GET", "HEAD"):
        return listing(f"SELECT * FROM {table} ORDER BY {pk}")
    data = body()
    with write_tx() as conn:
        item, released, changes = edit_resource(conn, resource, data, ident)
        log_event(
            conn,
            actor_id=g.user["user_id"],
            ticket_id=None,
            action=f"{request.method}.{resource}",
            changes=changes,
        )
    if (
        resource == "users"
        and ident
        and ("password" in data or data.get("is_active") is False or "program_code" in data)
    ):
        sessions().revoke(ident)
    reassign(released)
    return item, 201 if ident is None else 200


for name in RESOURCES:
    base = f"/admin/{name}"
    bp.add_url_rule(
        base,
        endpoint=f"{name}_list",
        view_func=resource_view,
        defaults={"resource": name},
        methods=["GET", "POST"],
    )
    bp.add_url_rule(
        base + "/<int:ident>",
        endpoint=f"{name}_edit",
        view_func=resource_view,
        defaults={"resource": name},
        methods=["PATCH"],
    )


@bp.route("/admin/settings", methods=["GET", "PATCH"])
@admin_only
def settings():
    if request.method == "PATCH":
        changes = body()
        if not changes or not changes.keys() <= set(SETTINGS):
            invalid("Kunci pengaturan tidak diizinkan.")
        with write_tx() as conn:
            for name, value in changes.items():
                if name == "timezone":
                    if value != "Asia/Jakarta":
                        invalid("Zona waktu harus Asia/Jakarta.")
                else:
                    positive(value)
                save_setting(conn, name, value, g.user["user_id"])
            log_event(
                conn,
                actor_id=g.user["user_id"],
                ticket_id=None,
                action="PATCH.settings",
                changes=changes,
            )
    return {
        row[0]: json.loads(row[1])
        for row in get_db().execute(
            "SELECT setting_key,setting_value FROM settings WHERE setting_key IN (?,?,?)", SETTINGS
        )
    }


@bp.get("/admin/logs")
@admin_only
def logs():
    clauses, args = period("created_at")
    for name in ("actor_id", "ticket_id"):
        value = number_arg(name)
        if value is not None:
            clauses.append(name + "=?")
            args.append(value)
    where = " AND ".join(clauses) or "1"
    return listing(f"SELECT * FROM activity_logs WHERE {where} ORDER BY log_id DESC", args)


bp.add_url_rule("/admin/reports", view_func=admin_only(report), methods=["GET"])


@bp.post("/admin/simulations")
@admin_only
def simulations():
    simulate = getattr(algorithm(), "simulate", None)
    if not callable(simulate):
        raise ApiError(503, "SIMULATION_UNAVAILABLE", "Modul simulasi Anggota 4 belum tersedia.")
    return simulate(body())
