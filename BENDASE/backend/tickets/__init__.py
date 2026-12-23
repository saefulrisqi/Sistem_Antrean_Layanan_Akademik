"""Blueprint untuk pengajuan, penanganan tiket dan antrean."""

from flask import Blueprint

bp = Blueprint("tickets", __name__)

# Daftarkan rute setelah objek Blueprint tersedia.
from . import routes  # noqa: E402,F401

__all__ = ["bp"]
