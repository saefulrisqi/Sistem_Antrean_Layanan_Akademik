"""Utilitas lokal untuk mereset sandi akun demo QDEMIC secara aman.

Jalankan secara interaktif dari PowerShell:
    python integration/reset_demo_password.py

Tidak membuat endpoint reset publik, tidak menyimpan sandi plaintext,
tidak mencetak sandi atau hash, dan selalu membuat cadangan SQLite konsisten
sebelum memperbarui tabel users.
"""
import argparse
from datetime import datetime
import getpass
import os
from pathlib import Path
import sqlite3
import sys

try:
    from werkzeug.security import generate_password_hash
except ImportError:
    raise SystemExit(
        "Modul werkzeug belum terpasang. Jalankan dengan Python runtime QDEMIC:\n"
        "  %USERPROFILE%\\.qdemic\\runtime-win32-cpython-312\\Scripts\\python.exe integration/reset_demo_password.py"
    )

DEMO_ACCOUNTS = (
    ("MHS001", "STUDENT"),
    ("MHS002", "STUDENT"),
    ("DSN001", "LECTURER"),
    ("PTG001", "OFFICER"),
    ("PTG002", "OFFICER"),
    ("PTG003", "OFFICER"),
    ("PTG004", "OFFICER"),
    ("PTG005", "OFFICER"),
    ("PTG006", "OFFICER"),
    ("ADM001", "ADMIN"),
)
DEMO_IDS = {login_id for login_id, _ in DEMO_ACCOUNTS}


def default_db_path():
    home = Path(os.environ.get("QDEMIC_INTEGRATION_HOME") or (Path.home() / ".qdemic" / "integration"))
    return home.expanduser().resolve() / "portal.sqlite3"


def verify_demo_database(conn):
    """Pastikan target adalah database demo lokal QDEMIC."""
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "users" not in tables or "roles" not in tables:
        raise RuntimeError("Database bukan skema QDEMIC (tabel users/roles tidak ditemukan).")
    rows = conn.execute("SELECT login_id, role_code, program_code, is_active FROM users").fetchall()
    found_demo = {r[0]: (r[1], r[2], r[3]) for r in rows if r[0] in DEMO_IDS}
    if not found_demo:
        raise RuntimeError("Tidak ada akun demo QDEMIC di database ini. Operasi dibatalkan.")
    return found_demo


def backup_database(db_path):
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = db_path.with_name(f"{db_path.name}.backup-{stamp}.sqlite3")
    src = sqlite3.connect(db_path)
    dst = sqlite3.connect(backup_path)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return backup_path


def reset_passwords(db_path, targets, new_password):
    """Cadangkan DB, lalu perbarui password_hash memakai generate_password_hash Werkzeug."""
    if not isinstance(new_password, str) or len(new_password) < 8:
        raise ValueError("Sandi baru minimal 8 karakter.")
    valid_targets = [t.upper() for t in targets if t.upper() in DEMO_IDS]
    if not valid_targets:
        raise ValueError("Tidak ada akun demo valid yang dipilih.")

    backup_path = backup_database(db_path)
    hashed = generate_password_hash(new_password)
    conn = sqlite3.connect(db_path)
    try:
        verify_demo_database(conn)
        conn.execute("BEGIN IMMEDIATE")
        updated = []
        for login_id in valid_targets:
            cur = conn.execute(
                "UPDATE users SET password_hash=? WHERE login_id=?",
                (hashed, login_id),
            )
            if cur.rowcount == 1:
                updated.append(login_id)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return backup_path, updated


def main():
    parser = argparse.ArgumentParser(description="Reset sandi akun demo lokal QDEMIC.")
    parser.add_argument("--db", type=Path, help="Path eksplisit ke portal.sqlite3 (opsional).")
    args = parser.parse_args()

    db_path = (args.db or default_db_path()).expanduser().resolve()
    if not db_path.is_file():
        raise SystemExit(f"Database tidak ditemukan: {db_path}")

    print(f"Database QDEMIC: {db_path}")
    conn = sqlite3.connect(db_path)
    try:
        found = verify_demo_database(conn)
    finally:
        conn.close()

    print("\nDaftar akun demo yang ditemukan:")
    for login_id, expected_role in DEMO_ACCOUNTS:
        info = found.get(login_id)
        if info:
            role, program, active = info
            status = "AKTIF" if active else "NONAKTIF"
            print(f"  - {login_id:6s} | {role:8s} | {status:8s} | program={program}")
        else:
            print(f"  - {login_id:6s} | {expected_role:8s} | BELUM ADA")

    choice = input("\nKetik SEMUA untuk reset seluruh 10 akun demo, atau masukkan satu ID akun (mis. MHS001): ").strip().upper()
    if choice in ("SEMUA", "ALL"):
        targets = [login_id for login_id, _ in DEMO_ACCOUNTS if login_id in found]
    elif choice in found:
        targets = [choice]
    else:
        raise SystemExit("Pilihan tidak valid. Operasi dibatalkan tanpa mengubah database.")

    while True:
        pw1 = getpass.getpass("Sandi baru (minimal 8 karakter, tidak tampil saat diketik): ")
        if len(pw1) < 8:
            print("Sandi minimal 8 karakter.")
            continue
        pw2 = getpass.getpass("Ulangi sandi baru: ")
        if pw1 != pw2:
            print("Konfirmasi sandi tidak cocok. Coba lagi.")
            continue
        break

    backup_path, updated = reset_passwords(db_path, targets, pw1)
    print(f"\nCadangan database dibuat: {backup_path}")
    print(f"Berhasil mereset sandi ({len(updated)} akun): {', '.join(updated)}")
    print("Catatan: Sesi lama disimpan di memori server. Restart START.bat untuk mencabut semua sesi lama.")


if __name__ == "__main__":
    main()
