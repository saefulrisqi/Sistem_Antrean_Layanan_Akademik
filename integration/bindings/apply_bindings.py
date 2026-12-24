"""Mesin binding fungsional berbasis anchor teks eksak pada direktori staging."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_SPEC = HERE / "bindings.json"


class BindingError(RuntimeError):
    """Dilempar ketika satu atau lebih anchor frontend tidak cocok secara unik."""

    def __init__(self, failures):
        self.failures = failures
        lines = ["Binding frontend gagal diterapkan:"]
        for item in failures:
            lines.append(
                f"- [{item['binding_id']}] {item['file']} ({item['component']}): "
                f"{item['cause']} Rekomendasi: {item['recommendation']}"
            )
        super().__init__("\n".join(lines))


def load_spec(spec_path=DEFAULT_SPEC):
    return json.loads(Path(spec_path).read_text(encoding="utf-8"))


def apply(staging_root, spec_path=DEFAULT_SPEC):
    """Terapkan seluruh binding ke salinan frontend di staging_root tanpa regex."""
    root = Path(staging_root).resolve()
    spec = load_spec(spec_path)
    failures = []
    applied = []
    grouped = {}
    for entry in spec["bindings"]:
        grouped.setdefault(entry["file"], []).append(entry)

    for rel_path, entries in grouped.items():
        path = (root / rel_path).resolve()
        if root not in path.parents:
            failures.append({
                "binding_id": entries[0]["id"],
                "file": rel_path,
                "component": entries[0]["component"],
                "cause": "Jalur file berada di luar direktori staging.",
                "count": 0,
                "recommendation": "Gunakan jalur relatif di dalam frontend/.",
            })
            continue
        if not path.is_file():
            for entry in entries:
                failures.append({
                    "binding_id": entry["id"],
                    "file": rel_path,
                    "component": entry["component"],
                    "cause": "File sumber tidak ditemukan di frontend/.",
                    "count": 0,
                    "recommendation": entry["recommendation"],
                })
            continue

        text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        file_ok = True
        for entry in entries:
            target = entry["target"].replace("\r\n", "\n")
            count = text.count(target)
            if count != 1:
                file_ok = False
                failures.append({
                    "binding_id": entry["id"],
                    "file": rel_path,
                    "component": entry["component"],
                    "cause": f"Anchor ditemukan {count} kali (harus tepat 1 kali).",
                    "count": count,
                    "recommendation": entry["recommendation"],
                })
                continue
            text = text.replace(target, entry["replacement"], 1)
            applied.append(entry["id"])

        if file_ok:
            path.write_text(text, encoding="utf-8", newline="\n")

    if failures:
        raise BindingError(failures)
    return applied
