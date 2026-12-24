# Integrasi Modul AI

Status: backend (Flask) sudah tersambung lewat `ai/integration.py`.

## Cara backend manggil AI

Backend cari modul bernama `ai.integration` lalu panggil `answer(payload)`.
Payload sudah disaring backend (tanpa nama, nomor tiket, lampiran).

Field payload:
- `assignment_id` — int
- `requires_officer` — bool
- `question` — pertanyaan user yang sudah dibersihkan
- `service_id`, `service_name`
- `safe_form_data` — pilihan formulir (select/radio) yang aman
- `knowledge_base` — list rujukan aktif untuk layanan itu:
  `kb_id`, `title`, `source_ref`, `content`, `answer_template`, `revision`

## Hasil yang harus dikembalikan

Jawaban AI/TEMPLATE:
```json
{
  "assignment_id": 81,
  "kind": "TEMPLATE",
  "kb_id": 301,
  "body": "Langkah penyelesaian..."
}
```

- `kind`: `AI` (jawab dari `content`) atau `TEMPLATE` (pakai `answer_template`)
- `kb_id`: wajib ID asli dari `knowledge_base` di payload
- `body`: teks jawaban, maksimal 10000 karakter

Eskalasi ke petugas:
```json
{
  "assignment_id": 81,
  "kind": "ESCALATE",
  "reason": "NO_MATCHING_REFERENCE"
}
```

- `reason`: huruf besar, angka, underscore (contoh: `OFFICIAL_ACTION_REQUIRED`, `UNSAFE_INPUT`, `NO_ACTIVE_REFERENCE`)

## Yang dilakukan `integration.py`

1. `requires_officer` → `ESCALATE / OFFICIAL_ACTION_REQUIRED`
2. KB kosong → `ESCALATE / NO_ACTIVE_REFERENCE`
3. Pertanyaan kosong → `ESCALATE / UNSAFE_INPUT`
4. Cocokkan kata kunci pertanyaan dengan `title` + `content` + `answer_template` dari KB
5. Ada yang cocok → balas pakai `answer_template` (kind `TEMPLATE`) atau `content` (kind `AI`)
6. Tidak ada yang cocok → `ESCALATE / NO_MATCHING_REFERENCE`

## Syarat jalan di backend

Backend cari `ai.integration` dari folder `bendase/`.
Folder `ai/` ada di root repo, jadi set `PYTHONPATH` ke root repo sebelum jalankan backend:

```powershell
cd bendase
$env:PYTHONPATH = "C:\path\ke\Sistem_Antrean_Layanan_Akademik"
py -m backend scheduler --once
```

Penjadwal juga butuh `algorithms/integration.py` dari Anggota 4. Tanpa itu,
backend skip klaim AI.

## Service mandiri (`ai_service.py`)

Dipakai untuk testing KB lokal dan panggilan 9Router.

```python
from ai_service import AIService

service = AIService()
result = service.process_request(
    assignment_id=1,
    ticket_data={
        "user_type": "mahasiswa",
        "description": "Saya tidak bisa mengisi KRS",
        "category_id": "ACADEMIC",
        "service_id": "LM001"
    },
    kb=kb_data
)
```

Output `kind`: `ANSWER`, `TEMPLATE`, atau `ESCALATE`.

Config diambil dari environment / file `ai/.env` (lihat `config.py`).

Gemini:
`AI_MODE=gemini`, `AI_PROVIDER=gemini`, `GEMINI_API_KEY`, `GEMINI_MODEL`,
`AI_TIMEOUT_SECONDS`.

9Router:
`AI_MODE=9router`, `AI_PROVIDER=9router`, `ROUTER_API_KEY`,
`ROUTER_API_URL`, `ROUTER_MODEL`, `AI_TIMEOUT_SECONDS`.

## Testing

```bash
cd ai
py test_ai.py
```

Harus output `Passed: 5/5`.
