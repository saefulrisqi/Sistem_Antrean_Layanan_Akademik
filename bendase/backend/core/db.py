"""Koneksi SQLite, transaksi, migrasi dan pencacah nomor antrean."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import current_app, g

WIB = ZoneInfo("Asia/Jakarta")
MIGRATIONS = Path(__file__).resolve().parents[2] / "database"
SCHEMA_FILES = ("001_initial.sql", "002_integration.sql")
COUNTERS = ("counter:ticket:A", "counter:ticket:B", "counter:ticket:C", "counter:queue_entry")
ACTIVE = "status NOT IN ('COMPLETED','CANCELLED')"


def timestamp():
    return datetime.now(WIB).isoformat()


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"], isolation_level=None, timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db


def close_db(_error=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


@contextmanager
def read_snapshot(conn):
    """Gunakan satu versi data agar isi tiket dan hak akses tetap konsisten selama dibaca."""
    if conn.in_transaction:
        yield conn
        return
    conn.execute("BEGIN")
    try:
        yield conn
    finally:
        conn.rollback()


@contextmanager
def write_tx():
    """Simpan seluruh perubahan sekaligus atau batalkan semuanya bila satu langkah gagal."""
    conn = get_db()
    if conn.in_transaction:
        raise RuntimeError("Transaksi bersarang tidak diizinkan")
    conn.execute("BEGIN IMMEDIATE")
    try:
        # Hak akses bisa berubah selama permintaan menunggu giliran menulis.
        if "check_write_access" in g:
            g.check_write_access(conn)
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def migrate():
    # Jalankan per pernyataan. Pada Python 3.11, executescript menutup transaksi aktif.
    with write_tx() as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version > len(SCHEMA_FILES):
            raise RuntimeError("Skema lebih baru dari aplikasi")
        for index in range(version, len(SCHEMA_FILES)):
            sql = ""
            for line in (
                (MIGRATIONS / SCHEMA_FILES[index]).read_text(encoding="utf8").splitlines(True)
            ):
                sql += line
                if sqlite3.complete_statement(sql):
                    conn.execute(sql)
                    sql = ""
            if sql.strip():
                raise RuntimeError("Migrasi SQL tidak lengkap")
            conn.execute(f"PRAGMA user_version={index + 1}")
        if conn.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError("Database memiliki referensi tidak sah. Periksa salinan cadangan.")


def save_setting(conn, key, value, actor):
    conn.execute(
        """INSERT INTO settings VALUES (?,?,?,?)
        ON CONFLICT(setting_key) DO UPDATE SET setting_value=excluded.setting_value,
        updated_at=excluded.updated_at, updated_by=excluded.updated_by""",
        (key, json.dumps(value, allow_nan=False), actor, timestamp()),
    )


def sync_counter(conn, key, admin):
    if key not in COUNTERS:
        raise ValueError("Pencacah tidak dikenal")
    if key == "counter:queue_entry":
        maximum = conn.execute("SELECT max(entry_seq) FROM queues").fetchone()[0]
    else:
        maximum = conn.execute(
            """SELECT max(CAST(substr(ticket_number,2) AS INTEGER))
            FROM tickets WHERE ticket_number GLOB ?""",
            (key[-1] + "*",),
        ).fetchone()[0]
    row = conn.execute("SELECT setting_value FROM settings WHERE setting_key=?", (key,)).fetchone()
    if not row or int(row[0]) < (maximum or 0):
        save_setting(conn, key, maximum or 0, admin)


def next_counter(conn, key):
    if key not in COUNTERS:
        raise ValueError("Pencacah tidak dikenal")
    if not conn.in_transaction:
        raise RuntimeError("Gunakan write_tx() untuk pencacah")
    row = conn.execute(
        "SELECT setting_value,updated_by FROM settings WHERE setting_key=?", (key,)
    ).fetchone()
    if not row:
        admin = conn.execute("SELECT min(user_id) FROM users WHERE role_code='ADMIN'").fetchone()[0]
        if admin is None:
            raise RuntimeError("Admin bootstrap belum tersedia")
        sync_counter(conn, key, admin)
        return next_counter(conn, key)
    number = int(row[0]) + 1
    save_setting(conn, key, number, row[1])
    return number
