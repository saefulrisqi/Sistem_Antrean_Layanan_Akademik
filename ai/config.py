"""Konfigurasi modul AI. Nilai bisa dioverride lewat environment."""

import os

AI_PROVIDER = os.getenv("AI_PROVIDER", "demo")
AI_API_KEY = os.getenv("AI_API_KEY", "")
AI_TIMEOUT_SECONDS = int(os.getenv("AI_TIMEOUT_SECONDS", "30"))

ROUTER_API_KEY = os.getenv("ROUTER_API_KEY", "")
ROUTER_API_URL = os.getenv("ROUTER_API_URL", "https://api.9router.com/v1/chat/completions")
ROUTER_MODEL = os.getenv("ROUTER_MODEL", "9router/My-Jarvis")

AI_MODE = os.getenv("AI_MODE", "demo")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

PRIVATE_FIELDS = [
    "user_id",
    "user_name",
    "user_email",
    "user_phone",
    "user_nim",
    "user_nip",
    "ticket_number",
    "user_address",
    "attachment_path",
]

MIN_RESPONSE_LENGTH = int(os.getenv("MIN_RESPONSE_LENGTH", "10"))
MAX_RESPONSE_LENGTH = int(os.getenv("MAX_RESPONSE_LENGTH", "2000"))
