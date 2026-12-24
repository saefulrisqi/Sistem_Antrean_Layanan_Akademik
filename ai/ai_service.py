"""
AI Service untuk penanganan tiket layanan.
Fitur: filter privasi, pencarian KB, integrasi API.
"""

import json
import logging
from typing import Dict, Optional
from datetime import datetime
import requests
import os

try:
    from .config import (
        AI_PROVIDER, AI_API_KEY, AI_TIMEOUT_SECONDS,
        ROUTER_API_KEY, ROUTER_API_URL, ROUTER_MODEL,
        GEMINI_API_KEY, GEMINI_API_URL, GEMINI_MODEL,
        AI_MODE, PRIVATE_FIELDS, MIN_RESPONSE_LENGTH, MAX_RESPONSE_LENGTH,
        LOG_LEVEL
    )
except ImportError:
    from config import (
        AI_PROVIDER, AI_API_KEY, AI_TIMEOUT_SECONDS,
        ROUTER_API_KEY, ROUTER_API_URL, ROUTER_MODEL,
        GEMINI_API_KEY, GEMINI_API_URL, GEMINI_MODEL,
        AI_MODE, PRIVATE_FIELDS, MIN_RESPONSE_LENGTH, MAX_RESPONSE_LENGTH,
        LOG_LEVEL
    )

logging.basicConfig(level=LOG_LEVEL, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class AIService:
    def __init__(self):
        self.provider = AI_PROVIDER
        self.mode = AI_MODE
        self.timeout = AI_TIMEOUT_SECONDS
        self.dataset = self._load_dataset()
    
    def _load_dataset(self) -> list:
        path = os.path.join(os.path.dirname(__file__), "..", "knowledge_base", "dataset_permasalahan_akademik.json")
        try:
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception as e:
            logger.warning(f"Load dataset gagal: {e}")
        return []
        
    def process_request(self, assignment_id: int, ticket_data: Dict, kb: Optional[list] = None, templates: Optional[list] = None) -> Dict:
        try:
            if not self._validate_input(ticket_data):
                return self._response_escalate(assignment_id, "INPUT_TIDAK_VALID")
            
            safe_data = {k: v for k, v in ticket_data.items() if k not in PRIVATE_FIELDS}
            
            if self._is_intervention_needed(ticket_data):
                return self._response_escalate(assignment_id, self._get_escalation_reason(ticket_data))
            
            match = self._search_kb(ticket_data, kb)
            if match:
                return self._response_answer(assignment_id, match["content"], match["kb_id"])
            
            ai_res = self._call_ai(safe_data)
            if ai_res and len(ai_res) >= MIN_RESPONSE_LENGTH:
                return self._response_answer(assignment_id, ai_res)
            
            template = self._search_template(ticket_data, templates)
            if template:
                return self._response_template(assignment_id, template)
            
            return self._response_escalate(assignment_id, "TIDAK_ADA_RESPON")
                    
        except Exception as e:
            logger.error(f"Error proses assignment {assignment_id}: {str(e)}")
            return self._response_escalate(assignment_id, "ERROR_INTERNAL")
    
    def _validate_input(self, data: Dict) -> bool:
        return all(k in data for k in ["description", "category_id", "service_id"])
    
    def _is_intervention_needed(self, data: Dict) -> bool:
        return data.get("category_id") in ["OFFICIAL_ACTION", "DATA_CHANGE", "IDENTITY_VERIFY"]
    
    def _get_escalation_reason(self, data: Dict) -> str:
        return {"OFFICIAL_ACTION": "OFFICIAL_ACTION_REQUIRED", "DATA_CHANGE": "DATA_MODIFICATION_REQUIRED", "IDENTITY_VERIFY": "IDENTITY_VERIFICATION_REQUIRED"}.get(data.get("category_id"), "UNKNOWN")
    
    def _search_kb(self, ticket: Dict, kb: Optional[list]) -> Optional[Dict]:
        if not kb or not self.dataset: return None
        
        desc = str(ticket.get("description", "")).lower()
        svc_id = ticket.get("service_id", "")
        u_type = {"mahasiswa": "STUDENT", "dosen": "LECTURER"}.get(ticket.get("user_type", "").lower(), ticket.get("user_type", "").upper())
        
        matches = []
        for entry in self.dataset:
            if u_type and entry.get("jenis_pengguna") != u_type: continue
            if svc_id and entry.get("id_layanan") != svc_id: continue
            
            keluhan = entry.get("keluhan", "").lower()
            clean_k = ''.join(c for c in keluhan if c.isalnum() or c.isspace()).lower()
            clean_d = ''.join(c for c in desc if c.isalnum() or c.isspace()).lower()
            
            if any(w in clean_d for w in clean_k.split()):
                matches.append({"id_permasalahan": entry.get("id_permasalahan"), "score": 80})
        
        if not matches: return None
        best = max(matches, key=lambda x: x["score"])
        item = next((i for i in kb if i.get("id_permasalahan") == best["id_permasalahan"]), None)
        
        if not item: return None
        
        nama, alasan, prior = item.get("nama_permasalahan"), item.get("alasan_prioritas"), item.get("prioritas_rekomendasi", "sedang")
        body = f"PRIORITAS {prior.upper()}: {nama}.\n\nALASAN: {alasan}\n\nLANGKAH: Silakan ajukan melalui sistem atau kunjungi layanan akademik."
        
        return {"kb_id": best["id_permasalahan"], "content": body}
    
    def _call_ai(self, data: Dict) -> Optional[str]:
        if self.mode == "demo": return f"[DEMO] Respons: {data.get('description', '')[:50]}"
        if self.provider == "gemini":
            try:
                url = f"{GEMINI_API_URL}/{GEMINI_MODEL}:generateContent"
                payload = {
                    "contents": [{"parts": [{"text": data.get("description", "")}]}],
                    "generationConfig": {
                        "maxOutputTokens": 500,
                        "thinkingConfig": {"thinkingBudget": 0},
                    },
                }
                res = requests.post(url, params={"key": GEMINI_API_KEY}, json=payload, timeout=self.timeout)
                if res.status_code == 400:
                    payload["generationConfig"].pop("thinkingConfig")
                    res = requests.post(url, params={"key": GEMINI_API_KEY}, json=payload, timeout=self.timeout)
                if res.status_code != 200: return None
                parts = res.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                return "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip() or None
            except Exception: return None
        if self.provider != "9router": return None
        
        try:
            payload = {
                "model": ROUTER_MODEL,
                "messages": [{"role": "system", "content": "Jawab ringkas dalam bahasa Indonesia."}, {"role": "user", "content": data.get("description", "")}],
                "temperature": 0.7, "max_tokens": 500, "stream": True
            }
            res = requests.post(ROUTER_API_URL, json=payload, headers={"Authorization": f"Bearer {ROUTER_API_KEY}"}, stream=True, timeout=self.timeout)
            if res.status_code != 200: return None
            
            content = ""
            for line in res.iter_lines():
                if line and line.startswith(b"data: "):
                    try:
                        data = json.loads(line[6:])
                        delta = data.get("choices", [{}])[0].get("delta", {}).get("content", "")
                        content += delta
                    except: continue
            return content
        except Exception: return None

    def _search_template(self, ticket: Dict, templates: Optional[list]) -> Optional[Dict]:
        if not templates: return None
        return next((t for t in templates if t.get("service_id") == ticket.get("service_id") and t.get("is_active")), None)
    
    def _response_answer(self, id: int, body: str, kb_id: str = None) -> Dict:
        return {"assignment_id": id, "kind": "ANSWER", "kb_id": kb_id, "body": body, "timestamp": datetime.now().isoformat()}
    
    def _response_template(self, id: int, t: Dict) -> Dict:
        return {"assignment_id": id, "kind": "TEMPLATE", "kb_id": t.get("kb_id"), "body": t.get("body"), "timestamp": datetime.now().isoformat()}
    
    def _response_escalate(self, id: int, reason: str) -> Dict:
        return {"assignment_id": id, "kind": "ESCALATE", "reason": reason, "timestamp": datetime.now().isoformat()}
