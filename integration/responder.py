"""Pilihan gaya terbatas. Semua fakta tetap dari template lokal."""
import os
import re
import catalog


def _provider():
    enabled = [name for name in ("gemini", "9router")
               if os.getenv("QDEMIC_" + name.upper()) == "1"]
    return enabled[0] if len(enabled) == 1 else None


def select_style(intent):
    """Satu permintaan statis, tanpa retry, redirect, KB atau data tiket."""
    if intent not in ("persyaratan", "panduan"):
        return None
    from ai import config
    import requests

    provider = _provider()
    if not provider or config.AI_PROVIDER != provider or config.AI_MODE not in (provider, "live"):
        return None
    prompt = ("Pilih urutan panduan akademik untuk maksud " + intent +
              ". Balas hanya SYARAT untuk persyaratan dahulu atau PANDUAN untuk panduan dahulu.")
    options = {"timeout": min(15, max(1, config.AI_TIMEOUT_SECONDS)), "allow_redirects": False}
    if provider == "gemini":
        if not config.GEMINI_API_KEY or not config.GEMINI_API_URL.startswith("https://"):
            return None
        response = requests.post(
            f"{config.GEMINI_API_URL}/{config.GEMINI_MODEL}:generateContent",
            headers={"x-goog-api-key": config.GEMINI_API_KEY},
            json={"contents": [{"parts": [{"text": prompt}]}]}, **options)
        if response.status_code == 200:
            return response.json()["candidates"][0]["content"]["parts"][0]["text"]
    elif config.ROUTER_API_KEY and config.ROUTER_API_URL.startswith("https://"):
        response = requests.post(
            config.ROUTER_API_URL, headers={"Authorization": "Bearer " + config.ROUTER_API_KEY},
            json={"model": config.ROUTER_MODEL, "stream": False,
                  "messages": [{"role": "user", "content": prompt}]}, **options)
        if response.status_code == 200:
            return response.json()["choices"][0]["message"]["content"]
    return None


def answer(payload):
    result = catalog.answer(payload)
    if result.get("kind") != "TEMPLATE":
        return result
    guide, sep, required = result["body"].partition("\n\nPersyaratan layanan\n")
    if not sep:
        return result
    intent = "persyaratan" if re.search(r"syarat|disiapkan|dilampirkan", payload["question"], re.I) else "panduan"
    style = None
    if _provider():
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
