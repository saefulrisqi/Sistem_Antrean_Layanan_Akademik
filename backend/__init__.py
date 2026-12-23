"""Buat aplikasi Flask, siapkan database dan pasang semua rute di /api/v1."""

import os
import secrets
from pathlib import Path

from flask import Flask, request

from .core import auth, db
from .core.errors import invalid, register_errors
from .core.integration import optional_module


def create_app(config=None):
    app = Flask(__name__, static_folder=None)
    private = Path(os.getenv("QDEMIC_HOME") or Path.home() / ".qdemic")
    app.config.from_mapping(
        DATABASE=str(private / "qdemic.sqlite3"),
        UPLOAD_FOLDER=str(private / "uploads"),
        SECRET_KEY=secrets.token_hex(32),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_NAME="qdemic_session",
        MAX_CONTENT_LENGTH=16 * 1024 * 1024,
    )
    if config:
        app.config.update(config)
    Path(app.config["DATABASE"]).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(mode=0o700, parents=True, exist_ok=True)
    app.extensions["qdemic_sessions"] = auth.Sessions()
    app.teardown_appcontext(db.close_db)
    app.before_request(auth.csrf_check)
    register_errors(app)

    @app.before_request
    def check_sqlite_ids():
        for value in (request.view_args or {}).values():
            if type(value) is int and not 0 < value < 2**63:
                invalid("ID tidak valid.")

    @app.after_request
    def privacy(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    with app.app_context():
        db.migrate()
    from .admin import bp as admin

    for bp in (auth.bp, admin):
        app.register_blueprint(bp, url_prefix="/api/v1")
    tickets = optional_module("backend.tickets")
    app.config["PARTIAL_MODE"] = tickets is None
    if tickets is None:
        app.logger.warning("Mode parsial: backend.tickets belum terpasang.")
    else:
        app.register_blueprint(tickets.bp, url_prefix="/api/v1")
    return app
