"""Uji mekanisme binding fungsional, propagasi pembaruan frontend, dan keamanan build."""
import hashlib
import json
from pathlib import Path
import shutil
import pytest

import build_ui
from bindings.apply_bindings import BindingError, apply as apply_bindings
from portal import make_app
from tests.backend_core.conftest import Client

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FRONTEND = ROOT / "frontend"


def _copy_frontend(dest):
    shutil.copytree(FRONTEND, dest, ignore=shutil.ignore_patterns("node_modules", "dist"))
    return dest


def test_real_frontend_matches_originals_and_has_no_binding_errors(tmp_path):
    manifest = json.loads((HERE / "originals.json").read_text(encoding="utf-8"))
    for rel, expected in manifest.items():
        if rel.startswith("frontend/"):
            raw = (ROOT / rel).read_bytes()
            path = ROOT / rel
            if path.suffix.lower() not in (".png", ".jpeg", ".jpg"):
                raw = raw.replace(b"\r\n", b"\n")
            assert hashlib.sha256(raw).hexdigest() == expected, f"File asli berubah: {rel}"

    staging = _copy_frontend(tmp_path / "staging")
    applied = apply_bindings(staging)
    assert len(applied) >= 18


def test_check_status_and_propagation_on_temp_frontend(tmp_path):
    src = _copy_frontend(tmp_path / "fe")
    out = tmp_path / "site"

    # Build awal pada salinan sementara frontend
    build_ui.build(source=src, out=out)
    assert build_ui.check_status(source=src, out=out)["needs_rebuild"] is False

    # 1. Perubahan CSS, teks, logo, dan layout kompatibel harus terdeteksi & terbawa
    css_file = src / "src" / "index.css"
    css_file.write_text(
        css_file.read_text(encoding="utf-8") + "\n.qdemic-marker-css { border-color: #123456; }\n",
        encoding="utf-8",
    )
    auth_file = src / "src" / "pages" / "auth" / "AuthPage.jsx"
    auth_file.write_text(
        auth_file.read_text(encoding="utf-8").replace(
            "Queue and Digital Management for Education and Campus",
            "Queue and Digital Management for Education and Campus (MARKER-TEKS-REBUILD)",
        ),
        encoding="utf-8",
    )
    sidebar_file = src / "src" / "components" / "navigation" / "AppShell.jsx"
    sidebar_file.write_text(
        sidebar_file.read_text(encoding="utf-8").replace(
            "</aside>",
            '  <div data-layout-marker="LAYOUT-OK" hidden />\n    </aside>',
        ),
        encoding="utf-8",
    )
    logo_bytes = b"\x89PNG\r\n\x1a\nMARKER_LOGO_V2"
    (src / "public" / "qdemic-icon.png").write_bytes(logo_bytes)

    status = build_ui.check_status(source=src, out=out)
    assert status["needs_rebuild"] is True
    assert "frontend/src/index.css" in status["changed_files"]
    assert "frontend/src/pages/auth/AuthPage.jsx" in status["changed_files"]
    assert "frontend/src/components/navigation/AppShell.jsx" in status["changed_files"]
    assert "frontend/public/qdemic-icon.png" in status["changed_files"]

    build_ui.build(source=src, out=out)
    assert build_ui.check_status(source=src, out=out)["needs_rebuild"] is False

    built_css = "\n".join(p.read_text(encoding="utf-8") for p in (out / "assets").glob("*.css"))
    built_js = "\n".join(p.read_text(encoding="utf-8") for p in (out / "assets").glob("*.js"))
    assert ".qdemic-marker-css" in built_css
    assert "MARKER-TEKS-REBUILD" in built_js
    assert "LAYOUT-OK" in built_js
    assert (out / "qdemic-icon.png").read_bytes() == logo_bytes


def test_broken_binding_reports_details_and_preserves_valid_site(tmp_path):
    src = _copy_frontend(tmp_path / "fe")
    out = tmp_path / "site"
    out.mkdir()
    marker_html = "<!doctype html><title>BUILD-VALID-LAMA</title>"
    (out / "index.html").write_text(marker_html, encoding="utf-8")

    auth = src / "src" / "pages" / "auth" / "AuthPage.jsx"
    auth.write_text(
        auth.read_text(encoding="utf-8").replace(
            "function handleSubmit(e)",
            "function submitBerubah(e)",
        ),
        encoding="utf-8",
    )

    with pytest.raises(BindingError) as exc_info:
        build_ui.build(source=src, out=out)

    msg = str(exc_info.value)
    assert "src/pages/auth/AuthPage.jsx" in msg
    assert "Auth" in msg
    assert "auth-submit-handler" in msg
    assert "Rekomendasi:" in msg
    assert (out / "index.html").read_text(encoding="utf-8") == marker_html
    assert not (tmp_path / ".site.new").exists()
    assert not (tmp_path / ".site.bak").exists()


def test_duplicate_anchor_is_rejected(tmp_path):
    src = _copy_frontend(tmp_path / "fe")
    navbar = src / "src" / "components" / "navigation" / "AppShell.jsx"
    content = navbar.read_text(encoding="utf-8")
    navbar.write_text(content + "\n// import { Icons } from \"../ui/Icons\";\n", encoding="utf-8")

    with pytest.raises(BindingError) as exc_info:
        apply_bindings(src)

    assert exc_info.value.failures[0]["count"] == 2
    assert exc_info.value.failures[0]["binding_id"] == "shell-import"


def test_admin_adapter_has_no_hardcoded_password():
    adapter_text = (HERE / "adapters" / "adminAdapter.js").read_text(encoding="utf-8")
    assert "QDEMIC-Temp123!" not in adapter_text
    assert "Kata sandi awal wajib diisi minimal 8 karakter" in adapter_text


def test_visualisasi_binding_keeps_high_weight_3_and_low_weight_1(tmp_path):
    staging = _copy_frontend(tmp_path / "staging")
    apply_bindings(staging)
    vis = (staging / "src" / "utils" / "format.js").read_text(encoding="utf-8")
    assert "LOW: 1, MEDIUM: 2, HIGH: 3" in " ".join(vis.split())
    assert "PRIORITY_RANK" not in " ".join(vis.split())


def test_live_backend_contracts_used_by_bindings(tmp_path, monkeypatch):
    monkeypatch.delenv("QDEMIC_9ROUTER", raising=False)
    app = make_app(tmp_path, "StrongPass#123")
    student = Client(app)
    assert student.login("MHS001", "StrongPass#123").status_code == 200
    assert student.get("/me").json["role_code"] == "STUDENT"
    assert student.get("/student/summary").status_code == 200

    created = student.write(
        "/tickets",
        {
            "service_id": 108,
            "description": "Apa syarat konsultasi tugas akhir?",
            "form_data": {
                "nim": "231001",
                "judul_tugas_akhir": "Antrean Kampus",
                "topik_konsultasi": "Syarat konsultasi",
            },
        },
    )
    assert created.status_code == 201
    tid = created.json["ticket_id"]
    summary = student.get("/student/summary").json
    assert summary["positions"][str(tid)] == 1
    assert str(tid) in summary["estimates"]

    admin = Client(app)
    assert admin.login("ADM001", "StrongPass#123").status_code == 200
    assert admin.get("/admin/reports?format=json").json["total"] == 1
    assert len(admin.get("/admin/agents").json["items"]) == 7
    assert len(admin.get("/admin/queue").json["ordered_queue"]) == 1
    assert admin.write("/admin/simulations", {"max_concurrency": 3, "enable_aging": True}).status_code == 200
    for fmt in ("pdf", "xlsx"):
        res = admin.get(f"/admin/reports?format={fmt}")
        assert res.status_code == 200 and len(res.data) > 100
