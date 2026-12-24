"""Satu server lokal untuk React, Flask, katalog dan penjadwal konkuren."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
import getpass
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import threading
import time
import webbrowser

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT / "bendase"), str(ROOT), str(HERE)]

# ai.config dapat membaca ai/.env. Izin jaringan hanya berasal dari proses launcher.
for flag in ("QDEMIC_GEMINI", "QDEMIC_9ROUTER"):
    os.environ.setdefault(flag, "0")

from flask import g, request, session, send_from_directory
from werkzeug.serving import make_server
from backend import create_app
from backend.core.auth import require_roles, sessions as auth_sessions
from backend.core.db import WIB, get_db, write_tx
from backend.core.errors import ApiError
from backend.core.integration import adapter, algorithm
from backend.tickets.integration import (
    _answer,
    _claim_available,
    _offer_waiting_cases,
    _refresh_queue,
    _safe_finish_ai,
)
from backend.tickets.processing.snapshot import load_snapshot
from database.seed import seed_demo
import catalog
import queue_bridge
import responder
import read_models

_TICKET_ITEM_RE = re.compile(r"^/api/v1/tickets/(\d+)$")


def _extract_ticket_submission_payload():
    if request.content_type and "multipart/form-data" in request.content_type.lower():
        raw = request.form.get("payload")
        if not raw:
            return None
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return parsed if isinstance(parsed, dict) else None
    parsed = request.get_json(silent=True)
    return parsed if isinstance(parsed, dict) else None


def _safe_pattern(value):
    # Batasi pola admin pada satu kelas karakter dengan kuantifier sederhana.
    if (not isinstance(value, str) or len(value) > 100 or
            not re.fullmatch(r"\^?(?:\[[a-zA-Z0-9_ .@+\-]+\]|\\d)(?:[+*?]|\{\d{1,4}(?:,\d{0,4})?\})?\$?", value)):
        raise ApiError(422, "VALIDATION_ERROR", "Gunakan pola sederhana seperti [0-9]+.")
    try:
        return re.compile(value)
    except re.error:
        raise ApiError(422, "VALIDATION_ERROR", "Pola formulir tidak valid.") from None


def _validate_schema_patterns(raw_schema, form_data):
    if not isinstance(form_data, dict):
        return
    try:
        fields = json.loads(raw_schema) if isinstance(raw_schema, str) else raw_schema
    except (TypeError, ValueError):
        return
    if isinstance(fields, dict):
        fields = fields.get("fields", [])
    if not isinstance(fields, list):
        return
    for field in fields:
        if not isinstance(field, dict):
            continue
        pattern = field.get("pattern")
        key = field.get("key")
        if not pattern or not key or key not in form_data:
            continue
        val = form_data.get(key)
        if isinstance(val, str) and val.strip():
            if not _safe_pattern(pattern).fullmatch(val.strip()):
                label = field.get("label", key)
                raise ApiError(
                    422,
                    "VALIDATION_ERROR",
                    f"Kolom '{label}' tidak sesuai format yang diwajibkan.",
                )


def install_daily_hours():
    """Upgrade only the original demo schedule once, keeping date overrides."""
    with write_tx() as db:
        if db.execute("SELECT 1 FROM settings WHERE setting_key='daily_hours_v1'").fetchone():
            return
        rows = db.execute("SELECT weekday, opens_at, closes_at, is_closed, updated_by "
                          "FROM operational_hours WHERE weekday IS NOT NULL ORDER BY weekday").fetchall()
        if not rows:
            return
        if [tuple(r[:4]) for r in rows] == [(d, "08:00", "16:00", 0) for d in range(1, 6)]:
            db.execute("UPDATE operational_hours SET opens_at='00:00', closes_at='23:59' WHERE weekday IS NOT NULL")
            db.executemany("INSERT INTO operational_hours(weekday,opens_at,closes_at,is_closed,updated_by) "
                           "VALUES(?,'00:00','23:59',0,?)", [(d, rows[0][4]) for d in (6, 7)])
        db.execute("INSERT INTO settings(setting_key,setting_value,updated_by,updated_at) "
                   "VALUES('daily_hours_v1','true',?,CURRENT_TIMESTAMP)", (rows[0][4],))


def make_app(home, password=None):
    home = Path(home).expanduser().resolve()
    app = create_app(dict(DATABASE=str(home / "portal.sqlite3"),
                          UPLOAD_FOLDER=str(home / "uploads"),
                          ALGORITHM=queue_bridge, RESPONDER=responder))
    app.config.update(PERMANENT_SESSION_LIFETIME=timedelta(hours=8), SESSION_REFRESH_EACH_REQUEST=False)
    read_models.register(app)
    app.extensions["qdemic_tick_lock"] = threading.Lock()
    with app.app_context():
        db = get_db()
        # WAL bersifat persisten pada berkas SQLite sehingga seluruh koneksi HTTP & worker aman konkuren.
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=NORMAL")
        if not db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            password = password or os.getenv("DEMO_PASSWORD")
            if not password:
                print("Demo lokal. Buat sandi khusus akun latihan, minimal 8 karakter.")
                while True:
                    password = getpass.getpass("Sandi (tidak tampil saat diketik): ")
                    if len(password.strip()) >= 8 and getpass.getpass("Ketik ulang: ") == password:
                        break
                    print("Sandi terlalu pendek atau tidak sama.")
            if len(password.strip()) < 8:
                raise ValueError("Sandi demo minimal 8 karakter.")
            old = os.environ.get("DEMO_PASSWORD")
            os.environ["DEMO_PASSWORD"] = password
            try:
                seed_demo()
            finally:
                if old is None:
                    os.environ.pop("DEMO_PASSWORD", None)
                else:
                    os.environ["DEMO_PASSWORD"] = old
        # Retry catalog initialization after an interrupted first start.
        if not db.execute("SELECT 1 FROM services WHERE service_id=101").fetchone():
            catalog.install()
        install_daily_hours()

    @app.before_request
    def enforce_form_patterns():
        if request.method not in ("POST", "PATCH"):
            return
        is_create = request.method == "POST" and request.path == "/api/v1/tickets"
        match_edit = _TICKET_ITEM_RE.match(request.path) if request.method == "PATCH" else None
        if re.fullmatch(r"/api/v1/admin/(?:users|services)(?:/\d+)?", request.path):
            uid = auth_sessions().user_id()
            if uid and get_db().execute(
                "SELECT 1 FROM users WHERE user_id=? AND is_active=1 AND role_code='ADMIN'", (uid,)
            ).fetchone():
                data = request.get_json(silent=True)
                if isinstance(data, dict):
                    if "password" in data and (not isinstance(data["password"], str)
                                               or len(data["password"].strip()) < 8):
                        raise ApiError(422, "VALIDATION_ERROR", "Sandi minimal 8 karakter.")
                    fields = data.get("form_schema")
                    for field in fields if isinstance(fields, list) else ():
                        if isinstance(field, dict) and "pattern" in field:
                            _safe_pattern(field["pattern"])
            return
        if not is_create and not match_edit:
            return
        uid = auth_sessions().user_id()
        if not uid:
            return
        payload = _extract_ticket_submission_payload()
        if not payload or not isinstance(payload.get("form_data"), dict):
            return
        db = get_db()
        if is_create:
            sid = payload.get("service_id")
            if type(sid) is not int or not 0 < sid < 2**63:
                return
            row = db.execute("SELECT form_schema FROM services WHERE service_id=? AND is_active=1 "
                             "AND role_code=(SELECT role_code FROM users WHERE user_id=? AND is_active=1)", (sid, uid)).fetchone()
        else:
            tid = int(match_edit.group(1))
            row = db.execute(
                "SELECT s.form_schema FROM tickets t JOIN services s USING(service_id) WHERE t.ticket_id=? "
                "AND t.user_id=? AND t.status='WAITING'",
                (tid, uid),
            ).fetchone()
        if row is not None:
            _validate_schema_patterns(row[0], payload["form_data"])

    @app.get("/api/v1/student/summary")
    @require_roles("STUDENT")
    def student_summary():
        return applicant_summary()

    @app.get("/api/v1/lecturer/summary")
    @require_roles("LECTURER")
    def lecturer_summary():
        return applicant_summary()

    def applicant_summary():
        completed = get_db().execute(
            "SELECT COUNT(*) FROM tickets WHERE user_id=? AND status='COMPLETED'",
            (g.user["user_id"],),
        ).fetchone()[0]
        now = datetime.now(WIB)
        waiting = {row[0] for row in get_db().execute(
            "SELECT ticket_id FROM tickets WHERE user_id=? AND status='WAITING'",
            (g.user["user_id"],),
        )}
        positions = {}
        estimates = {}
        if waiting:
            ordered = queue_bridge.describe_queue(load_snapshot(get_db()), now)
            for t in ordered:
                if t["ticket_id"] in waiting:
                    key = str(t["ticket_id"])
                    positions[key] = t["position"]
                    estimates[key] = t["estimated_wait"]
        return {
            "completed": completed,
            "open": queue_bridge.is_open(now),
            "positions": positions,
            "estimates": estimates,
        }

    @app.get("/")
    def home_page():
        return send_from_directory(HERE / "site", "index.html")

    @app.get("/favicon.ico")
    def favicon():
        return send_from_directory(HERE / "site", "qdemic-icon.png", mimetype="image/png")

    @app.get("/<path:asset>")
    def assets(asset):
        return send_from_directory(HERE / "site", asset)

    @app.after_request
    def protect(response):
        if (request.path == "/api/v1/session" and request.method == "POST"
                and response.status_code == 200 and request.headers.get("X-Remember") == "1"):
            session.permanent = True
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
            "object-src 'none'; base-uri 'none'; form-action 'self'"
        )
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    return app


def _claim_batch(algo, now, limit):
    """Klaim hingga `limit` tiket dalam transaksi pendek; lewati tiket yang baru dibatalkan/diedit."""
    claimed = []
    max_attempts = max(limit * 3, limit + 2)
    attempts = 0
    while len(claimed) < limit and attempts < max_attempts:
        attempts += 1
        try:
            work = _claim_available(algo, now)
        except ApiError as exc:
            if exc.status in (404, 409):
                continue
            if exc.status == 422:
                break
            raise
        if work is None:
            break
        claimed.append(work)
    return claimed


def _finish_one(app, assignment_id, result):
    for attempt in range(3):
        with app.app_context():
            try:
                return _safe_finish_ai(assignment_id, result)["status"]
            except ApiError as exc:
                if exc.status != 409:
                    raise
                return "STALE_RESULT"
            except sqlite3.OperationalError:
                if attempt == 2:
                    app.logger.exception("Gagal menyimpan hasil AI untuk assignment %s", assignment_id)
                    return "DB_ERROR"
        time.sleep(0.05 * (attempt + 1))
    return "DB_ERROR"


def tick(app, now=None):
    """Jalankan satu putaran pembaruan antrean, klaim paralel sesuai kapasitas, dan penawaran petugas."""
    lock = app.extensions.get("qdemic_tick_lock")
    if lock is None:
        lock = app.extensions.setdefault("qdemic_tick_lock", threading.Lock())
    with lock:
        now = now or datetime.now(WIB)
        now = now.astimezone(WIB) if now.tzinfo else now.replace(tzinfo=WIB)
        summary = {
            "queue_updates_applied": 0,
            "claimed_ticket_id": None,
            "claimed_ticket_ids": [],
            "assignment_id": None,
            "assignment_ids": [],
            "ai_outcome": None,
            "ai_outcomes": {},
            "officer_assignments": [],
        }
        with app.app_context():
            algo = algorithm()
            if not algo:
                return {"skipped": "algorithm"}
            active_responder = adapter("RESPONDER", "ai.integration")
            _refresh_queue(algo, now, summary)
            claimed = []
            if callable(getattr(active_responder, "answer", None)) and all(
                callable(getattr(algo, m, None)) for m in ("is_open", "select_next")
            ):
                limit = max(1, int(load_snapshot(get_db())["settings"].get("ai_max_concurrency", 1)))
                claimed = _claim_batch(algo, now, limit)

        if claimed:
            summary["claimed_ticket_ids"] = [tid for tid, _ in claimed]
            summary["assignment_ids"] = [payload["assignment_id"] for _, payload in claimed]
            summary["claimed_ticket_id"] = summary["claimed_ticket_ids"][0]
            summary["assignment_id"] = summary["assignment_ids"][0]
            # Koneksi SQLite sudah dilepas sebelum responder dipanggil paralel.
            if len(claimed) == 1:
                tid, payload = claimed[0]
                aid = payload["assignment_id"]
                status = _finish_one(app, aid, _answer(payload, active_responder))
                summary["ai_outcomes"][str(tid)] = status
                summary["ai_outcome"] = status
            else:
                with ThreadPoolExecutor(max_workers=len(claimed)) as pool:
                    futures = {
                        pool.submit(_answer, payload, active_responder): (tid, payload["assignment_id"])
                        for tid, payload in claimed
                    }
                    for future in as_completed(futures):
                        tid, aid = futures[future]
                        try:
                            result = future.result()
                        except Exception:
                            result = {"kind": "ESCALATE", "reason": "AI_RESPONDER_ERROR"}
                        status = _finish_one(app, aid, result)
                        summary["ai_outcomes"][str(tid)] = status
                summary["ai_outcome"] = summary["ai_outcomes"].get(str(summary["claimed_ticket_id"]))

        with app.app_context():
            _offer_waiting_cases(algo, summary)
        return summary


def worker(app, stop):
    while not stop.is_set():
        try:
            result = tick(app)
            if result.get("skipped"):
                raise RuntimeError(result)
            if result.get("claimed_ticket_ids"):
                continue
        except Exception:
            app.logger.exception("Penjadwalan gagal. Akan dicoba kembali.")
        stop.wait(4)


def serve(no_browser=False, port=8000):
    if not (HERE / "site/index.html").is_file():
        raise SystemExit("Hasil build belum tersedia. Jalankan python integration/build_ui.py.")
    home = Path(os.environ.get("QDEMIC_INTEGRATION_HOME") or Path.home() / ".qdemic" / "integration")
    app = make_app(home)
    try:
        server = make_server("127.0.0.1", port, app, threaded=True)
    except (OSError, SystemExit) as exc:
        raise SystemExit(
            f"Port {port} sedang digunakan atau tidak tersedia ({exc}). "
            f"Coba jalankan: python integration/run.py --port 8010"
        ) from exc
    url = f"http://127.0.0.1:{server.server_port}/#login"
    print(f"QDEMIC | {url}\nDemo: MHS001, DSN001, PTG001, ADM001. Data: {home}")
    print("Tekan Ctrl+C untuk keluar. Kalender awal Senin-Jumat 08.00-16.00 WIB.", flush=True)
    stop = threading.Event()
    thread = threading.Thread(target=worker, args=(app, stop), daemon=True)
    thread.start()
    try:
        if not no_browser:
            threading.Timer(0.5, webbrowser.open, args=(url,)).start()
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nMenghentikan QDEMIC...", flush=True)
    finally:
        stop.set()
        thread.join(timeout=35)
        server.server_close()
