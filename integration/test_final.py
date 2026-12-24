"""Regresi untuk serah terima empat peran. Hanya transport provider yang dipalsukan."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
import json
import runpy
import secrets
import sys
from unittest.mock import Mock, patch

import pytest
import requests

from ai import config, integration
from backend.core.db import get_db, WIB
from tests.backend_core.conftest import Client
import build_ui
import catalog
from portal import make_app, tick
import responder
from test_ai_bba86ea import PAYLOAD

HERE = Path(__file__).resolve().parent
OPEN = datetime(2026, 12, 24, 10, tzinfo=WIB)


@pytest.mark.parametrize("provider", ["gemini", "9router"])
@pytest.mark.parametrize("status", [200, 400, 429, 503, "timeout", "invalid"])
def test_strict_style_transport(monkeypatch, provider, status):
    for name in ("GEMINI", "9ROUTER"):
        monkeypatch.setenv("QDEMIC_" + name, "0")
    for mod in (config, integration):
        for key, value in dict(AI_PROVIDER=provider, AI_MODE="live", GEMINI_API_KEY="mock",
                               ROUTER_API_KEY="mock").items():
            monkeypatch.setattr(mod, key, value)
    result = "PANDUAN" if status != "invalid" else "Peraturan baru dari luar"
    response = Mock(status_code=200 if status == "invalid" else status)
    response.json.return_value = {
        "candidates": [{"content": {"parts": [{"text": result}]}}],
        "choices": [{"message": {"content": result}}],
    }
    payload = dict(PAYLOAD, question="Apa syarat konsultasi tugas akhir NIM 231001999? Ani a@b.id T-321",
                   attachments=["nilai.pdf"], user_id=25, ticket_number="T-321")
    with patch.object(integration, "_call_llm", side_effect=AssertionError) as raw, \
            patch("requests.post", return_value=response) as send:
        if status == "timeout":
            send.side_effect = requests.Timeout()
        assert responder.answer(payload)["kind"] == "TEMPLATE"
        assert not send.called
        monkeypatch.setenv("QDEMIC_" + provider.upper(), "1")
        with ThreadPoolExecutor(max_workers=7) as pool:
            answers = list(pool.map(responder.answer, [payload]*14))
        assert send.call_count == 14 and not raw.called
        for call in send.call_args_list:
            assert call.kwargs["allow_redirects"] is False
            body = json.dumps(call.kwargs["json"])
            assert "persyaratan" in body
            assert all(secret not in body for secret in ("231001999", "Ani", "a@b.id", "T-321",
                                                        "nilai.pdf", "tugas akhir", "Proposal", "assignment"))
        assert all(a["kind"] == ("AI" if status == 200 else "TEMPLATE") for a in answers)
        assert all("Peraturan baru" not in a["body"] for a in answers)
        monkeypatch.setenv("QDEMIC_" + ("GEMINI" if provider == "9router" else "9ROUTER"), "1")
        assert responder.answer(payload)["kind"] == "TEMPLATE" and send.call_count == 14
        assert catalog.answer(payload)["kind"] == "TEMPLATE"


def test_legacy_9router_script_without_network(monkeypatch, capsys):
    """Adapter nama argumen lama khusus pengujian upstream. AIService tetap asli."""
    from ai import ai_service
    service = ai_service.AIService
    process = service.process_request

    def accept_legacy(self, *args, **kw):
        if "knowledge_base" in kw:
            kw["kb"] = kw.pop("knowledge_base")
        return process(self, *args, **kw)

    monkeypatch.setitem(sys.modules, "ai_service", ai_service)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setattr(service, "process_request", accept_legacy)
    monkeypatch.setattr(ai_service, "AI_MODE", "live")
    monkeypatch.setattr(ai_service, "AI_PROVIDER", "9router")
    monkeypatch.setattr(ai_service, "ROUTER_API_KEY", "mock")
    response = Mock(status_code=200)
    response.iter_lines.return_value = [b'data: {"choices":[{"delta":{"content":"Jawaban uji terisolasi"}}]}']
    with patch("requests.post", return_value=response) as send:
        runpy.run_path(str(HERE.parent / "ai/test_9router.py"), run_name="__main__")
    assert send.call_count == 1
    assert '"kind": "ANSWER"' in capsys.readouterr().out


def test_officer_claim_release_redaction_and_dashboard(tmp_path):
    pw = secrets.token_urlsafe()
    app = make_app(tmp_path, pw)
    def login(code):
        client = Client(app)
        assert client.login(code, pw).status_code == 200
        return client

    admin, student, teacher = map(login, ("ADM001", "MHS001", "DSN001"))
    assert student.get("/lecturer/summary").status_code == 403
    assert teacher.get("/lecturer/summary").status_code == 200
    assert teacher.get("/officer/peers").status_code == 403
    assert admin.patch("/admin/users/10", program_code="LAIN").status_code == 200
    assert admin.patch("/admin/users/9", is_active=False).status_code == 200
    result = student.write("/tickets", {"service_id": 102, "description": "Surat aktif kuliah",
                           "form_data": {"nim": "235678", "keperluan": "Beasiswa"}})
    assert result.status_code == 201
    tid = result.json["ticket_id"]
    path = f"/tickets/{tid}"
    queue = admin.get("/admin/queue").json
    assert [s["ordered"][0]["curr"] for s in queue["aging_preview"]] == ["LOW", "MEDIUM", "HIGH"]
    assert student.get(path).json["current_priority"] == "LOW"
    tick(app, OPEN)
    with app.app_context():
        db = get_db()
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert len(db.execute("SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()) == 16
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        who = db.execute("SELECT login_id FROM users JOIN assignments ON user_id=officer_id WHERE ended_at IS NULL").fetchone()[0]
    o, other = login(who), login(who)
    uid = o.get("/me").json["user_id"]
    peers = o.get("/officer/peers").json["items"]
    assert {p["officer_id"] for p in peers} == {5,6,7,8} - {uid}
    assert all(set(p) == {"display_name", "officer_id"} for p in peers)
    assert login("PTG006").get("/officer/tickets").json["total"] == 0
    summary = login(peers[0]["display_name"]).get("/officer/tickets").json["items"][0]
    assert not {"user_id", "applicant_name", "description", "needs_attention", "form_data"} & summary.keys()
    version = o.get(path).json["version"]
    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(lambda c: c.write(path + "/accept", {"version": version}).status_code, [o, other]))
    assert sorted(codes) == [200,409]
    assert student.write(path + "/messages", {"body":"Masih perlu bantuan"}).status_code == 201
    assert o.get("/officer/tickets").json["items"][0]["needs_attention"]
    assert o.write(path + "/messages", {"body":"Sedang diperiksa"}).status_code == 201
    assert not o.get(path).json["needs_attention"]
    assert student.get(path + "/messages").json["items"][-1]["sender_role"] == "OFFICER"
    assert admin.patch("/admin/users/" + str(uid), is_active=False).status_code == 200
    assert o.get("/me").status_code == other.get("/officer/peers").status_code == 401
    assert Client(app).login(who,pw).status_code == 401
    assert student.get(path).json["status"] == "ESCALATED"
    with app.app_context():
        assert get_db().execute("SELECT count(*) FROM assignments WHERE outcome='OFFICER_DEACTIVATED'").fetchone()[0] == 1
        assert get_db().execute("SELECT count(*) FROM assignments WHERE ended_at IS NULL").fetchone()[0] == 1


def test_invalid_schema_session_and_ownership(tmp_path):
    pw = secrets.token_urlsafe()
    app = make_app(tmp_path, pw)
    student, other, admin = Client(app), Client(app), Client(app)
    for c, name in ((student,"MHS001"), (other,"MHS002"), (admin,"ADM001")):
        assert c.login(name,pw).status_code == 200
    assert admin.patch("/admin/users/3", password="tiny").status_code == 422
    assert admin.patch("/admin/services/108", form_schema=[dict(key="x",label="x",required=True,type="text",pattern="[")]).status_code == 422
    item = student.write("/tickets", {"service_id":108,"description":"Syarat tugas akhir",
                        "form_data":{"nim":"123","judul_tugas_akhir":"Antrean","topik_konsultasi":"Syarat"}})
    path = "/tickets/" + str(item.json["ticket_id"])
    assert other.patch(path, form_data={"nim":"abc"},version=1).status_code == 403
    assert student.get(path).headers["Cache-Control"] == "no-store"
    assert student.get("/tickets/99999999999999999999999").status_code == 422
    assert student.write(path+"/cancel",{"version":1},token="salah").status_code == 403
    sessions = app.extensions["qdemic_sessions"]
    with sessions.lock:
        for sid, (user_id, _) in sessions.records.items():
            sessions.records[sid] = (user_id, 0)
    assert student.get("/me").status_code == 401


def test_prebuilt_assets_checked(tmp_path):
    import shutil
    out = tmp_path / "site"
    shutil.copytree(HERE / "site", out)
    assert not build_ui.check_status(out=out)["needs_rebuild"]
    js = next((out / "assets").glob("*.js"))
    text = js.read_text("utf8")
    assert all(value not in text for value in ("devFixture", "GEMINI_API_KEY", "ROUTER_API_KEY", "api.9router.com"))
    js.write_text(text + " ", "utf8")
    assert build_ui.check_status(out=out)["needs_rebuild"]
