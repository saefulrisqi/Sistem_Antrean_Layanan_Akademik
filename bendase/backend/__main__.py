"""Perintah terminal untuk menjalankan server, migrasi, data demo dan penjadwal."""

import argparse
import time

from . import create_app
from .core.integration import run_once


def main():
    parser = argparse.ArgumentParser(description="Server lokal QDEMIC")
    parser.add_argument(
        "command",
        nargs="?",
        default="serve",
        choices=["serve", "migrate", "seed", "scheduler", "recover-ai"],
    )
    parser.add_argument("--once", action="store_true", help="Satu putaran penjadwal")
    parser.add_argument(
        "--assignment-id", type=int, help="ID tugas AI terputus yang sudah dipastikan gagal"
    )
    args = parser.parse_args()
    app = create_app()
    if args.command == "seed":
        from database.seed import seed_demo

        with app.app_context():
            try:
                seed_demo()
            except ValueError as exc:
                parser.error(str(exc))
        print("Seed demo selesai.")
    elif args.command == "migrate":
        print("Skema v2 siap.")
    elif args.command == "recover-ai":
        from .core.db import get_db, write_tx
        from .core.errors import ApiError
        from .tickets.hooks import finish_ai

        with app.app_context():
            if args.assignment_id is None:
                for row in get_db().execute("""SELECT assignment_id,assigned_at FROM assignments
                    WHERE agent_id IS NOT NULL AND ended_at IS NULL ORDER BY assignment_id"""):
                    print(row["assignment_id"], row["assigned_at"])
                return
            try:
                with write_tx() as conn:
                    finish_ai(
                        conn,
                        assignment_id=args.assignment_id,
                        result={"kind": "ESCALATE", "reason": "INTERRUPTED"},
                    )
            except ApiError as exc:
                parser.error(exc.message)
            print("Tugas AI yang terputus telah dialihkan ke petugas.")
    elif args.command == "scheduler":
        while True:
            result = run_once(app)
            if isinstance(result, dict) and result.get("skipped"):
                print("Penjadwal dilewati. Modul belum tersedia:", result["skipped"])
                return
            if args.once:
                return
            time.sleep(5)
    else:
        app.run(host="127.0.0.1", port=8000, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
