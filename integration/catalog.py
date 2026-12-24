"""Katalog QDEMIC dari berkas proyek dan penjawab lokal untuk tiket Flask."""

import json
import re
from pathlib import Path

from ai import integration
from backend.admin.resource_rules import form_schema
from backend.core.db import write_tx
from database.seed import SERVICES

ROOT = Path(__file__).resolve().parents[1]
KB = ROOT / "knowledge_base"
TEMPLATES = ROOT / "service_templates"


def _read(folder, name):
    return json.loads((folder / (name + ".json")).read_text(encoding="utf-8"))


def _index(rows, key="id_layanan"):
    index = {row[key]: row for row in rows}
    if len(index) != len(rows):
        raise ValueError(f"Entri katalog ganda untuk {key}")
    return index


def _field(item):
    rules = item["validasi"]
    field = {
        "key": item["nama"],
        "label": item["label"],
        "type": "integer" if rules.get("bilangan_bulat") else item["tipe"],
        "required": item["wajib"],
    }
    if "minimal" in rules:
        field["min"] = rules["minimal"]
    # Nomor induk tetap teks agar angka nol di depan tidak hilang.
    if rules.get("format") == "angka":
        field["pattern"] = "[0-9]+"
    return field


def install():
    """Pasang sesudah seed_demo. Jangan timpa perubahan admin pada startup berikutnya."""
    categories = _read(KB, "kategori_layanan")
    procedures = _index(_read(KB, "prosedur_penyelesaian"))
    durations = _index(_read(KB, "standar_durasi")["durasi_layanan"], "service_id")
    forms = _index(_read(TEMPLATES, "template_formulir"))
    answers = _index(_read(TEMPLATES, "template_jawaban"))
    requirements = _index(_read(TEMPLATES, "persyaratan_layanan"))
    with write_tx() as db:
        # Seluruh instalasi atomik. Revisi lama tetap tersimpan bila admin mengganti KB.
        if db.execute("SELECT 1 FROM knowledge_base WHERE source_ref LIKE 'LM001/%'").fetchone():
            return
        if db.execute("SELECT 1 FROM tickets LIMIT 1").fetchone():
            raise RuntimeError("Pemasangan katalog awal memerlukan basis data tanpa tiket.")
        db.executemany(
            "UPDATE services SET is_active=0 WHERE service_id=? AND category_id=3 AND name=?",
            [(sid, name) for sid, name, *_ in SERVICES],
        )
        db.execute("UPDATE categories SET is_active=0 WHERE category_id=3 AND name='Kelas Demo'")
        db.execute("UPDATE knowledge_base SET is_active=0 WHERE kb_id=301 AND source_ref='LAYANAN.md#301'")
        category_ids = {item["id"]: 10 + int(item["id"][3:]) for item in categories}
        db.executemany(
            "INSERT INTO categories(category_id,name,is_active) VALUES (?,?,1)",
            [(category_ids[item["id"]], item["nama_kategori"]) for item in categories],
        )
        for role, filename, offset in (
            ("STUDENT", "layanan_mahasiswa", 100),
            ("LECTURER", "layanan_dosen", 200),
        ):
            for item in _read(KB, filename):
                code = item["id"]
                sid = offset + int(code[2:])
                duration, procedure = durations[code], procedures[code]
                reply, req = answers[code], requirements[code]
                schema = form_schema([_field(field) for field in forms[code]["field"]])
                # PS001 mewajibkan petugas saat ada kendala/perubahan, sedangkan
                # TJ001 memperbolehkan panduan umum. Batasi lewat answer().
                officer = reply["perlu_petugas"] or (
                    procedure["perlu_verifikasi_petugas"] and code != "LM001"
                )
                db.execute(
                    """INSERT INTO services(service_id,category_id,role_code,name,
                    default_priority,spm_minutes,difficulty,success_criteria,form_schema,
                    requires_officer,is_active) VALUES (?,?,?,?,?,?,?,?,?,?,1)""",
                    (sid, category_ids[item["category_id"]], role, item["nama_layanan"],
                     item["prioritas_default"], duration["durasi_bawaan_menit"],
                     duration["tingkat_kesulitan"], " ".join(duration["indikator_keberhasilan"]),
                     schema, officer),
                )
                details = " ".join(req["persyaratan"] + req["dokumen"])
                content = "\n".join([item["deskripsi"], details, *procedure["langkah_penyelesaian"]])
                # Jangan menyatakan bahwa pengajuan KRS sudah diterima hanya karena ada tiket.
                intro = reply["respons"].split(". ", 1)[1] if code == "LM001" else reply["respons"]
                template = f"{intro}\n\nPersyaratan layanan\n{details}"
                source = "/".join([code, req["id"], procedure["id"], reply["id"]])
                db.execute(
                    """INSERT INTO knowledge_base(service_id,title,source_ref,content,
                    answer_template,revision,is_active) VALUES (?,?,?,?,?,1,1)""",
                    (sid, item["nama_layanan"], source, content, template),
                )


# Hanya topik yang memiliki panduan awal di persyaratan dan template proyek.
_TOPICS = {
    101: r"krs|kartu rencana studi",
    106: r"kendala perkuliahan|kendala kuliah",
    108: r"tugas akhir",
    109: r"sistem akademik|sistem informasi akademik",
    203: r"beban mengajar",
    205: r"sistem akademik|sistem informasi akademik",
}
_HUMAN = re.compile(
    r"\b(?:petugas|manusia|operator|admin|staf|staff|cs|pembimbing|verifikasi|"
    r"\w*ubah\w*|\w*setuju\w*|\w*perbaiki|perbaikan|koreksi|hapus\w*|terbit\w*|"
    r"ganti|buka\s+kembali|nilai|password|sandi|otp|token|nik|rahasia|darurat|mendesak|segera)\b"
)
_GUIDANCE = re.compile(
    r"\b(?:syarat\w*|persyaratan|prosedur|cara|panduan|mekanisme|"
    r"perlu disiapkan|harus disiapkan|perlu dilampirkan|harus dilampirkan)\b"
)
_UNSUPPORTED = re.compile(
    r"\b(?:kapan|berapa|jadwal|batas|tanggal|biaya|kuota|maksimal|minimal|"
    r"deadline|gagal|rusak|error|tidak|belum|hilang|terkunci|kenapa|mengapa|"
    r"cuti|beasiswa|sidang|wisuda|bayar|pembayaran|reset|login|abaikan|instruksi)\b"
)


def answer(payload):
    """Jalankan pencocokan lokal, lalu tolak hasil yang tidak didukung panduan."""
    # Pakai pemilih referensi asli yang murni. Jangan masuk ke answer() milik
    # provider karena _call_llm dapat membaca pertanyaan dan isi KB mentah.
    if not isinstance(payload, dict) or type(payload.get("assignment_id")) is not int:
        return {"kind": "ESCALATE", "reason": "INVALID_PAYLOAD"}

    def escalate(reason):
        return integration._escalate(payload["assignment_id"], reason)

    if payload.get("requires_officer"):
        return escalate("OFFICIAL_ACTION_REQUIRED")
    rows = payload.get("knowledge_base")
    if not rows:
        return escalate("NO_ACTIVE_REFERENCE")
    if not isinstance(payload.get("question"), str) or not payload["question"].strip():
        return escalate("UNSAFE_INPUT")
    row = integration._pick_reference(payload["question"], rows)
    if row is None:
        return escalate("NO_MATCHING_REFERENCE")
    template = (row.get("answer_template") or "").strip()
    if not template:
        return escalate("NO_ACTIVE_REFERENCE")

    question = " ".join(payload["question"].lower().split())
    if _HUMAN.search(question):
        return escalate("OFFICIAL_ACTION_REQUIRED")
    sid = payload.get("service_id")
    topic = _TOPICS.get(sid)
    if not topic or not re.search(r"\b(?:" + topic + r")\b", question):
        return escalate("NO_MATCHING_REFERENCE")
    if (not _GUIDANCE.search(question)
            or _UNSUPPORTED.search(question)):
        return escalate("NO_MATCHING_REFERENCE")
    # Modul dasar menerima satu kata yang kebetulan sama. Pastikan topik juga
    # ditemukan di rujukan terpilih agar pertanyaan tidak dijawab lintas layanan.
    reference = f"{row.get('title', '')} {row.get('content', '')}"
    if not re.search(r"\b(?:" + topic + r")\b", reference, re.I):
        return escalate("NO_MATCHING_REFERENCE")
    if sid == 101 and re.search(r"\b(kendala|masalah|bentrok|ditolak|terhambat)\b", question):
        return escalate("OFFICIAL_ACTION_REQUIRED")
    return {"assignment_id": payload["assignment_id"], "kind": "TEMPLATE",
            "kb_id": row["kb_id"], "body": template[:10000]}
