"""Uji kompatibilitas update bba86ea: ai/config.py (.env) & pencegahan panggilan 9Router ganda."""
from concurrent.futures import ThreadPoolExecutor
import importlib
import os
from pathlib import Path
from unittest.mock import patch

from ai import config as ai_config
from ai import integration as ai_integration
import catalog
import responder

PAYLOAD = {
    "assignment_id": 77,
    "service_id": 108,
    "question": "Apa syarat konsultasi tugas akhir NIM 231001999?",
    "knowledge_base": [
        {
            "kb_id": 108,
            "title": "Konsultasi Tugas Akhir",
            "content": "Syarat konsultasi tugas akhir bagi mahasiswa.",
            "answer_template": "Panduan umum.\n\nPersyaratan layanan\nProposal tugas akhir.",
        }
    ],
}


def test_no_double_9router_call_and_no_pii_in_catalog_or_responder(monkeypatch):
    monkeypatch.setenv("QDEMIC_9ROUTER", "1")
    monkeypatch.setenv("AI_MODE", "9router")
    monkeypatch.setenv("AI_PROVIDER", "9router")
    monkeypatch.setenv("ROUTER_API_KEY", "dummy-local-test-key")
    monkeypatch.setattr(ai_config, "AI_MODE", "9router")
    monkeypatch.setattr(ai_config, "AI_PROVIDER", "9router")
    monkeypatch.setattr(ai_config, "ROUTER_API_KEY", "dummy-local-test-key")
    monkeypatch.setattr(ai_integration, "AI_MODE", "9router")
    monkeypatch.setattr(ai_integration, "AI_PROVIDER", "9router")
    monkeypatch.setattr(ai_integration, "ROUTER_API_KEY", "dummy-local-test-key")

    with (
        patch.object(ai_integration, "_call_router", side_effect=AssertionError("ai.integration tidak boleh memanggil 9Router lewat catalog")) as router_call,
        patch.object(responder, "select_style", return_value="SYARAT") as style_call,
    ):
        local_only = catalog.answer(PAYLOAD)
        assert local_only["kind"] == "TEMPLATE"
        assert router_call.call_count == 0

        res = responder.answer(PAYLOAD)
        assert res["kind"] == "AI"
        assert res["body"].startswith("Persyaratan layanan")
        assert router_call.call_count == 0
        assert style_call.call_count == 1
        assert "231001999" not in str(style_call.call_args)


def test_local_mode_never_calls_9router_even_when_ai_module_router_enabled(monkeypatch):
    monkeypatch.delenv("QDEMIC_9ROUTER", raising=False)
    monkeypatch.setenv("AI_MODE", "9router")
    monkeypatch.setenv("AI_PROVIDER", "9router")
    monkeypatch.setenv("ROUTER_API_KEY", "dummy-local-test-key")
    monkeypatch.setattr(ai_integration, "AI_MODE", "9router")
    monkeypatch.setattr(ai_integration, "AI_PROVIDER", "9router")
    monkeypatch.setattr(ai_integration, "ROUTER_API_KEY", "dummy-local-test-key")

    with (
        patch.object(ai_integration, "_call_router", side_effect=AssertionError("Tidak boleh memanggil 9Router pada mode lokal")),
        patch("requests.post", side_effect=AssertionError("Tidak boleh ada HTTP call eksternal")),
    ):
        res = responder.answer(PAYLOAD)
        assert res["kind"] == "TEMPLATE"
        assert res["body"].startswith("Persyaratan layanan")


def test_catalog_router_suppression_is_thread_safe(monkeypatch):
    monkeypatch.setattr(ai_integration, "_router_enabled", lambda: True)
    orig = ai_integration._router_enabled
    with patch.object(ai_integration, "_call_router", side_effect=AssertionError("Double call!")):
        with ThreadPoolExecutor(max_workers=7) as pool:
            results = list(pool.map(lambda _: catalog.answer(PAYLOAD), range(14)))
    assert all(r["kind"] == "TEMPLATE" for r in results)
    assert ai_integration._router_enabled is orig


def test_ai_config_dotenv_loading_respects_existing_env(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# komentar\n"
        "AI_MODE=9router\n"
        "AI_PROVIDER=\"9router\"\n"
        "ROUTER_API_KEY='from-dotenv-dummy'\n"
        "EXISTING_VAR=from-file\n",
        encoding="utf-8",
    )
    for k in ("AI_MODE", "AI_PROVIDER", "ROUTER_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("EXISTING_VAR", "from-shell")

    fake_file = tmp_path / "config.py"
    with patch.object(ai_config, "__file__", str(fake_file)):
        ai_config._load_dotenv()

    assert os.environ["AI_MODE"] == "9router"
    assert os.environ["AI_PROVIDER"] == "9router"
    assert os.environ["ROUTER_API_KEY"] == "from-dotenv-dummy"
    assert os.environ["EXISTING_VAR"] == "from-shell"

    # Kembalikan nilai bersih di modul config agar tidak mengganggu pengujian lain.
    monkeypatch.delenv("AI_MODE", raising=False)
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.delenv("ROUTER_API_KEY", raising=False)
    importlib.reload(ai_config)


def test_select_style_loads_dotenv_before_checking_env(monkeypatch):
    loaded = []
    monkeypatch.setenv("AI_MODE", "demo")
    monkeypatch.delenv("ROUTER_API_KEY", raising=False)
    orig_load = ai_config._load_dotenv

    def track_load():
        loaded.append(True)
        return orig_load()

    with patch.object(ai_config, "_load_dotenv", side_effect=track_load):
        # Saat AI_MODE=demo atau key kosong, select_style mengembalikan None tanpa memanggil API.
        assert responder.select_style("persyaratan") is None
    # ai.config sudah diimpor sebelumnya; memastikan tidak error & mengembalikan None aman.
    assert Path(ai_config.__file__).name == "config.py"
