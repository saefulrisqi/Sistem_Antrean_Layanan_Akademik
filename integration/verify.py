"""Bandingkan isi berkas asli, termasuk setelah menjalankan tes."""
from pathlib import Path
import json
import hashlib
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def digest(path):
    raw = path.read_bytes()
    if path.suffix.lower() not in (".png",".jpeg",".jpg"):
        raw = raw.replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()


def verify():
    manifest = json.loads((HERE/"originals.json").read_text(encoding="utf-8"))
    changed = []
    frontend = ROOT / "frontend"
    extras = sorted(p.relative_to(ROOT).as_posix() for p in frontend.rglob("*")
                    if p.is_file() and not {"node_modules", "dist", ".git"}.intersection(p.relative_to(frontend).parts)
                    and p.relative_to(ROOT).as_posix() not in manifest)
    for name in extras:
        print("Tambahan di luar handoff:", name)
    for name, expected in manifest.items():
        path = ROOT / name
        if not path.is_file() or digest(path) != expected:
            changed.append(name)
    print(f"{len(manifest) - len(changed)}/{len(manifest)} berkas sesuai baseline commit eb5add5 + frontend final.")
    for name in changed:
        print("Berbeda atau tidak tersedia:", name)
    return not changed and not extras


if __name__ == "__main__":
    sys.exit(0 if verify() else 1)
