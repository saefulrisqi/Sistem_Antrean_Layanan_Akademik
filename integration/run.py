"""Bootstrap lokal tanpa menaruh virtual environment di repositori."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import venv

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.dont_write_bytecode = True


def bootstrap():
    base = Path(os.environ.get("QDEMIC_RUNTIME_HOME") or Path.home() / ".qdemic")
    cache = base / ("runtime-" + sys.platform + "-" + sys.implementation.cache_tag)
    binary = cache / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    spec = HERE / "requirements.txt"
    specs = [spec, ROOT / "bendase/backend/requirements.txt"]
    # Checkout Git dan ekstraksi ZIP Windows dapat berbeda hanya pada CRLF.
    digest = hashlib.sha256(b"".join(p.read_bytes().replace(b"\r\n", b"\n") for p in specs)).hexdigest()
    flag = cache / "installed.txt"
    if not binary.exists():
        print("Membuat lingkungan Python lokal...", flush=True)
        venv.create(cache, with_pip=True)
        flag.unlink(missing_ok=True)
    if not flag.exists() or flag.read_text() != digest:
        print("Memasang dependensi QDEMIC. Tahap ini memerlukan internet.", flush=True)
        subprocess.run([str(binary), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(spec)], check=True)
        flag.write_text(digest)
    return binary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--current-env", action="store_true", help="Gunakan Python yang sudah disiapkan")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        raise SystemExit("Nomor port harus antara 1 sampai 65535.")
    if sys.version_info < (3,12):
        raise SystemExit("Gunakan Python 3.12 atau lebih baru.")
    if not args.current_env:
        command = [str(bootstrap()), "-B", str(HERE/"run.py"), "--current-env", *sys.argv[1:]]
        try:
            return subprocess.call(command)
        except KeyboardInterrupt:
            return 0
    if args.test:
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(ROOT))
        env.update(AI_MODE="demo", AI_PROVIDER="demo", AI_API_KEY="", GEMINI_API_KEY="",
                   ROUTER_API_KEY="", QDEMIC_9ROUTER="0", QDEMIC_GEMINI="0")
        for directory, tests in [(ROOT/"bendase", "tests"), (ROOT, "integration")]:
            subprocess.run([sys.executable,"-B","-m","pytest","-p","no:cacheprovider","-q",tests],
                           cwd=directory, env=env, check=True)
        return 0
    from build_ui import build as build_ui, check_status
    import shutil
    status = check_status()
    if status["needs_rebuild"]:
        print("Perubahan terdeteksi:", ", ".join(status["changed_files"][:8]), flush=True)
        if shutil.which("npm.cmd") or shutil.which("npm"):
            print("Membangun ulang UI dari frontend/ terbaru...", flush=True)
            try:
                build_ui()
            except Exception as exc:
                raise SystemExit(
                    f"Rebuild frontend gagal; build lama tidak dihapus. Perbaiki binding lalu jalankan python integration/build_ui.py.\n{exc}"
                )
        else:
            raise SystemExit(
                "Build belum lengkap atau berbeda dari sumber. Pulihkan pasangan frontend/ dan "
                "integration/ dari paket yang sama, atau bangun ulang dengan npm pada mesin pengembang."
            )
    from portal import serve
    try:
        serve(args.no_browser, args.port)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
