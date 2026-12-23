"""
Test 9Router API langsung (force AI call, skip KB)
"""

import json
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from ai_service import AIService

# Test case tanpa KB match → force AI call
test_data = {
    "assignment_id": 999,
    "user_type": "mahasiswa",
    "description": "Bagaimana cara mengajukan beasiswa penelitian?",
    "category_id": "C999",
    "service_id": "LM999",
}

print("=" * 70)
print("Test 9Router API Direct Call")
print("=" * 70)

service = AIService()

# Call tanpa KB → force AI provider
result = service.process_request(
    assignment_id=test_data["assignment_id"],
    ticket_data=test_data,
    knowledge_base=[],  # KB kosong → paksa call AI
    templates=[]
)

print("\nResult:")
print(json.dumps(result, indent=2, ensure_ascii=False))

if result["kind"] == "ESCALATE":
    print("\n⚠️  AI call failed or returned escalate")
elif result["kind"] == "ANSWER":
    print("\n✓ AI response received")
    print(f"Body preview: {result['body'][:200]}...")
