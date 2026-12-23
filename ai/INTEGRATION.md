# Integrasi AI Module ke Backend

Status: Ready. 5/5 test pass.

## Gimana cara pakainya

Backend cukup import dan panggil:

```python
from ai.ai_service import AIService

service = AIService()
result = service.process_request(
    assignment_id=1,
    ticket_data={
        "user_type": "mahasiswa",
        "description": "Saya tidak bisa mengisi KRS",
        "category_id": "ACADEMIC",
        "service_id": "LM001"
    },
    kb=kb_data,  # optional, akan load dari file
    templates=template_data  # optional
)
```

Output JSON:

```json
{
  "assignment_id": 1,
  "kind": "ANSWER",
  "kb_id": "PM001",
  "body": "PRIORITAS SEDANG: Tidak dapat mengisi KRS...",
  "timestamp": "2026-12-23T21:47:42.862558"
}
```

## Output tipe apa aja

**ANSWER** - KB match ketemu
```json
{
  "assignment_id": 1,
  "kind": "ANSWER",
  "kb_id": "PM001",
  "body": "...",
  "timestamp": "..."
}
```

**ESCALATE** - Butuh manusia (cuti, perubahan data, dll)
```json
{
  "assignment_id": 3,
  "kind": "ESCALATE",
  "reason": "OFFICIAL_ACTION_REQUIRED",
  "timestamp": "..."
}
```

**TEMPLATE** - Fallback kalo KB kosong
```json
{
  "assignment_id": 2,
  "kind": "TEMPLATE",
  "kb_id": 301,
  "body": "...",
  "timestamp": "..."
}
```

## Setup

Butuh `.env` di folder `/ai`:

```
AI_MODE=demo
AI_PROVIDER=9router
ROUTER_API_KEY=your_key_here
ROUTER_API_URL=https://api.9router.com/v1/chat/completions
ROUTER_MODEL=My-Jarvis
AI_TIMEOUT_SECONDS=30
PRIVATE_FIELDS=user_id,user_email,user_phone,user_address,ticket_number,attachment_path
MIN_RESPONSE_LENGTH=10
MAX_RESPONSE_LENGTH=2000
LOG_LEVEL=INFO
```

Mode `demo` buat testing. Pake `9router` kalo mau API real.

## Workflow

1. Backend terima tiket dari user
2. Validasi form (description, category_id, service_id)
3. Load KB dari knowledge-base/ folder
4. Call `service.process_request()`
5. Simpan result ke database
6. Update ticket status sesuai kind (ANSWER → AI_RESPONDED, ESCALATE → ESCALATED)
7. Frontend display result

## Input yang dibutuh

Minimal:
- `description` - pertanyaan user
- `category_id` - tipe tiket (ACADEMIC, TECHNICAL, OFFICIAL_ACTION, dll)
- `service_id` - service code (LM001, LD005, dll)
- `user_type` - mahasiswa atau dosen

Field lain boleh tapi bakal di-filter (privacy):
- user_id, user_email, user_phone, dll

## Knowledge Base

Auto-load dari `/knowledge-base/`:
- `template_permasalahan.json` — 33 KB entries
- `dataset_permasalahan_akademik.json` - 165 keluhan untuk matching

Jangan perlu pass dari backend.

## Testing

```bash
cd ai
python test_ai.py
```

Harus output: `Passed: 5/5`

## Notes

- KB search gunakan keyword matching + user_type filter
- Jika KB tidak match, coba 9Router API (kalo mode production)
- Jika 9Router gagal/timeout, return ESCALATE
- Private fields otomatis dihapus sebelum kirim ke API
