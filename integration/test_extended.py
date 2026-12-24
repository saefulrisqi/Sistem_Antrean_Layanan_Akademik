"""Uji lanjutan: konkurensi 7 agen, aging kalender, transfer, FIFO U28, keamanan, dan edge case."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import secrets
import socket
import threading
from unittest.mock import patch

import pytest

import catalog
import portal
import queue_bridge
import responder
from backend.core.db import WIB, get_db
from tests.backend_core.conftest import Client

MON_14 = datetime(2026, 12, 21, 14, 0, tzinfo=WIB)
TUE_0859 = datetime(2026, 12, 22, 8, 59, tzinfo=WIB)
TUE_0900 = datetime(2026, 12, 22, 9, 0, tzinfo=WIB)
TUE_1200 = datetime(2026, 12, 22, 12, 0, tzinfo=WIB)
OPEN = datetime(2026, 12, 24, 9, 0, tzinfo=WIB)


def _setup_app(tmp_path, monkeypatch):
    monkeypatch.delenv("QDEMIC_9ROUTER", raising=False)
    password = secrets.token_urlsafe()
    app = portal.make_app(tmp_path, password)
    return app, password


def _submit(client, sid, desc, form):
    r = client.write("/tickets", {"service_id": sid, "description": desc, "form_data": form})
    return r


def test_seven_agents_parallel_no_double_claim(tmp_path, monkeypatch):
    app, password = _setup_app(tmp_path, monkeypatch)
    admin = Client(app)
    assert admin.login("ADM001", password).status_code == 200
    extra = admin.write("/admin/users", {
        "login_id": "MHS003", "display_name": "Mahasiswa 3",
        "role_code": "STUDENT", "program_code": "DEMO", "password": password,
    })
    assert extra.status_code == 201

    clients = []
    for login in ("MHS001", "MHS002", "MHS003"):
        c = Client(app)
        assert c.login(login, password).status_code == 200
        clients.append(c)

    ticket_ids = []
    payloads = [
        (101, "Apa syarat pengisian KRS?", {"nim": "231001", "semester": 3, "mata_kuliah": "ASD"}),
        (106, "Bagaimana cara melaporkan kendala perkuliahan?",
         {"nim": "231001", "mata_kuliah": "ASD", "jenis_kendala": "Jadwal", "deskripsi": "Panduan"}),
        (108, "Apa syarat konsultasi tugas akhir?",
         {"nim": "231001", "judul_tugas_akhir": "QDEMIC", "topik_konsultasi": "Syarat"}),
    ]
    for c in clients[:2]:
        for sid, desc, form in payloads:
            r = _submit(c, sid, desc, form)
            assert r.status_code == 201, r.json
            ticket_ids.append(r.json["ticket_id"])
    r = _submit(clients[2], *payloads[2])
    assert r.status_code == 201, r.json
    ticket_ids.append(r.json["ticket_id"])
    assert len(ticket_ids) == 7

    barrier = threading.Barrier(7, timeout=5)
    seen_assignments = []
    lock = threading.Lock()

    class BarrierResponder:
        def answer(self, payload):
            with lock:
                seen_assignments.append(payload["assignment_id"])
            barrier.wait()
            return catalog.answer(payload)

    app.config["RESPONDER"] = BarrierResponder()
    summary = portal.tick(app, OPEN)
    assert len(summary["claimed_ticket_ids"]) == 7
    assert len(set(summary["claimed_ticket_ids"])) == 7
    assert len(set(seen_assignments)) == 7
    assert all(status == "AI_RESPONDED" for status in summary["ai_outcomes"].values())
    with app.app_context():
        db = get_db()
        distinct_agents = db.execute("SELECT COUNT(DISTINCT agent_id) FROM assignments").fetchone()[0]
        assert distinct_agents == 7
        assert db.execute("SELECT COUNT(*) FROM assignments WHERE ended_at IS NULL").fetchone()[0] == 0
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_aging_edit_reset_and_quota_rules(tmp_path, monkeypatch):
    app, password = _setup_app(tmp_path, monkeypatch)
    student = Client(app)
    assert student.login("MHS001", password).status_code == 200

    # Ajukan layanan LOW (102, 103) dan cek aging 180 menit kerja (Mon 14:00 -> Tue 09:00 -> Tue 12:00).
    t1 = _submit(student, 102, "Surat aktif 1", {"nim": "231001", "keperluan": "A"})
    t2 = _submit(student, 103, "Surat ket 2", {"nim": "231001", "jenis_surat": "Umum", "keperluan": "B"})
    t3 = _submit(student, 101, "Apa syarat KRS?", {"nim": "231001", "semester": 3, "mata_kuliah": "ASD"})
    assert t1.status_code == t2.status_code == t3.status_code == 201
    assert t1.json["ticket_number"].startswith("C")
    assert t3.json["ticket_number"].startswith("B")

    # Duplikasi layanan dan batas kuota 3.
    dup = _submit(student, 102, "Lagi", {"nim": "231001", "keperluan": "A"})
    assert dup.status_code == 409 and dup.json["error"]["code"] == "DUPLICATE_SERVICE"
    fourth = _submit(student, 108, "Keempat",
                     {"nim": "231001", "judul_tugas_akhir": "X", "topik_konsultasi": "Y"})
    assert fourth.status_code == 409 and fourth.json["error"]["code"] == "QUOTA_FULL"

    # Atur timestamp masuk ke Senin 14:00 WIB untuk menguji aging tanpa menunggu 3 jam nyata.
    with app.app_context():
        db = get_db()
        db.execute("UPDATE tickets SET created_at=? WHERE ticket_id=?", (MON_14.isoformat(), t1.json["ticket_id"]))
        db.execute("UPDATE queues SET queue_entered_at=?, aging_started_at=? WHERE ticket_id=?",
                   (MON_14.isoformat(), MON_14.isoformat(), t1.json["ticket_id"]))
        t2_ts = (MON_14 + timedelta(minutes=1)).isoformat()
        db.execute("UPDATE tickets SET created_at=? WHERE ticket_id=?", (t2_ts, t2.json["ticket_id"]))
        db.execute("UPDATE queues SET queue_entered_at=?, aging_started_at=? WHERE ticket_id=?",
                   (t2_ts, t2_ts, t2.json["ticket_id"]))

    # Edit t1 harus memindahkan t1 ke belakang t2 dan mereset aging.
    edited = student.write(
        f"/tickets/{t1.json['ticket_id']}",
        {"version": t1.json["version"], "description": "Surat aktif 1 revisi"},
        method="PATCH",
    )
    assert edited.status_code == 200
    assert edited.json["ticket_number"] == t1.json["ticket_number"]
    assert edited.json["aging_started_at"] != MON_14.isoformat()

    # Gunakan jam tutup agar tidak diklaim AI saat menguji aging murni.
    with app.app_context():
        db = get_db()
        db.execute("UPDATE operational_hours SET opens_at='08:00', closes_at='16:00' WHERE weekday IS NOT NULL")
        db.execute("UPDATE tickets SET created_at=? WHERE ticket_id=?", (MON_14.isoformat(), t2.json["ticket_id"]))
        db.execute("UPDATE queues SET queue_entered_at=?, aging_started_at=? WHERE ticket_id=?",
                   (MON_14.isoformat(), MON_14.isoformat(), t2.json["ticket_id"]))
        # Simpan t2 sebagai satu-satunya yang kita cek pada ambang 180 menit.
        db.execute("INSERT INTO operational_hours(weekday,specific_date,opens_at,closes_at,is_closed,updated_by) "
                   "VALUES (NULL,'2026-12-22',NULL,NULL,1,1)")
        snap_holiday = __import__("backend.tickets.processing.snapshot", fromlist=["load_snapshot"]).load_snapshot(db)
        assert all(
            r["current_priority"] == "LOW"
            for r in queue_bridge.describe_queue(snap_holiday, TUE_1200)
            if r["ticket_id"] == t2.json["ticket_id"]
        )
        db.execute("DELETE FROM operational_hours WHERE specific_date='2026-12-22'")
        snap = __import__("backend.tickets.processing.snapshot", fromlist=["load_snapshot"]).load_snapshot(db)
        assert next(r for r in queue_bridge.describe_queue(snap, TUE_0859)
                    if r["ticket_id"] == t2.json["ticket_id"])["current_priority"] == "LOW"
        assert next(r for r in queue_bridge.describe_queue(snap, TUE_0900)
                    if r["ticket_id"] == t2.json["ticket_id"])["current_priority"] == "MEDIUM"
        assert next(r for r in queue_bridge.describe_queue(snap, TUE_1200)
                    if r["ticket_id"] == t2.json["ticket_id"])["current_priority"] == "HIGH"


def test_transfer_deactivation_reopen_and_attachment_security(tmp_path, monkeypatch):
    app, password = _setup_app(tmp_path, monkeypatch)
    student = Client(app)
    other = Client(app)
    admin = Client(app)
    assert student.login("MHS001", password).status_code == 200
    assert other.login("MHS002", password).status_code == 200
    assert admin.login("ADM001", password).status_code == 200

    # Ajukan tiket dengan lampiran privat.
    csrf = student.get("/csrf").json["csrf_token"]
    import io, json
    r = student.http.post(
        "/api/v1/tickets",
        headers={"X-CSRF-Token": csrf},
        data={
            "payload": json.dumps({
                "service_id": 102, "description": "Terbitkan surat aktif",
                "form_data": {"nim": "231001", "keperluan": "Beasiswa"},
            }),
            "file": (io.BytesIO(b"lampiran privat demo"), "bukti.txt"),
        },
        content_type="multipart/form-data",
    )
    assert r.status_code == 201, r.json
    tid = r.json["ticket_id"]
    att_id = r.json["attachments"][0]["attachment_id"]
    assert other.get(f"/attachments/{att_id}").status_code == 403
    assert admin.get(f"/attachments/{att_id}").status_code == 403
    assert student.get(f"/attachments/{att_id}").status_code == 200

    # Eskalasi dan tawarkan ke petugas 1.
    portal.tick(app, OPEN)
    with app.app_context():
        row = get_db().execute(
            "SELECT u.user_id, u.login_id FROM assignments a JOIN users u ON u.user_id=a.officer_id "
            "WHERE a.ticket_id=? AND a.ended_at IS NULL", (tid,)
        ).fetchone()
        off1_id, off1_login = row["user_id"], row["login_id"]
        off2_row = get_db().execute(
            "SELECT user_id, login_id FROM users WHERE role_code='OFFICER' AND user_id<>? ORDER BY user_id LIMIT 1",
            (off1_id,),
        ).fetchone()
        off2_id, off2_login = off2_row["user_id"], off2_row["login_id"]

    off1 = Client(app)
    off2 = Client(app)
    assert off1.login(off1_login, password).status_code == 200
    assert off2.login(off2_login, password).status_code == 200
    acc = off1.write(f"/tickets/{tid}/accept", {"version": off1.get(f"/tickets/{tid}").json["version"]})
    assert acc.status_code == 200 and acc.json["status"] == "HUMAN_PROCESSING"

    # Transfer ke off2 mencabut akses detail & lampiran off1.
    tr = off1.write(f"/tickets/{tid}/transfer", {"version": acc.json["version"], "officer_id": off2_id, "reason": "Alih tugas"})
    assert tr.status_code == 200
    assert off1.get(f"/tickets/{tid}").status_code == 403
    assert off1.get(f"/attachments/{att_id}").status_code == 403
    assert off2.get(f"/attachments/{att_id}").status_code == 200

    # Nonaktifkan off2 -> tiket dilepas kembali ke ESCALATED lalu ditawarkan ke petugas aktif lain.
    deact = admin.write(f"/admin/users/{off2_id}", {"is_active": False}, method="PATCH")
    assert deact.status_code == 200
    assert student.get(f"/tickets/{tid}").json["status"] == "ESCALATED"
    assert student.get(f"/tickets/{tid}").json["assigned_officer"] not in (None, off2_id)

    # Selesaikan lewat petugas aktif baru lalu uji rating & reopen.
    with app.app_context():
        off3_login = get_db().execute(
            "SELECT u.login_id FROM assignments a JOIN users u ON u.user_id=a.officer_id "
            "WHERE a.ticket_id=? AND a.ended_at IS NULL", (tid,)
        ).fetchone()[0]
    off3 = Client(app)
    assert off3.login(off3_login, password).status_code == 200
    acc3 = off3.write(f"/tickets/{tid}/accept", {"version": off3.get(f"/tickets/{tid}").json["version"]})
    done = off3.write(f"/tickets/{tid}/complete", {"version": acc3.json["version"], "summary": "Surat terbit."})
    assert done.status_code == 200 and done.json["status"] == "COMPLETED"
    assert student.write(f"/tickets/{tid}/rating", {"score": 5, "comment": "Bagus"}, method="PUT").status_code == 200
    reopened = student.write(f"/tickets/{tid}/reopen", {"version": done.json["version"], "reason": "Perlu koreksi"})
    assert reopened.status_code == 200 and reopened.json["status"] == "ESCALATED"
    assert reopened.json["ticket_number"] == r.json["ticket_number"]


def test_fifo_vs_priority_u28():
    from datetime import time as dt_time
    from algorithms.operating_calendar import OperatingCalendar, TimeInterval
    from algorithms.simulation import compare_fifo_and_priority, specs_from_dicts

    # Sesuai ALGORITMA.md bagian 6: pelaksana mulai 09.03 setelah ketiga tiket masuk.
    cal = OperatingCalendar({0: [TimeInterval(dt_time(9, 3), dt_time(16, 0))]}, tz=WIB)
    specs = specs_from_dicts([
        {"ticket_number": "C001", "initial_priority": "LOW", "arrival_time": "2026-12-21T09:00:00+07:00", "service_duration_minutes": 5},
        {"ticket_number": "A001", "initial_priority": "HIGH", "arrival_time": "2026-12-21T09:01:00+07:00", "service_duration_minutes": 5},
        {"ticket_number": "B001", "initial_priority": "MEDIUM", "arrival_time": "2026-12-21T09:02:00+07:00", "service_duration_minutes": 5},
    ])
    res = compare_fifo_and_priority(
        specs, calendar=cal, max_concurrency=1, enable_aging=False,
        allow_cross_priority_help=True,
    ).to_dict()
    assert res["fifo"]["service_order"] == ["C001", "A001", "B001"]
    assert res["priority_queue"]["service_order"] == ["A001", "B001", "C001"]
    assert res["fifo"]["average_wait_minutes"] == 7.0
    assert res["priority_queue"]["average_wait_minutes"] == 7.0

    # Pastikan API bridge simulate() juga menerima format arrival_time + service_duration_minutes.
    api_res = queue_bridge.simulate({
        "max_concurrency": 1,
        "enable_aging": False,
        "tickets": [
            {"ticket_number": "C001", "initial_priority": "LOW", "arrival_time": "2026-12-21T09:00:00+07:00", "service_duration_minutes": 5},
            {"ticket_number": "A001", "initial_priority": "HIGH", "arrival_time": "2026-12-21T09:01:00+07:00", "service_duration_minutes": 5},
        ],
    })
    assert {"fifo", "priority_queue", "charts"} <= api_res.keys()


def test_catalog_stopiteration_and_new_guards():
    with patch.object(catalog.integration, "answer", return_value={
        "assignment_id": 9, "kind": "TEMPLATE", "kb_id": 9999, "body": "x",
    }):
        res = catalog.answer({
            "assignment_id": 9, "service_id": 108, "question": "Apa syarat tugas akhir?",
            "knowledge_base": [{"kb_id": 1, "title": "Tugas akhir", "content": "Syarat tugas akhir"}],
        })
        assert res["kind"] == "ESCALATE"
    for q in ("Apa syarat perbaikan KRS?", "Apa syarat ganti jadwal kuliah?", "Bagaimana buka kembali tiket?"):
        res = catalog.answer({
            "assignment_id": 10, "service_id": 101, "question": q,
            "knowledge_base": [{"kb_id": 1, "title": "KRS", "content": "Syarat KRS", "answer_template": "Syarat KRS"}],
        })
        assert res["kind"] == "ESCALATE", q


def test_responder_live_env_guard(monkeypatch):
    monkeypatch.setenv("AI_MODE", "demo")
    monkeypatch.setenv("AI_PROVIDER", "9router")
    monkeypatch.setenv("ROUTER_API_KEY", "dummy")
    with patch("requests.post", side_effect=AssertionError("Tidak boleh memanggil jaringan di mode demo")):
        assert responder.select_style("persyaratan") is None
    monkeypatch.setenv("AI_MODE", "live")
    monkeypatch.delenv("ROUTER_API_KEY", raising=False)
    with patch("requests.post", side_effect=AssertionError("Tidak boleh memanggil jaringan tanpa API key")):
        assert responder.select_style("persyaratan") is None


def test_favicon_and_port_in_use(tmp_path, monkeypatch):
    app, _ = _setup_app(tmp_path, monkeypatch)
    fav = app.test_client().get("/favicon.ico")
    assert fav.status_code == 200 and fav.mimetype == "image/png"

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    busy_port = sock.getsockname()[1]
    try:
        monkeypatch.setenv("QDEMIC_INTEGRATION_HOME", str(tmp_path))
        with pytest.raises(SystemExit) as exc:
            portal.serve(no_browser=True, port=busy_port)
        assert str(busy_port) in str(exc.value)
        assert "--port" in str(exc.value)
    finally:
        sock.close()
