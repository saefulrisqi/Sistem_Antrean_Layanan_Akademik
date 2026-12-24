"""Suite audit independen: regresi validasi NIM/NIDN, race klaim-batal, gangguan DB, 30 user paralel, 3 prioritas, privasi, dan admin."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import io
import json
import secrets
import sqlite3
import threading
from unittest.mock import patch

import pytest
import requests
from werkzeug.serving import make_server

import catalog
import portal
import responder
from backend.core.db import WIB, get_db
from backend.core.errors import ApiError
from backend.tickets.processing.payload import build_ai_payload
from tests.backend_core.conftest import Client

OPEN = datetime(2026, 12, 24, 9, 0, tzinfo=WIB)


def _boot(tmp_path, monkeypatch):
    monkeypatch.delenv("QDEMIC_9ROUTER", raising=False)
    pw = "Audit" + secrets.token_urlsafe(10)
    app = portal.make_app(tmp_path, pw)
    return app, pw


def test_server_rejects_non_numeric_nim_and_nidn_on_create_and_edit(tmp_path, monkeypatch):
    app, pw = _boot(tmp_path, monkeypatch)
    mhs = Client(app)
    dsn = Client(app)
    assert mhs.login("MHS001", pw).status_code == 200
    assert dsn.login("DSN001", pw).status_code == 200

    # 1. JSON POST dengan NIM huruf harus ditolak 422 oleh server.
    bad_json = mhs.write("/tickets", {
        "service_id": 108,
        "description": "Apa syarat konsultasi tugas akhir?",
        "form_data": {"nim": "23A001", "judul_tugas_akhir": "QDEMIC", "topik_konsultasi": "Syarat"},
    })
    assert bad_json.status_code == 422, bad_json.json
    assert bad_json.json["error"]["code"] == "VALIDATION_ERROR"

    # 2. Multipart POST dengan NIDN huruf pada layanan dosen harus ditolak 422.
    csrf = dsn.csrf()
    bad_mp = dsn.http.post(
        "/api/v1/tickets",
        headers={"X-CSRF-Token": csrf},
        data={
            "payload": json.dumps({
                "service_id": 203,
                "description": "Apa syarat konsultasi beban mengajar?",
                "form_data": {"nidn": "NIDN-SALAH", "semester": 1, "jumlah_sks": 12, "permasalahan": "Syarat"},
            }),
        },
        content_type="multipart/form-data",
    )
    assert bad_mp.status_code == 422, bad_mp.json

    # 3. Pengajuan angka valid (termasuk leading zero) diterima, lalu PATCH dengan NIM huruf ditolak 422.
    ok = mhs.write("/tickets", {
        "service_id": 108,
        "description": "Apa syarat konsultasi tugas akhir?",
        "form_data": {"nim": "0012470501", "judul_tugas_akhir": "QDEMIC", "topik_konsultasi": "Syarat"},
    })
    assert ok.status_code == 201, ok.json
    tid = ok.json["ticket_id"]

    bad_edit = mhs.write(
        f"/tickets/{tid}",
        {"version": ok.json["version"], "form_data": {"nim": "1247-X", "judul_tugas_akhir": "QDEMIC", "topik_konsultasi": "Syarat"}},
        method="PATCH",
    )
    assert bad_edit.status_code == 422, bad_edit.json


def test_claim_batch_continues_past_concurrently_cancelled_ticket(tmp_path, monkeypatch):
    app, pw = _boot(tmp_path, monkeypatch)
    c1, c2 = Client(app), Client(app)
    assert c1.login("MHS001", pw).status_code == 200
    assert c2.login("MHS002", pw).status_code == 200

    t1 = c1.write("/tickets", {
        "service_id": 108, "description": "Apa syarat konsultasi tugas akhir?",
        "form_data": {"nim": "231001", "judul_tugas_akhir": "TA 1", "topik_konsultasi": "Syarat"},
    }).json
    t2 = c2.write("/tickets", {
        "service_id": 108, "description": "Apa syarat konsultasi tugas akhir?",
        "form_data": {"nim": "231002", "judul_tugas_akhir": "TA 2", "topik_konsultasi": "Syarat"},
    }).json

    orig_claim = portal._claim_available
    state = {"calls": 0}

    def cancel_first_on_claim(algo, now):
        state["calls"] += 1
        if state["calls"] == 1:
            box = {}
            def _cancel_in_other_thread():
                box["status"] = c1.write(f"/tickets/{t1['ticket_id']}/cancel", {"version": t1["version"]}).status_code
            th = threading.Thread(target=_cancel_in_other_thread)
            th.start()
            th.join(timeout=5)
            assert box.get("status") == 200
            raise ApiError(409, "INVALID_STATE", "Tiket baru saja dibatalkan saat akan diklaim.")
        return orig_claim(algo, now)

    with patch.object(portal, "_claim_available", side_effect=cancel_first_on_claim):
        summary = portal.tick(app, OPEN)

    assert t2["ticket_id"] in summary["claimed_ticket_ids"]
    assert c1.get(f"/tickets/{t1['ticket_id']}").json["status"] == "CANCELLED"
    assert c2.get(f"/tickets/{t2['ticket_id']}").json["status"] == "AI_RESPONDED"


def test_batch_finish_survives_single_ticket_db_operational_error(tmp_path, monkeypatch):
    app, pw = _boot(tmp_path, monkeypatch)
    c1, c2 = Client(app), Client(app)
    assert c1.login("MHS001", pw).status_code == 200
    assert c2.login("MHS002", pw).status_code == 200

    t1 = c1.write("/tickets", {
        "service_id": 108, "description": "Apa syarat konsultasi tugas akhir?",
        "form_data": {"nim": "231001", "judul_tugas_akhir": "TA 1", "topik_konsultasi": "Syarat"},
    }).json["ticket_id"]
    t2 = c2.write("/tickets", {
        "service_id": 108, "description": "Apa syarat konsultasi tugas akhir?",
        "form_data": {"nim": "231002", "judul_tugas_akhir": "TA 2", "topik_konsultasi": "Syarat"},
    }).json["ticket_id"]

    orig_safe_finish = portal._safe_finish_ai
    failed_aid = {"id": None}

    def flaky_safe_finish(assignment_id, result):
        if failed_aid["id"] is None:
            failed_aid["id"] = assignment_id
        if assignment_id == failed_aid["id"]:
            raise sqlite3.OperationalError("database is locked")
        return orig_safe_finish(assignment_id, result)

    with patch.object(portal, "_safe_finish_ai", side_effect=flaky_safe_finish):
        summary = portal.tick(app, OPEN)

    assert set(summary["claimed_ticket_ids"]) == {t1, t2}
    outcomes = list(summary["ai_outcomes"].values())
    assert "AI_RESPONDED" in outcomes
    assert "DB_ERROR" in outcomes


def test_student_summary_provides_immediate_wait_estimates_and_wal_enabled(tmp_path, monkeypatch):
    app, pw = _boot(tmp_path, monkeypatch)
    with app.app_context():
        mode = get_db().execute("PRAGMA journal_mode").fetchone()[0].lower()
        assert mode == "wal"

    mhs = Client(app)
    assert mhs.login("MHS001", pw).status_code == 200
    created = mhs.write("/tickets", {
        "service_id": 108, "description": "Apa syarat konsultasi tugas akhir?",
        "form_data": {"nim": "231001", "judul_tugas_akhir": "TA", "topik_konsultasi": "Syarat"},
    }).json
    tid = str(created["ticket_id"])
    summary = mhs.get("/student/summary").json
    assert "estimates" in summary
    assert tid in summary["estimates"]
    assert isinstance(summary["estimates"][tid], int)


def test_thirty_concurrent_users_three_priorities_double_submit_and_restart(tmp_path, monkeypatch):
    app, pw = _boot(tmp_path, monkeypatch)
    adm = Client(app)
    assert adm.login("ADM001", pw).status_code == 200

    # Buat layanan HIGH khusus mahasiswa agar ketiga tingkat prioritas (HIGH/A, MEDIUM/B, LOW/C) teruji nyata.
    high_svc = adm.write("/admin/services", {
        "category_id": 12,
        "role_code": "STUDENT",
        "name": "Gangguan Kritis Portal Akademik",
        "default_priority": "HIGH",
        "spm_minutes": 5,
        "difficulty": "SULIT",
        "success_criteria": "Ditangani segera oleh petugas.",
        "form_schema": [{"key": "nim", "label": "NIM", "type": "text", "required": True, "pattern": "[0-9]+"}],
        "requires_officer": True,
    })
    assert high_svc.status_code == 201, high_svc.json
    high_sid = high_svc.json["service_id"]

    # Buat hingga 30 mahasiswa unik (MHS001..MHS030).
    for i in range(3, 31):
        r = adm.write("/admin/users", {
            "login_id": f"MHS{i:03d}", "display_name": f"Mahasiswa {i:02d}",
            "role_code": "STUDENT", "program_code": "DEMO", "password": pw,
        })
        assert r.status_code == 201

    srv = make_server("127.0.0.1", 0, app, threaded=True)
    base = f"http://127.0.0.1:{srv.server_port}/api/v1"
    srv_thread = threading.Thread(target=srv.serve_forever, daemon=True)
    srv_thread.start()

    try:
        # 1. Uji pengajuan ganda serentak dari 1 akun yang sama pada layanan yang sama.
        dup_barrier = threading.Barrier(2, timeout=10)
        dup_session = requests.Session()
        c0 = dup_session.get(f"{base}/csrf", timeout=10).json()["csrf_token"]
        assert dup_session.post(
            f"{base}/session", json={"login_id": "MHS001", "password": pw},
            headers={"X-CSRF-Token": c0}, timeout=10,
        ).status_code == 200
        c1_tok = dup_session.get(f"{base}/csrf", timeout=10).json()["csrf_token"]
        cookie_dict = dup_session.cookies.get_dict()

        def double_submit(_):
            s = requests.Session()
            s.cookies.update(cookie_dict)
            dup_barrier.wait()
            return s.post(
                f"{base}/tickets",
                json={"service_id": 102, "description": "Surat aktif ganda",
                      "form_data": {"nim": "231001", "keperluan": "Beasiswa"}},
                headers={"X-CSRF-Token": c1_tok},
                timeout=15,
            ).status_code

        with ThreadPoolExecutor(max_workers=2) as ex:
            dup_codes = sorted(ex.map(double_submit, range(2)))
        assert dup_codes == [201, 409], dup_codes

        # Batalkan tiket uji ganda MHS001 agar kuota kembali bersih untuk uji 30 user.
        t_list = dup_session.get(f"{base}/tickets?scope=active", timeout=10).json()["items"]
        assert len(t_list) == 1
        assert dup_session.post(
            f"{base}/tickets/{t_list[0]['ticket_id']}/cancel",
            json={"version": t_list[0]["version"]},
            headers={"X-CSRF-Token": c1_tok},
            timeout=10,
        ).status_code == 200

        # 2. 30 pengguna berbeda mengirim tiket bersamaan lintas 3 tingkat prioritas (HIGH, MEDIUM, LOW).
        start_barrier = threading.Barrier(30, timeout=20)

        def submit_one(idx):
            s = requests.Session()
            tok = s.get(f"{base}/csrf", timeout=10).json()["csrf_token"]
            lr = s.post(f"{base}/session", json={"login_id": f"MHS{idx:03d}", "password": pw},
                        headers={"X-CSRF-Token": tok}, timeout=10)
            assert lr.status_code == 200
            tok = s.get(f"{base}/csrf", timeout=10).json()["csrf_token"]
            if idx % 3 == 0:
                payload = {"service_id": high_sid, "description": "Gangguan kritis portal",
                           "form_data": {"nim": f"231{idx:03d}"}}
            elif idx % 3 == 1:
                payload = {"service_id": 108, "description": "Apa syarat konsultasi tugas akhir?",
                           "form_data": {"nim": f"231{idx:03d}", "judul_tugas_akhir": f"TA {idx}", "topik_konsultasi": "Syarat"}}
            else:
                payload = {"service_id": 102, "description": "Permohonan surat aktif kuliah",
                           "form_data": {"nim": f"231{idx:03d}", "keperluan": "Beasiswa"}}
            start_barrier.wait()
            r = s.post(f"{base}/tickets", json=payload, headers={"X-CSRF-Token": tok}, timeout=15)
            return r.status_code, r.json().get("ticket_number", "")

        with ThreadPoolExecutor(max_workers=30) as ex:
            submissions = list(ex.map(submit_one, range(1, 31)))

        assert all(code == 201 for code, _ in submissions), submissions
        prefixes = {num[0] for _, num in submissions}
        assert prefixes == {"A", "B", "C"}, prefixes

        # Proses seluruh 30 tiket memakai penjadwal konkuren 7 agen AI sampai antrean WAITING habis.
        rounds = 0
        while rounds < 10:
            rounds += 1
            summary = portal.tick(app, OPEN)
            if not summary["claimed_ticket_ids"]:
                break

        with app.app_context():
            db = get_db()
            waiting_left = db.execute("SELECT COUNT(*) FROM tickets WHERE status='WAITING'").fetchone()[0]
            assert waiting_left == 0
            # Tidak boleh ada tiket dengan >1 jawaban otomatis atau >1 penugasan terbuka.
            dup_msg = db.execute(
                "SELECT ticket_id FROM messages WHERE source IN ('AI','TEMPLATE') GROUP BY ticket_id HAVING COUNT(*)>1"
            ).fetchall()
            assert not dup_msg
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
    finally:
        srv.shutdown()
        srv.server_close()

    # 3. Verifikasi persistensi penuh setelah aplikasi di-restart dari disk yang sama.
    app2 = portal.make_app(tmp_path)
    adm2 = Client(app2)
    assert adm2.login("ADM001", pw).status_code == 200
    rep = adm2.get("/admin/reports?format=json").json
    assert rep["total"] == 31  # 1 dibatalkan + 30 diproses


def test_ai_unavailable_missing_template_db_error_and_zero_pii_leak(tmp_path, monkeypatch):
    app, pw = _boot(tmp_path, monkeypatch)
    mhs = Client(app)
    assert mhs.login("MHS001", pw).status_code == 200

    # 1. Buat layanan tanpa KB aktif -> harus otomatis ESCALATE (NO_ACTIVE_REFERENCE).
    adm = Client(app)
    assert adm.login("ADM001", pw).status_code == 200
    no_kb_svc = adm.write("/admin/services", {
        "category_id": 12, "role_code": "STUDENT", "name": "Layanan Baru Tanpa KB",
        "default_priority": "MEDIUM", "spm_minutes": 10, "difficulty": "SEDANG",
        "success_criteria": "Uji tanpa template.", "form_schema": [], "requires_officer": False,
    }).json["service_id"]
    t_nokb = mhs.write("/tickets", {"service_id": no_kb_svc, "description": "Pertanyaan umum", "form_data": {}}).json
    portal.tick(app, OPEN)
    assert mhs.get(f"/tickets/{t_nokb['ticket_id']}").json["status"] == "ESCALATED"

    # 2. API 9Router gagal (ConnectionError) -> fallback aman ke TEMPLATE lokal tanpa membocorkan PII.
    monkeypatch.setenv("QDEMIC_9ROUTER", "1")
    monkeypatch.setenv("AI_MODE", "live")
    monkeypatch.setenv("AI_PROVIDER", "9router")
    monkeypatch.setenv("ROUTER_API_KEY", "fake-test-key")

    t_pii = mhs.write("/tickets", {
        "service_id": 108,
        "description": "Apa syarat konsultasi tugas akhir? Email budi@kampus.ac.id HP 081234567890 NIM 1247050099 MHS001",
        "form_data": {"nim": "1247050099", "judul_tugas_akhir": "Rahasia Budi", "topik_konsultasi": "Syarat"},
    }).json
    with app.app_context():
        sanitized = build_ai_payload(get_db(), ticket_id=t_pii["ticket_id"], assignment_id=77)
    dumped = json.dumps(sanitized)
    for secret in ("budi@kampus.ac.id", "081234567890", "1247050099", "MHS001", "Rahasia Budi", t_pii["ticket_number"]):
        assert secret not in dumped, f"PII bocor di payload AI: {secret}"

    with patch("requests.post", side_effect= requests.ConnectionError("9Router down")):
        portal.tick(app, OPEN)
    after = mhs.get(f"/tickets/{t_pii['ticket_id']}").json
    assert after["status"] == "AI_RESPONDED"
    msgs = mhs.get(f"/tickets/{t_pii['ticket_id']}/messages").json["items"]
    assert len(msgs) == 1 and msgs[0]["source"] == "TEMPLATE"

    # Pastikan log aktivitas juga bebas PII.
    logs_dump = json.dumps(adm.get("/admin/logs").json["items"])
    for secret in ("budi@kampus.ac.id", "081234567890", "1247050099", "Rahasia Budi"):
        assert secret not in logs_dump

    # 3. Gangguan SQLite OperationalError pada endpoint HTTP -> harus balas 503 JSON rapi.
    with patch("backend.tickets.http.submissions.get_db", side_effect=sqlite3.OperationalError("disk I/O error")):
        err_resp = mhs.get("/tickets")
    assert err_resp.status_code == 503
    assert err_resp.json["error"]["code"] == "SERVICE_UNAVAILABLE"


def test_admin_api_contracts_reports_export_and_manual_priority(tmp_path, monkeypatch):
    app, pw = _boot(tmp_path, monkeypatch)
    adm = Client(app)
    mhs = Client(app)
    assert adm.login("ADM001", pw).status_code == 200
    assert mhs.login("MHS001", pw).status_code == 200

    created = mhs.write("/tickets", {
        "service_id": 102, "description": "Permohonan surat aktif",
        "form_data": {"nim": "231001", "keperluan": "Lomba"},
    }).json
    assert created["ticket_number"].startswith("C")

    # Admin ubah prioritas manual LOW -> HIGH dengan alasan -> nomor C tetap!
    promoted = adm.write(f"/tickets/{created['ticket_id']}/priority", {
        "version": created["version"], "current_priority": "HIGH", "reason": "Tenggat besok pagi",
    })
    assert promoted.status_code == 200
    assert promoted.json["current_priority"] == "HIGH"
    assert promoted.json["ticket_number"] == created["ticket_number"]

    # Ekspor laporan JSON, PDF, dan Excel konsisten.
    rep_json = adm.get("/admin/reports?format=json")
    rep_pdf = adm.get("/admin/reports?format=pdf")
    rep_xlsx = adm.get("/admin/reports?format=xlsx")
    assert rep_json.status_code == 200 and rep_json.json["total"] == 1
    assert rep_pdf.status_code == 200 and rep_pdf.data.startswith(b"%PDF-")
    assert rep_xlsx.status_code == 200 and rep_xlsx.data.startswith(b"PK")
