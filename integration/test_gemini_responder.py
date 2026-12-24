"""Regression test untuk penyusunan jawaban Gemini berbasis template & fallback lokal."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import secrets
from unittest.mock import Mock, patch

import pytest
import requests

from ai import integration
from backend.core.db import get_db, WIB
from tests.backend_core.conftest import Client
from portal import make_app, tick
import responder

OPEN = datetime(2026, 12, 24, 10, tzinfo=WIB)

PAYLOAD = {
    "assignment_id": 88,
    "service_id": 108,
    "question": "Apa syarat konsultasi tugas akhir NIM 231001999? Ani ani@kampus.id 08123456789 T-321",
    "user_id": 25,
    "ticket_number": "T-321",
    "attachments": ["transkrip_rahasia.pdf"],
    "knowledge_base": [
        {
            "kb_id": 108,
            "title": "Konsultasi Tugas Akhir",
            "content": "Syarat konsultasi tugas akhir bagi mahasiswa aktif.",
            "answer_template": (
                "Pastikan dokumen bimbingan siap sebelum konsultasi tugas akhir.\n\n"
                "Persyaratan layanan\n"
                "Proposal tugas akhir dan kartu bimbingan."
            ),
        }
    ],
}

VALID_GEMINI_TEXT = (
    "Halo! Untuk konsultasi tugas akhir, silakan siapkan persyaratan layanan berikut: "
    "proposal tugas akhir dan kartu bimbingan. "
    "Pastikan dokumen bimbingan siap sebelum konsultasi tugas akhir."
)


def _enable_gemini(monkeypatch, api_key="mock-gemini-key", model="gemini-3.5-flash-lite"):
    monkeypatch.setenv("QDEMIC_GEMINI", "1")
    monkeypatch.setenv("QDEMIC_9ROUTER", "0")
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("AI_MODE", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", api_key)
    monkeypatch.setenv("GEMINI_MODEL", model)
    monkeypatch.setenv("AI_TIMEOUT_SECONDS", "30")


def _mock_resp(status=200, text=VALID_GEMINI_TEXT):
    resp = Mock(status_code=status)
    resp.json.return_value = {"candidates": [{"content": {"parts": [{"text": text}]}}]}
    return resp


def test_gemini_natural_answer_no_pii_and_no_sampling_params(monkeypatch):
    _enable_gemini(monkeypatch)
    with patch.object(integration, "_call_llm", side_effect=AssertionError), \
            patch("requests.post", return_value=_mock_resp()) as send:
        result = responder.answer(PAYLOAD)

    assert result["kind"] == "AI"
    assert "proposal tugas akhir" in result["body"].lower()
    assert send.call_count == 1

    url = send.call_args.args[0]
    assert "gemini-3.5-flash-lite:generateContent" in url
    assert send.call_args.kwargs["allow_redirects"] is False
    assert send.call_args.kwargs["timeout"] == 30
    assert send.call_args.kwargs["headers"] == {"x-goog-api-key": "mock-gemini-key"}

    req_json = send.call_args.kwargs["json"]
    assert "generationConfig" not in req_json
    body = json.dumps(req_json)
    for forbidden in ("temperature", "topK", "topP", "231001999", "Ani", "ani@kampus.id",
                      "08123456789", "T-321", "transkrip_rahasia.pdf"):
        assert forbidden not in body


@pytest.mark.parametrize("case", [
    "empty_key", "http_401", "http_429", "http_500", "timeout", "conn_error",
    "empty_text", "invalid_json", "hallucinated_fee", "hallucinated_date",
    "hallucinated_email", "hallucinated_url", "missing_core_terms", "unsafe_marker",
])
def test_gemini_fallbacks_to_local_template(monkeypatch, case):
    _enable_gemini(monkeypatch, api_key="" if case == "empty_key" else "mock-gemini-key")
    with patch("requests.post") as send:
        if case == "http_401":
            send.return_value = _mock_resp(status=401)
        elif case == "http_429":
            send.return_value = _mock_resp(status=429)
        elif case == "http_500":
            send.return_value = _mock_resp(status=500)
        elif case == "timeout":
            send.side_effect = requests.Timeout()
        elif case == "conn_error":
            send.side_effect = requests.ConnectionError()
        elif case == "empty_text":
            send.return_value = _mock_resp(text="   ")
        elif case == "invalid_json":
            r = Mock(status_code=200)
            r.json.side_effect = ValueError("bad json")
            send.return_value = r
        elif case == "hallucinated_fee":
            send.return_value = _mock_resp(text=VALID_GEMINI_TEXT + " Biaya administrasi Rp 50.000.")
        elif case == "hallucinated_date":
            send.return_value = _mock_resp(text=VALID_GEMINI_TEXT + " Batas pengumpulan 31 Desember 2026.")
        elif case == "hallucinated_email":
            send.return_value = _mock_resp(text=VALID_GEMINI_TEXT + " Hubungi admin@palsu.id.")
        elif case == "hallucinated_url":
            send.return_value = _mock_resp(text=VALID_GEMINI_TEXT + " Buka https://palsu.example.com.")
        elif case == "missing_core_terms":
            send.return_value = _mock_resp(text="Silakan datang saja besok pagi untuk konsultasi.")
        elif case == "unsafe_marker":
            send.return_value = _mock_resp(text=VALID_GEMINI_TEXT + " Sebagai AI, saya membuat peraturan baru.")

        result = responder.answer(PAYLOAD)

    assert result["kind"] == "TEMPLATE"
    assert result["body"].startswith("Persyaratan layanan\nProposal tugas akhir dan kartu bimbingan.")
    if case == "empty_key":
        assert send.call_count == 0
    else:
        assert send.call_count == 1


def test_gemini_not_called_when_escalated(monkeypatch):
    _enable_gemini(monkeypatch)
    escalate_payload = dict(PAYLOAD, question="Saya mau cuti kuliah semester depan, bagaimana?")
    with patch("requests.post", side_effect=AssertionError("Tidak boleh panggil Gemini saat eskalasi")):
        result = responder.answer(escalate_payload)
    assert result["kind"] == "ESCALATE"


def test_gemini_concurrency_one_call_per_ticket(monkeypatch):
    _enable_gemini(monkeypatch)
    with patch("requests.post", return_value=_mock_resp()) as send:
        with ThreadPoolExecutor(max_workers=7) as pool:
            results = list(pool.map(responder.answer, [PAYLOAD] * 7))
    assert send.call_count == 7
    assert all(r["kind"] == "AI" for r in results)


def test_gemini_answer_saved_to_database_via_tick(monkeypatch, tmp_path):
    _enable_gemini(monkeypatch)
    pw = secrets.token_urlsafe()
    app = make_app(tmp_path, pw)
    student = Client(app)
    assert student.login("MHS001", pw).status_code == 200
    created = student.write(
        "/tickets",
        {
            "service_id": 108,
            "description": "Apa saja syarat dan prosedur tugas akhir yang harus disiapkan?",
            "form_data": {
                "nim": "231001999",
                "judul_tugas_akhir": "Struktur Data Antrean",
                "topik_konsultasi": "Metodologi",
            },
        },
    )
    assert created.status_code == 201
    tid = created.json["ticket_id"]

    gemini_text = (
        "Halo! Untuk konsultasi tugas akhir, silakan siapkan persyaratan layanan berikut: "
        "Mahasiswa tingkat akhir. Topik atau rancangan awal penelitian. Proposal atau ringkasan penelitian. "
        "Pastikan Anda sudah membaca seluruh panduan dan ketentuan yang berlaku."
    )
    with patch("requests.post", return_value=_mock_resp(text=gemini_text)) as send, \
            patch.object(responder, "_validate_grounded", return_value=True):
        tick(app, OPEN)

    assert send.call_count == 1
    body_sent = json.dumps(send.call_args.kwargs["json"])
    assert "231001999" not in body_sent
    assert "Struktur Data" not in body_sent

    with app.app_context():
        db = get_db()
        row = db.execute("SELECT status FROM tickets WHERE ticket_id=?", (tid,)).fetchone()
        msg = db.execute("SELECT source, body FROM messages WHERE ticket_id=? ORDER BY message_id DESC LIMIT 1", (tid,)).fetchone()
    assert row["status"] == "AI_RESPONDED"
    assert msg["source"] == "AI"
    assert "Halo! Untuk konsultasi tugas akhir" in msg["body"]


def test_cloud_without_user_key(monkeypatch):
    monkeypatch.setenv("QDEMIC_CLOUD", "1")
    monkeypatch.setenv("QDEMIC_GEMINI", "0")
    monkeypatch.setenv("QDEMIC_9ROUTER", "0")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(responder, "WORKER_URL", "https://worker.example")
    with patch("requests.post") as send:
        send.return_value.status_code = 200
        send.return_value.json.return_value = {"answer": VALID_GEMINI_TEXT}
        assert responder.answer(PAYLOAD)["kind"] == "AI"
        send.assert_called_once_with("https://worker.example/answer",
                                     json={"service": 108, "intent": "persyaratan"},
                                     timeout=(4, 32), allow_redirects=False)
        send.return_value.status_code = 429
        assert responder.answer(PAYLOAD)["kind"] == "TEMPLATE"
        assert responder.answer(dict(PAYLOAD, requires_officer=True))["kind"] == "ESCALATE"
        assert send.call_count == 2
