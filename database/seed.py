import json
import os

from werkzeug.security import generate_password_hash

from backend.core.db import COUNTERS, save_setting, sync_counter, write_tx

ROLES = {"STUDENT": "Mahasiswa", "LECTURER": "Dosen", "OFFICER": "Petugas", "ADMIN": "Admin"}
ACCOUNTS = {
    "ADM001": "ADMIN",
    "MHS001": "STUDENT",
    "MHS002": "STUDENT",
    "DSN001": "LECTURER",
    **{f"PTG{i:03}": "OFFICER" for i in range(1, 7)},
}
DEFAULTS = {"timezone": "Asia/Jakarta", "ai_max_concurrency": 7, "estimate_sample_size": 10}
# Only fictional cases from LAYANAN.md. No inferred course or campus policies.
SERVICES = [
    (31, "Jadwal kelas contoh", "LOW", 10, "Pemohon menemukan menu jadwal kelas demo."),
    (32, "Panduan mengisi formulir demo", "MEDIUM", 15, "Beri panduan jika materi tersedia"),
    (
        33,
        "Perlu koreksi data menjelang batas pengisian",
        "HIGH",
        25,
        "Alihkan untuk pemeriksaan petugas",
    ),
    (34, "Meminta panduan arsip", "LOW", 10, "Pengajuan keempat untuk uji kuota"),
    (41, "Panduan melihat daftar kelas", "LOW", 10, "Hanya tampil di katalog dosen"),
    (
        42,
        "Menanyakan prosedur revisi jadwal",
        "MEDIUM",
        20,
        "Gunakan sumber yang sesuai atau alihkan",
    ),
    (
        43,
        "Perubahan data resmi mendekati penutupan",
        "HIGH",
        30,
        "Petugas memverifikasi permintaan",
    ),
]
SEMESTER = [
    {
        "key": "semester",
        "label": "Semester",
        "type": "select",
        "required": True,
        "options": ["Ganjil", "Genap"],
    }
]


def seed_demo():
    password = os.environ.get("DEMO_PASSWORD", "")
    if not password.strip():
        raise ValueError("Isi DEMO_PASSWORD lokal sebelum seed")
    with write_tx() as c:
        c.executemany("INSERT INTO roles VALUES (?,?) ON CONFLICT DO NOTHING", ROLES.items())
        for login, role in ACCOUNTS.items():
            if not c.execute("SELECT 1 FROM users WHERE login_id=?", (login,)).fetchone():
                c.execute(
                    """INSERT INTO users(role_code,login_id,display_name,password_hash,program_code)
                    VALUES (?,?,?,?,?)""",
                    (role, login, login, generate_password_hash(password), "DEMO"),
                )
        admin = c.execute(
            "SELECT user_id FROM users WHERE login_id='ADM001' AND role_code='ADMIN'"
        ).fetchone()
        if not admin:
            raise ValueError("Konflik akun bootstrap")
        admin = admin[0]
        for key in COUNTERS:
            sync_counter(c, key, admin)
        for key, value in DEFAULTS.items():
            if not c.execute("SELECT 1 FROM settings WHERE setting_key=?", (key,)).fetchone():
                save_setting(c, key, value, admin)
        for prefix, priority, count in [("T", "HIGH", 3), ("S", "MEDIUM", 2), ("R", "LOW", 2)]:
            for n in range(1, count + 1):
                c.execute(
                    """INSERT INTO ai_agents(code,home_priority,status,enabled)
                    VALUES (?,?,'AVAILABLE',1) ON CONFLICT(code) DO NOTHING""",
                    (f"{prefix}-{n}", priority),
                )
        for day in range(1, 6):
            c.execute(
                """INSERT INTO operational_hours(schedule_id,weekday,opens_at,closes_at,is_closed,updated_by)
                SELECT ?,?,'08:00','16:00',0,? WHERE NOT EXISTS
                (SELECT 1 FROM operational_hours WHERE schedule_id=? OR weekday=?)""",
                (day, day, admin, day, day),
            )
        c.execute(
            "INSERT INTO categories VALUES (3,'Kelas Demo',1) ON CONFLICT(category_id) DO NOTHING"
        )
        for sid, name, priority, minutes, criteria in SERVICES:
            c.execute(
                """INSERT INTO services VALUES (?,3,?,?,?,?,?,?,?,?,1)
                ON CONFLICT(service_id) DO NOTHING""",
                (
                    sid,
                    "STUDENT" if sid < 40 else "LECTURER",
                    name,
                    priority,
                    minutes,
                    "ringan" if sid == 31 else "demo",
                    criteria,
                    json.dumps(SEMESTER if sid == 31 else []),
                    sid in (33, 43),
                ),
            )
        c.execute(
            """INSERT INTO knowledge_base VALUES (301,31,'Jadwal kelas contoh','LAYANAN.md#301',
            'Di aplikasi latihan, jadwal tersedia melalui Kelas Demo → Jadwal.',
            'Buka menu Kelas Demo, lalu pilih Jadwal.',1,1) ON CONFLICT DO NOTHING"""
        )
