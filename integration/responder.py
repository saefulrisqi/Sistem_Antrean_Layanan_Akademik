"""Pilihan gaya terbatas. Semua fakta tetap dari template lokal."""
import os
import re
import catalog


def select_style(intent):
    # Muat ai/.env lewat ai.config sebelum membaca env agar konfigurasi lokal terbaca.
    from ai import config
    key = os.getenv("ROUTER_API_KEY")
    if (
        not key
        or os.getenv("AI_PROVIDER") != "9router"
        or os.getenv("AI_MODE", "demo") == "demo"
    ):
        return None
    if (
        config.ROUTER_API_KEY != key
        or config.AI_PROVIDER != "9router"
        or config.AI_MODE == "demo"
    ):
        return None
    from ai.ai_service import AIService
    # Hanya kirim label maksud dari daftar tetap, tanpa deskripsi atau data pemohon.
    return AIService()._call_ai(
        {"description": "Pilih urutan jawaban layanan akademik untuk maksud " + intent +
         ". Balas hanya SYARAT jika persyaratan dulu, atau PANDUAN jika panduan dulu."}
    )


def answer(payload):
    result = catalog.answer(payload)
    if result.get("kind") != "TEMPLATE":
        return result
    guide, sep, required = result["body"].partition("\n\nPersyaratan layanan\n")
    if not sep:
        return result
    intent = "persyaratan" if re.search(r"syarat|disiapkan|dilampirkan", payload["question"], re.I) else "panduan"
    style = None
    if os.getenv("QDEMIC_9ROUTER") == "1":
        try:
            style = (select_style(intent) or "").strip()
        except Exception:
            style = None
    if style in ("SYARAT", "PANDUAN"):
        result["kind"] = "AI"
    else:
        style = "SYARAT" if intent == "persyaratan" else "PANDUAN"
    if style == "SYARAT":
        result["body"] = ("Persyaratan layanan\n" + required + "\n\n" + guide)[:10000]
    return result
