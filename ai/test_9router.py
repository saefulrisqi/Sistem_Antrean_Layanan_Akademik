"""
Pengujian 9Router API.
- Saat dijalankan lewat pytest: menggunakan mock provider (tanpa panggilan jaringan).
- Pengujian live hanya berjalan jika dijalankan eksplisit: python ai/test_9router.py --live
"""

import json
import os
import sys
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(__file__))

import ai_service
from ai_service import AIService


TEST_DATA = {
    "assignment_id": 999,
    "user_type": "mahasiswa",
    "description": "Bagaimana cara mengajukan beasiswa penelitian?",
    "category_id": "C999",
    "service_id": "LM999",
}


def test_9router_mocked_process_request(monkeypatch):
    """Memastikan AIService.process_request menerima parameter kb=[] tanpa memanggil jaringan asli."""
    monkeypatch.setattr(ai_service, "AI_MODE", "live")
    monkeypatch.setattr(ai_service, "AI_PROVIDER", "9router")
    monkeypatch.setattr(ai_service, "ROUTER_API_KEY", "mock-key")
    response = Mock(status_code=200)
    response.iter_lines.return_value = [
        b'data: {"choices":[{"delta":{"content":"Jawaban uji terisolasi dari mock 9Router."}}]}'
    ]
    service = AIService()
    with patch("requests.post", return_value=response) as send:
        result = service.process_request(
            assignment_id=TEST_DATA["assignment_id"],
            ticket_data=TEST_DATA,
            kb=[],
            templates=[],
        )
    assert send.call_count == 1
    assert result["kind"] == "ANSWER"
    assert "Jawaban uji terisolasi" in result["body"]


def run_live():
    print("=" * 70)
    print("Test 9Router API Direct Call (LIVE)")
    print("=" * 70)
    service = AIService()
    result = service.process_request(
        assignment_id=TEST_DATA["assignment_id"],
        ticket_data=TEST_DATA,
        kb=[],
        templates=[],
    )
    print("\nResult:")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if result["kind"] == "ESCALATE":
        print("\nAI call failed or returned escalate")
    elif result["kind"] == "ANSWER":
        print("\nAI response received")
        print(f"Body preview: {result['body'][:200]}...")


if __name__ == "__main__":
    if "--live" in sys.argv:
        run_live()
    else:
        print("Gunakan 'pytest ai/test_9router.py' untuk uji mock, atau '--live' dengan API key untuk uji langsung.")
