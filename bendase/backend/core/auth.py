"""Login, sesi, token CSRF dan pembatasan akses menurut peran."""

import secrets
from contextlib import nullcontext
from functools import partial, wraps
from threading import RLock
from time import monotonic

from flask import Blueprint, current_app, g, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from .audit import log_event
from .db import ACTIVE, get_db, read_snapshot, write_tx
from .errors import ApiError, invalid

bp = Blueprint("auth", __name__)
IDENTITY = "user_id,login_id,role_code,display_name,program_code"


class Sessions:
    """Sesi disimpan di satu server lokal. Cookie lama tidak menghidupkan sesi yang dicabut."""

    def __init__(self):
        self.records = {}
        self.lock = RLock()

    def rotate(self, user_id=None):
        with self.lock:
            self.records.pop(session.get("sid"), None)
            session.clear()
            if user_id is not None:
                now = monotonic()
                expired = [sid for sid, (_, end) in self.records.items() if end <= now]
                for sid in expired:
                    del self.records[sid]
                session["sid"] = secrets.token_urlsafe(32)
                self.records[session["sid"]] = (user_id, now + 8 * 3600)

    def revoke(self, user_id):
        with self.lock:
            self.records = {k: v for k, v in self.records.items() if v[0] != user_id}

    def user_id(self):
        with self.lock:
            record = self.records.get(session.get("sid"))
            return record[0] if record and record[1] > monotonic() else None


def sessions():
    return current_app.extensions["qdemic_sessions"]


def csrf_check():
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        token = request.headers.get("X-CSRF-Token", "")
        if (
            not token
            or not token.isascii()
            or not secrets.compare_digest(token, session.get("csrf", ""))
        ):
            raise ApiError(403, "CSRF_INVALID", "Ambil token CSRF baru.")


def _active_user(conn, user_id):
    if not user_id:
        return None
    row = conn.execute(
        f"SELECT {IDENTITY} FROM users WHERE is_active=1 AND user_id=?", (user_id,)
    ).fetchone()
    return dict(row) if row else None


def _check_write_access(user_id, conn):
    """Periksa lagi setelah SQLite memberi giliran menulis."""
    current = _active_user(conn, user_id)
    if not current or sessions().user_id() != user_id or current != g.user:
        raise ApiError(401, "AUTH_REQUIRED", "Sesi berubah. Silakan masuk lagi.")


def require_roles(*roles):
    """Periksa sesi dan peran. Tanpa argumen, semua akun aktif yang masuk diizinkan."""

    def decorator(view):
        @wraps(view)
        def guarded(*args, **kwargs):
            conn = get_db()
            reading = request.method in ("GET", "HEAD")
            with read_snapshot(conn) if reading else nullcontext():
                user_id = sessions().user_id()
                user = _active_user(conn, user_id)
                if not user:
                    raise ApiError(401, "AUTH_REQUIRED", "Silakan masuk.")
                if roles and user["role_code"] not in roles:
                    raise ApiError(403, "FORBIDDEN", "Akses ditolak.")
                g.user = user
                if not reading:
                    g.check_write_access = partial(_check_write_access, user_id)
                return view(*args, **kwargs)

        return guarded

    return decorator


def body():
    data = request.get_json()
    if not isinstance(data, dict):
        invalid("Gunakan objek JSON.")
    return data


def required(value, limit=1024):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or "\0" in value:
        invalid("Kolom wajib diisi dengan teks yang valid.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        invalid("Teks tidak valid.")
    return value


def bad_credentials():
    raise ApiError(401, "INVALID_CREDENTIALS", "Identitas atau kata sandi salah.")


@bp.get("/csrf")
def csrf():
    return {"csrf_token": session.setdefault("csrf", secrets.token_urlsafe(32))}


@bp.post("/session")
def login():
    data = body()
    login_id = required(data.get("login_id")).strip()
    password = required(data.get("password"))
    row = (
        get_db()
        .execute(
            f"SELECT {IDENTITY},password_hash FROM users WHERE login_id=? AND is_active=1",
            (login_id,),
        )
        .fetchone()
    )
    if not row or not check_password_hash(row["password_hash"], password):
        bad_credentials()
    user = dict(row)
    user.pop("password_hash")
    # Admin dapat mencabut akses selama pemeriksaan kata sandi berlangsung.
    with read_snapshot(get_db()) as conn:
        if not conn.execute(
            "SELECT 1 FROM users WHERE user_id=? AND is_active=1 AND password_hash=?",
            (user["user_id"], row["password_hash"]),
        ).fetchone():
            bad_credentials()
        sessions().rotate(user["user_id"])
    return user


@bp.delete("/session")
@require_roles()
def logout():
    sessions().rotate()
    return "", 204


@bp.get("/me")
@require_roles()
def me():
    count = (
        get_db()
        .execute(f"SELECT count(*) FROM tickets WHERE user_id=? AND {ACTIVE}", (g.user["user_id"],))
        .fetchone()[0]
    )
    return {
        **g.user,
        "active_count": count,
        "quota_limit": 3 if g.user["role_code"] in ("STUDENT", "LECTURER") else 0,
    }


@bp.patch("/me/password")
@require_roles()
def change_password():
    data = body()
    old = required(data.get("old_password"))
    new = required(data.get("new_password"))
    user_id = g.user["user_id"]
    with write_tx() as conn:
        row = conn.execute(
            "SELECT password_hash FROM users WHERE user_id=? AND is_active=1", (user_id,)
        ).fetchone()
        if not row or not check_password_hash(row[0], old):
            bad_credentials()
        if old == new:
            invalid("Gunakan kata sandi baru yang berbeda.")
        conn.execute(
            "UPDATE users SET password_hash=? WHERE user_id=?",
            (generate_password_hash(new), user_id),
        )
        log_event(conn, actor_id=user_id, ticket_id=None, action="PASSWORD_CHANGED", changes={})
    sessions().revoke(user_id)
    sessions().rotate(user_id)
    return "", 204
