"""Bangun UI React dari salinan sementara frontend/ asli dengan binding fungsional."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT_SOURCE = ROOT / "frontend"
DEFAULT_OUT = HERE / "site"
MANIFEST_NAME = ".frontend_manifest.json"
LAYER_DIRS = ("services", "adapters", "hooks")
TRACKED_INTEGRATION_DIRS = ("services", "adapters", "hooks", "bindings")
EXCLUDED_DIRS = {"node_modules", "dist", ".git", "__pycache__"}

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from bindings.apply_bindings import BindingError, apply as apply_bindings  # noqa: E402


def _hash_file(path):
    raw = path.read_bytes()
    if path.suffix.lower() not in (".png", ".jpeg", ".jpg", ".gif", ".webp", ".ico"):
        raw = raw.replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()


def _collect_tree(base, prefix):
    files = {}
    if not base.is_dir():
        return files
    for item in sorted(base.rglob("*")):
        if not item.is_file():
            continue
        rel_parts = item.relative_to(base).parts
        if any(part in EXCLUDED_DIRS for part in rel_parts):
            continue
        rel = "/".join(rel_parts)
        files[f"{prefix}/{rel}"] = _hash_file(item)
    return files


def compute_manifest(source=DEFAULT_SOURCE):
    source = Path(source).resolve()
    files = _collect_tree(source, "frontend")
    for name in TRACKED_INTEGRATION_DIRS:
        files.update(_collect_tree(HERE / name, f"integration/{name}"))
    digest_input = json.dumps(files, sort_keys=True).encode("utf-8")
    return {
        "schema_version": 1,
        "combined_sha256": hashlib.sha256(digest_input).hexdigest(),
        "files": files,
    }


def check_status(source=DEFAULT_SOURCE, out=DEFAULT_OUT):
    out = Path(out).resolve()
    manifest_path = out / MANIFEST_NAME
    index_path = out / "index.html"
    current = compute_manifest(source)
    if not index_path.is_file() or not manifest_path.is_file():
        return {
            "needs_rebuild": True,
            "reason": "Build atau manifest frontend belum tersedia.",
            "changed_files": list(current["files"].keys())[:20],
            "current_hash": current["combined_sha256"],
            "built_hash": None,
        }
    built = json.loads(manifest_path.read_text(encoding="utf-8"))
    old_files = built.get("files", {})
    new_files = current["files"]
    changed = sorted(
        k for k in set(old_files) | set(new_files) if old_files.get(k) != new_files.get(k)
    )
    return {
        "needs_rebuild": bool(changed),
        "reason": "Sumber frontend atau binding berubah." if changed else "Build sudah terbaru.",
        "changed_files": changed,
        "current_hash": current["combined_sha256"],
        "built_hash": built.get("combined_sha256"),
    }


def _copy_frontend(source, work):
    for name in ("index.html", "package.json", "package-lock.json", "vite.config.js"):
        src_file = source / name
        if src_file.is_file():
            shutil.copy2(src_file, work / name)
    for name in ("src", "public"):
        src_dir = source / name
        if src_dir.is_dir():
            shutil.copytree(src_dir, work / name)


def _atomic_replace_dir(new_dir, out):
    backup = out.parent / f".{out.name}.bak"
    if backup.exists():
        shutil.rmtree(backup)
    if out.exists():
        out.rename(backup)
    try:
        new_dir.rename(out)
    except Exception:
        if backup.exists() and not out.exists():
            backup.rename(out)
        raise
    else:
        if backup.exists():
            shutil.rmtree(backup)


def _run_npm(npm, args, cwd):
    # Di Windows, subprocess dengan daftar argumen aman untuk path berspasi.
    subprocess.run([npm, *args], cwd=cwd, check=True)


def build(source=DEFAULT_SOURCE, out=DEFAULT_OUT, lint=False, spec_path=None):
    source = Path(source).resolve()
    out = Path(out).resolve()
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        raise RuntimeError("Pasang Node.js dan npm untuk membangun ulang UI.")
    if not (source / "package.json").is_file() or not (source / "src").is_dir():
        raise RuntimeError(f"Direktori frontend tidak valid: {source}")

    manifest = compute_manifest(source)
    out.parent.mkdir(parents=True, exist_ok=True)
    staged_out = out.parent / f".{out.name}.new"
    if staged_out.exists():
        shutil.rmtree(staged_out)

    try:
        with tempfile.TemporaryDirectory(prefix="qdemic-ui-") as temp:
            work = Path(temp)
            _copy_frontend(source, work)
            qdemic_dir = work / "src" / "_qdemic"
            for layer in LAYER_DIRS:
                shutil.copytree(HERE / layer, qdemic_dir / layer, dirs_exist_ok=True)

            if spec_path is not None:
                applied = apply_bindings(work, spec_path)
            else:
                applied = apply_bindings(work)
            print(f"Binding diterapkan: {len(applied)} anchor pada salinan staging.", flush=True)

            if (work / "package-lock.json").is_file():
                _run_npm(npm, ["ci", "--ignore-scripts", "--no-audit", "--no-fund"], work)
            else:
                _run_npm(npm, ["install", "--ignore-scripts", "--no-audit", "--no-fund"], work)

            if lint:
                npx = shutil.which("npx.cmd") or shutil.which("npx")
                if npx:
                    subprocess.run([npx, "oxlint", "src"], cwd=work, check=True)

            _run_npm(npm, ["run", "build"], work)
            shutil.copytree(work / "dist", staged_out)
            (staged_out / MANIFEST_NAME).write_text(
                json.dumps(manifest, indent=2, sort_keys=True),
                encoding="utf-8",
            )
        _atomic_replace_dir(staged_out, out)
    except Exception:
        if staged_out.exists():
            shutil.rmtree(staged_out)
        raise

    print(f"Build berhasil disimpan di: {out}", flush=True)
    return manifest


def main():
    parser = argparse.ArgumentParser(description="Build integrasi fungsional QDEMIC dari frontend/ asli.")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--spec", type=Path, default=None)
    parser.add_argument("--check", action="store_true", help="Periksa apakah frontend/ berubah sejak build terakhir.")
    parser.add_argument("--lint", action="store_true", help="Jalankan oxlint src pada direktori staging.")
    args = parser.parse_args()

    if args.check:
        status = check_status(args.source, args.out)
        print(json.dumps(status, indent=2, ensure_ascii=False))
        return 1 if status["needs_rebuild"] else 0

    try:
        build(source=args.source, out=args.out, lint=args.lint, spec_path=args.spec)
    except BindingError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"Build gagal (build lama yang valid dipertahankan): {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
