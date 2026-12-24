"""Uji katalog dengan SQLite sementara dan modul asli proyek."""

import json
import os
import tempfile
import unittest
from unittest.mock import patch

import catalog
from backend import create_app
from backend.core.db import get_db
from backend.tickets.support.forms import validate_form_data
from database.seed import seed_demo


class CatalogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        with patch.dict(os.environ, QDEMIC_HOME=folder.name, DEMO_PASSWORD="test-only"):
            context = create_app({"TESTING": True}).app_context()
            context.push()
            cls.addClassCleanup(context.pop)
            seed_demo()
            catalog.install()
            catalog.install()

    def test_services(self):
        db = get_db()
        rows = db.execute("SELECT * FROM services WHERE is_active=1").fetchall()
        self.assertEqual(len(rows), 16)
        self.assertEqual(sum(row["role_code"] == "STUDENT" for row in rows), 9)
        self.assertEqual(db.execute("SELECT count(*) FROM knowledge_base WHERE is_active=1").fetchone()[0], 16)
        self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
        for row in rows:
            fields = json.loads(row["form_schema"])
            data = {f["key"]: {"integer": 3, "date": "2026-01-01"}.get(f["type"], "12345")
                    for f in fields if f["type"] != "file"}
            self.assertEqual(validate_form_data(row["form_schema"], data, has_attachments=True), data)

    def respond(self, sid, question):
        db = get_db()
        officer = db.execute("SELECT requires_officer FROM services WHERE service_id=?", (sid,)).fetchone()[0]
        refs = db.execute("SELECT * FROM knowledge_base WHERE service_id=? AND is_active=1", (sid,))
        return catalog.answer(dict(assignment_id=1, service_id=sid, question=question,
                                   requires_officer=bool(officer), knowledge_base=list(map(dict, refs))))

    def test_weak_match(self):
        result = catalog.answer({
            "assignment_id": 42, "service_id": 108, "question": "Apa syarat tugas akhir?",
            "knowledge_base": [{"kb_id": 2, "title": "Syarat cuti", "answer_template": "Cuti"}],
        })
        self.assertEqual(result["kind"], "ESCALATE")

    @patch("requests.sessions.Session.request", side_effect=AssertionError)
    def test_local(self, network):
        for sid, question in [
            (101, "Apa syarat pengisian KRS?"),
            (106, "Bagaimana cara melaporkan kendala perkuliahan?"),
            (108, "Apa syarat konsultasi tugas akhir?"),
            (109, "Apa syarat pengaduan kesalahan sistem akademik?"),
            (203, "Apa syarat konsultasi beban mengajar?"),
            (205, "Bagaimana cara melaporkan kendala sistem akademik?"),
        ]:
            result = self.respond(sid, question)
            self.assertEqual(result["kind"], "TEMPLATE", question)
            self.assertIn("Persyaratan layanan", result["body"])
        for sid, question in [
            (102, "Tolong terbitkan surat aktif kuliah."),
            (101, "Bagaimana cara mengubah KRS?"),
            (101, "Berapa maksimal SKS KRS?"),
            (101, "Apa syarat KRS? Saya ingin bicara langsung dengan petugas."),
            (108, "Apa syarat cuti kuliah?"),
            (108, "Apa jadwal sidang tugas akhir?"),
            (108, "Printer rusak total"),
            (109, "Bagaimana cara reset password sistem akademik?"),
        ]:
            self.assertEqual(self.respond(sid, question)["kind"], "ESCALATE", question)
        network.assert_not_called()


if __name__ == "__main__":
    unittest.main()
