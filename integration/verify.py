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
    for name, expected in manifest.items():
        path = ROOT / name
        if not path.is_file() or digest(path) != expected:
            changed.append(name)
    print(f"{len(manifest) - len(changed)}/{len(manifest)} berkas sesuai baseline commit 192e263 (struktur desain(png)/).")
    for name in changed:
        print("Berbeda atau tidak tersedia:", name)
    return not changed


if __name__ == "__main__":
    sys.exit(0 if verify() else 1)
