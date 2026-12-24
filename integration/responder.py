"""Penjawab berbasis template lokal dengan penyusunan bahasa opsional Gemini / 9Router.

Semua fakta wajib berasal dari template dan knowledge base lokal.
Pertanyaan mentah, identitas akun, nomor tiket, lampiran, dan data pribadi
tidak pernah dikirim ke penyedia eksternal.
"""
import os
import re
import catalog

_STOPWORDS = frozenset({
    "yang", "dan", "atau", "untuk", "dengan", "pada", "dari", "dalam", "akan",
    "adalah", "bisa", "dapat", "harus", "perlu", "jika", "bila", "agar", "serta",
    "oleh", "tidak", "belum", "sudah", "telah", "juga", "sebagai", "sesuai",
    "terkait", "secara", "lebih", "silakan", "mohon", "anda", "kami", "layanan",
    "persyaratan", "informasi", "panduan", "data",
})
_UNSAFE_MARKERS = re.compile(
    r"(?:sebagai\s+ai|sebagai\s+model\s+bahasa|tidak\s+memiliki\s+akses|"
    r"peraturan\s+baru|biaya\s+tambahan|denda|batas\s+akhir\s+baru)",
    re.I,
)
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.I)
_NUMBER_RE = re.compile(r"\b\d+(?:[.,:/-]\d+)*\b")
_WORD_RE = re.compile(r"[a-zA-Z]{4,}")


def _provider():
    enabled = [
        name for name in ("gemini", "9router")
        if os.getenv("QDEMIC_" + name.upper()) == "1"
    ]
    return enabled[0] if len(enabled) == 1 else None


def _cfg(name, default=""):
    from ai import config
    cfg_val = getattr(config, name, default)
    env_val = os.getenv(name)
    if env_val is None:
        return cfg_val
    # Hormati monkeypatch modul config ketika test runner menyetel env default demo/kosong.
    if name in ("AI_PROVIDER", "AI_MODE") and env_val == "demo" and cfg_val != "demo":
        return cfg_val
    if name in ("GEMINI_API_KEY", "ROUTER_API_KEY") and env_val == "" and cfg_val:
        return cfg_val
    return env_val


def _timeout():
    try:
        val = int(_cfg("AI_TIMEOUT_SECONDS", 30))
    except (TypeError, ValueError):
        val = 30
    return min(60, max(1, val))


def _core_terms(text):
    return {
        w.lower() for w in _WORD_RE.findall(text)
        if w.lower() not in _STOPWORDS
    }


def _validate_grounded(candidate, guide, required):
    """Tolak jawaban Gemini jika kosong, menambah fakta/kontak/angka baru, atau menghilangkan inti template."""
    if not isinstance(candidate, str):
        return False
    text = candidate.strip()
    if len(text) < 20 or len(text) > 10000:
        return False
    if _UNSAFE_MARKERS.search(text):
        return False

    source = f"{guide}\n{required}"
    src_numbers = set(_NUMBER_RE.findall(source))
    for num in _NUMBER_RE.findall(text):
        if num not in src_numbers:
            return False

    src_emails = {e.lower() for e in _EMAIL_RE.findall(source)}
    for email in _EMAIL_RE.findall(text):
        if email.lower() not in src_emails:
            return False

    src_urls = {u.lower() for u in _URL_RE.findall(source)}
    for url in _URL_RE.findall(text):
        if url.lower() not in src_urls:
            return False

    # Pastikan inti informasi wajib dari persyaratan dan panduan tetap tercantum.
    for section in (required, guide):
        terms = _core_terms(section)
        if not terms:
            continue
        low = text.lower()
        hits = sum(1 for t in terms if t in low)
        if hits / len(terms) < 0.6:
            return False
    return True


def _compose_gemini(intent, guide, required):
    """Satu permintaan Gemini untuk menyusun ulang template resmi dalam bahasa natural.

    Tidak mengirim pertanyaan mentah, data pribadi, nomor tiket, atau lampiran.
    Tidak mengirim parameter sampling (temperature/topK/topP) agar kompatibel dengan
    model gemini-3.5-flash-lite.
    """
    if intent not in ("persyaratan", "panduan"):
        return None
    if _cfg("AI_PROVIDER") != "gemini" or _cfg("AI_MODE") not in ("gemini", "live"):
        return None
    api_key = _cfg("GEMINI_API_KEY", "").strip()
    api_url = _cfg("GEMINI_API_URL", "https://generativelanguage.googleapis.com/v1beta/models").rstrip("/")
    model = _cfg("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    if not api_key or not api_url.startswith("https://"):
        return None

    import requests

    first_section = "Persyaratan layanan terlebih dahulu" if intent == "persyaratan" else "Panduan layanan terlebih dahulu"
    prompt = (
        "Anda adalah asisten layanan akademik kampus. "
        "Susun ulang informasi resmi berikut menjadi jawaban berbahasa Indonesia yang sopan, "
        "natural, komunikatif, dan mudah dipahami.\n"
        f"Urutan penyajian: {first_section}.\n"
        "ATURAN WAJIB:\n"
        "- Gunakan HANYA fakta dari sumber resmi di bawah.\n"
        "- JANGAN menambah persyaratan, biaya, tanggal, angka, link, email, nomor telepon, prosedur, atau kebijakan baru.\n"
        "- Pertahankan seluruh informasi wajib dari sumber resmi.\n"
        "- Jangan menyebut diri Anda sebagai AI atau meminta data pribadi.\n\n"
        f"Sumber panduan resmi:\n{guide}\n\n"
        f"Sumber persyaratan layanan resmi:\n{required}\n"
    )
    response = requests.post(
        f"{api_url}/{model}:generateContent",
        headers={"x-goog-api-key": api_key},
        json={"contents": [{"parts": [{"text": prompt}]}]},
        timeout=_timeout(),
        allow_redirects=False,
    )
    if response.status_code != 200:
        return None
    data = response.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return text.strip() if isinstance(text, str) else None


def select_style(intent):
    """Satu permintaan statis untuk 9Router/fallback gaya, tanpa KB atau data tiket."""
    if intent not in ("persyaratan", "panduan"):
        return None
    import requests

    provider = _provider()
    if not provider or _cfg("AI_PROVIDER") != provider or _cfg("AI_MODE") not in (provider, "live"):
        return None
    prompt = (
        "Pilih urutan panduan akademik untuk maksud " + intent +
        ". Balas hanya SYARAT untuk persyaratan dahulu atau PANDUAN untuk panduan dahulu."
    )
    options = {"timeout": min(15, _timeout()), "allow_redirects": False}
    if provider == "gemini":
        api_key = _cfg("GEMINI_API_KEY", "").strip()
        api_url = _cfg("GEMINI_API_URL", "https://generativelanguage.googleapis.com/v1beta/models").rstrip("/")
        model = _cfg("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
        if not api_key or not api_url.startswith("https://"):
            return None
        response = requests.post(
            f"{api_url}/{model}:generateContent",
            headers={"x-goog-api-key": api_key},
            json={"contents": [{"parts": [{"text": prompt}]}]},
            **options,
        )
        if response.status_code == 200:
            return response.json()["candidates"][0]["content"]["parts"][0]["text"]
    elif _cfg("ROUTER_API_KEY", "").strip() and _cfg("ROUTER_API_URL", "").startswith("https://"):
        response = requests.post(
            _cfg("ROUTER_API_URL"),
            headers={"Authorization": "Bearer " + _cfg("ROUTER_API_KEY")},
            json={
                "model": _cfg("ROUTER_MODEL"),
                "stream": False,
                "messages": [{"role": "user", "content": prompt}],
            },
            **options,
        )
        if response.status_code == 200:
            return response.json()["choices"][0]["message"]["content"]
    return None


# Alamat publik diisi setelah Worker berhasil dipasang. Tidak memuat key.
WORKER_URL = "https://qdemic-gemini-247.qdemic-247-team.workers.dev"


def _worker_answer(service, intent):
    import requests
    response = requests.post(WORKER_URL + "/answer",
                             json={"service": service, "intent": intent},
                             timeout=(4, 32), allow_redirects=False)
    if response.status_code == 200:
        return response.json()["answer"]
    return None


def answer(payload):
    result = catalog.answer(payload)
    if result.get("kind") != "TEMPLATE":
        return result
    guide, sep, required = result["body"].partition("\n\nPersyaratan layanan\n")
    if not sep:
        return result
    intent = (
        "persyaratan"
        if re.search(r"syarat|disiapkan|dilampirkan", payload["question"], re.I)
        else "panduan"
    )
    provider = _provider()

    if provider == "gemini" or (not provider and WORKER_URL and os.getenv("QDEMIC_CLOUD") == "1"):
        try:
            if provider == "gemini":
                composed = _compose_gemini(intent, guide, required)
            else:
                composed = _worker_answer(payload["service_id"], intent)
        except Exception:
            composed = None
        if composed and _validate_grounded(composed, guide, required):
            result["kind"] = "AI"
            print("Jawaban Gemini lolos validasi.", flush=True)
            result["body"] = composed[:10000]
            return result
        print("Gemini tidak tersedia atau jawaban ditolak. Memakai template lokal.", flush=True)
    elif provider == "9router":
        style = None
        try:
            style = (select_style(intent) or "").strip()
        except Exception:
            style = None
        if style in ("SYARAT", "PANDUAN"):
            result["kind"] = "AI"
            if style == "SYARAT":
                result["body"] = ("Persyaratan layanan\n" + required + "\n\n" + guide)[:10000]
            return result

    if intent == "persyaratan":
        result["body"] = ("Persyaratan layanan\n" + required + "\n\n" + guide)[:10000]
    return result
