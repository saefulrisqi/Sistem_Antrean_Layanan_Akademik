"""Uji lintas modul pada SQLite sementara dan tanpa koneksi eksternal."""
from datetime import datetime, timedelta
import secrets
import pytest
from portal import make_app, tick
from backend.core.db import WIB, get_db
from tests.backend_core.conftest import Client

OPEN = datetime(2026,12,24,9,0,tzinfo=WIB)
FORM = {"nim":"231001","judul_tugas_akhir":"Sistem antrean","topik_konsultasi":"Persyaratan konsultasi"}


@pytest.fixture()
def demo(tmp_path, monkeypatch):
    monkeypatch.delenv("QDEMIC_9ROUTER", raising=False)
    password = secrets.token_urlsafe()
    app = make_app(tmp_path, password)
    student = Client(app)
    assert student.login("MHS001", "wrong").status_code == 401
    assert student.login("MHS001", password).status_code == 200
    return app, student, password


def submit(student, service=108, question="Apa syarat konsultasi tugas akhir?", form=FORM):
    response = student.write("/tickets", {"service_id":service, "description":question, "form_data":form})
    assert response.status_code == 201, response.json
    return "/tickets/" + str(response.json["ticket_id"])


def test_student(demo, tmp_path):
    app, student, password = demo
    path = submit(student)
    with app.app_context():
        db = get_db()
        # Jadwal terbatas khusus untuk menguji waktu di luar jam kerja.
        db.execute("UPDATE operational_hours SET opens_at='08:00', closes_at='16:00' WHERE weekday IS NOT NULL")
    tick(app, OPEN.replace(hour=22))
    assert student.get(path).json["status"] == "WAITING"
    tick(app, OPEN)
    d = student.get(path).json
    assert d["status"] == "AI_RESPONDED", d
    assert student.get("/me").json["active_count"] == 1
    tick(app, OPEN)
    messages = student.get(path+"/messages").json["items"]
    assert sum(m['source'] in ('AI','TEMPLATE') for m in messages) == 1
    assert student.write(path+"/resolve", {"version":d["version"]}).json["status"] == "COMPLETED"
    assert student.get("/me").json["active_count"] == 0
    app = make_app(tmp_path)
    client = Client(app)
    assert client.login("MHS001", password).status_code == 200
    assert client.get(path).json["status"] == "COMPLETED"
    with app.app_context():
        assert not get_db().execute("PRAGMA foreign_key_check").fetchall()


def test_officer(demo):
    app, student, password = demo
    path = submit(student,102,"Tolong terbitkan surat aktif kuliah.", {"nim":"231001","keperluan":"Beasiswa"})
    tick(app, OPEN)
    d = student.get(path).json
    assert d["status"] == "ESCALATED", d
    with app.app_context():
        login = get_db().execute("SELECT login_id FROM users JOIN assignments ON user_id=officer_id WHERE ended_at IS NULL").fetchone()[0]
    staff = Client(app)
    assert staff.login(login, password).status_code == 200
    accepted = staff.write(path+"/accept", {"version":staff.get(path).json["version"]})
    assert accepted.json["status"] == "HUMAN_PROCESSING"
    assert student.write(path+"/messages", {"body":"Mohon dibantu."}).status_code in (200,201)
    assert staff.write(path+"/messages", {"body":"Sedang kami proses."}).status_code in (200,201)
    assert staff.write(path+"/complete", {"version":accepted.json["version"],"summary":"Selesai diuji."}).json["status"]=="COMPLETED"
    assert student.get("/me").json["active_count"] == 0


def test_template_privacy(monkeypatch):
    import responder
    from unittest.mock import patch
    payload = dict(assignment_id=5, service_id=108, question="Apa syarat tugas akhir NIM 12345678?",
                   knowledge_base=[dict(kb_id=1, title="Tugas akhir", answer_template="Panduan.\n\nPersyaratan layanan\nProposal.")])
    monkeypatch.setenv("QDEMIC_9ROUTER","1")
    with patch.object(responder, "select_style",return_value="SYARAT") as selector:
        chosen = responder.answer(payload)
        assert "12345678" not in str(selector.call_args)
        assert chosen["kind"]=="AI" and chosen["body"].startswith("Persyaratan")
    with patch.object(responder, "select_style",return_value="reka aturan"):
        assert responder.answer(payload)["kind"]=="TEMPLATE"


def test_student_dashboard(demo):
    app, student, password = demo
    assert student.get('/student/summary').json['completed']==0
    admin=Client(app)
    admin.login("ADM001", password)
    assert admin.get('/student/summary').status_code==403
    submit(student)
    view=admin.get("/admin/queue")
    assert view.json["algorithm_available"] and len(view.json["ordered_queue"])==1
    assert admin.write("/admin/simulations",{}).status_code in (200,201)


def test_escalate_after_template(demo):
    app, student, password = demo
    path = submit(student)
    tick(app, OPEN)
    reply = student.get(path).json
    result = student.write(path+"/escalate", {"version":reply["version"],"reason":"Butuh bantuan."})
    assert result.json["status"]=="ESCALATED"
    assert student.get("/me").json["active_count"]==1
    assert tick(app, OPEN)["officer_assignments"]
    assert student.get(path).json["status"]=="ESCALATED"


def test_role_filter(demo):
    app, student, password = demo
    teacher = Client(app)
    assert teacher.login("DSN001", password).status_code==200
    assert len(teacher.get("/services").json["items"])==7
    assert len(student.get("/services").json["items"])==9
    assert teacher.get("/student/summary").status_code==403
    assert teacher.get(submit(student)).status_code in (403,404)


def test_position_private(demo):
    app, student, password = demo
    path = submit(student)
    assert student.get('/student/summary').json['positions']=={path.split('/')[-1]:1}
    other = Client(app)
    assert other.login("MHS002",password).status_code==200
    assert other.get('/student/summary').json['positions']=={}
