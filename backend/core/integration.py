"""Hubungkan modul algoritma dan AI tanpa menjalankan penjadwal saat impor."""

from datetime import datetime
from importlib import import_module

from flask import current_app

from .db import WIB
from .errors import ApiError


def optional_module(name):
    try:
        return import_module(name)
    except ModuleNotFoundError as exc:
        # Lewati modul yang belum dipasang. Tetap laporkan dependensi internal yang rusak.
        if exc.name == name or name.startswith(f"{exc.name}."):
            return None
        raise


def adapter(config_key, default):
    value = current_app.config.get(config_key)
    return optional_module(default) if value is None else value


def algorithm():
    if (
        current_app.config.get("ALGORITHM") is None
        and current_app.config.get("ALGORITHM_ADAPTER") is not None
    ):
        return current_app.config["ALGORITHM_ADAPTER"]
    return adapter("ALGORITHM", "algorithms.integration")


def run_once(app, *, now=None):
    with app.app_context():
        integration = optional_module("backend.tickets.integration")
        if integration is None:
            return {"skipped": "tickets"}
        algo = algorithm()
        if not algo:
            return {"skipped": "algorithm"}
        responder = adapter("RESPONDER", "ai.integration")
        # Tanpa modul AI, perbarui antrean dan tawaran petugas saja.
        return integration.run_once(
            now=now or datetime.now(WIB), algorithm=algo, responder=responder or None
        )


def release(conn, officer_id, actor_id):
    hooks = optional_module("backend.tickets.hooks")
    pending = dict(
        conn.execute(
            """SELECT ticket_id,version FROM assignments JOIN tickets USING(ticket_id)
        WHERE officer_id=? AND ended_at IS NULL""",
            (officer_id,),
        )
    )
    if hooks is None or not hasattr(hooks, "release_officer"):
        if pending:
            raise ApiError(
                503,
                "TICKET_HOOK_UNAVAILABLE",
                "Pasang release_officer sebelum menonaktifkan petugas yang bertugas.",
            )
        return []
    ids = hooks.release_officer(conn, officer_id=officer_id, actor_id=actor_id)
    if (
        not isinstance(ids, list)
        or len(ids) != len(pending)
        or any(type(tid) is not int for tid in ids)
        or set(ids) != pending.keys()
        or conn.execute(
            "SELECT 1 FROM assignments WHERE officer_id=? AND ended_at IS NULL", (officer_id,)
        ).fetchone()
    ):
        raise ApiError(409, "INVALID_STATE", "Penugasan belum dilepas.")
    for tid, version in pending.items():
        if not conn.execute(
            """SELECT 1 FROM tickets WHERE ticket_id=?
            AND status='ESCALATED' AND version>?""",
            (tid, version),
        ).fetchone():
            raise ApiError(409, "INVALID_STATE", "Pengalihan petugas belum tercatat.")
    return ids


def reassign(ids):
    """Tawarkan ulang setelah penonaktifan tersimpan. Tiket yang tersisa menunggu putaran berikutnya."""
    if not ids:
        return
    try:
        algo = algorithm()
        integration = optional_module("backend.tickets.integration")
    except Exception as exc:
        current_app.logger.warning("Adapter penawaran belum siap (%s)", type(exc).__name__)
        return
    if not integration or not callable(getattr(algo, "choose_officer", None)):
        return
    for ticket_id in ids:
        try:
            integration.offer_officer(ticket_id, algo)
        except Exception as error:
            # Penonaktifan sudah tersimpan. Putaran berikutnya dapat mencoba lagi.
            current_app.logger.warning("Penawaran tertunda (%s)", type(error).__name__)
