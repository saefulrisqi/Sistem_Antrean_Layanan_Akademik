"""Integration test untuk AI Service."""

import os
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ai_service import AIService

KB_PATH = "../knowledge_base/template_permasalahan.json"

def load_kb():
    if os.path.exists(KB_PATH):
        with open(KB_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

TEST_CASES = [
    {"assignment_id": 1, "user_type": "mahasiswa", "description": "Saya tidak bisa mengisi KRS", "category_id": "ACADEMIC", "service_id": "LM001"},
    {"assignment_id": 2, "user_type": "mahasiswa", "description": "Nilai mata kuliah saya belum muncul di portal", "category_id": "ACADEMIC", "service_id": "LM005"},
    {"assignment_id": 3, "user_type": "mahasiswa", "description": "Saya ingin mengajukan cuti kuliah", "category_id": "OFFICIAL_ACTION", "service_id": "LM007"},
    {"assignment_id": 4, "user_type": "dosen", "description": "Saya tidak bisa login ke sistem akademik", "category_id": "TECHNICAL", "service_id": "LD005"},
    {"assignment_id": 5, "user_type": "dosen", "description": "Saya mengalami kesulitan memasukkan nilai mahasiswa", "category_id": "TECHNICAL", "service_id": "LD006"},
]

if __name__ == "__main__":
    print("=" * 70)
    print("AI Service Test")
    print("=" * 70)
    
    kb = load_kb()
    print(f"KB: {len(kb)} items loaded\n")
    
    svc = AIService()
    
    passed = 0
    for test in TEST_CASES:
        result = svc.process_request(test["assignment_id"], test, kb=kb, templates=[])
        
        print(f"Test {test['assignment_id']}: {test['description'][:40]}...")
        print(f"  Result: {result['kind']}")
        if result.get("kb_id"):
            print(f"  KB ID: {result['kb_id']}")
        print()
        
        if result["kind"] in ["ANSWER", "ESCALATE", "TEMPLATE"]:
            passed += 1
    
    print("=" * 70)
    print(f"Passed: {passed}/{len(TEST_CASES)}")
