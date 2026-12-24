> **Arsip versi sebelumnya.** Untuk build empat peran, gunakan [panduan saat ini](../README.md) dan [hasil pengujian terbaru](VERIFIKASI.md).

# Kendala di File Asli & Hal yang Menunggu Tim

Seluruh file di luar `integration/` dipertahankan 100% tanpa perubahan.

## 1. Perlu Perbaikan oleh Pemilik File Asli

| File | Baris | Penyebab | Dampak | Mitigasi di `integration/` & Rekomendasi |
|---|---|---|---|---|
| `algorithms/multi_server_scheduler.py` | 431–432 | Variabel `agent` diikat ulang oleh `:=` dan `for agent in (...)` dalam satu comprehension | Gagal diimpor langsung di Python 3.12 (`SyntaxError`) | Dimitigasi di memori oleh `compat.py`. Rekomendasi Anggota 4: ubah ke `self._agents[code].enabled`. |
| `bendase/backend/tickets/support/forms.py` | 96–112 | `_validate_field` tidak memeriksa atribut `pattern` pada `form_schema` | Backend murni di luar `portal.py` menerima huruf pada `nim`/`nidn` | Dimitigasi di server portal lewat `enforce_form_patterns()` di `portal.py`. Rekomendasi Anggota 3: tambahkan cek `re.fullmatch` di `forms.py`. |
| `ai/test_9router.py` | 30 | Memakai argumen `knowledge_base=[]` (nama parameter asli: `kb`) | `TypeError` bila dijalankan langsung | Tidak dipakai jalur produksi. Rekomendasi Anggota 5: ubah ke `kb=[]`. |
| `ai/test_ai.py` | 11 | Path `../knowledge_base/...` relatif terhadap CWD (`KB: 0 items loaded` dari root) | Lulus `5/5` hanya dari string `[DEMO]` | Jalur produksi diuji lewat `test_catalog.py` & `test_independent_audit.py`. Rekomendasi Anggota 5: pakai `Path(__file__).parent`. |
| `ai/ai_service.py` | 99 | Pencocokan `any(w in clean_d for w in clean_k.split())` terlalu longgar | Risiko salah jawab jika dipanggil tanpa filter | Dimitigasi ketat oleh `catalog.py` (0 salah jawab lintas layanan). |
| `ai/config.py` | 7–29 | `_load_dotenv()` dan `os.getenv(...)` hanya dibaca saat modul diimpor | Perubahan env runtime tidak terbaca `AIService` | `responder.py` mengimpor `ai.config` (memuat `ai/.env`) lalu memeriksa env live sebelum memanggil 9Router. |
| `ai/integration.py` | 150–159 | `_call_router(question, row)` dipanggil sebelum `answer_template` dan mengirim pertanyaan mentah (berisiko panggilan 9Router ganda & kebocoran PII jika digabung dengan `responder.py`) | Jika dipanggil langsung lewat `catalog.answer()`, memicu panggilan 9Router tambahan dan mengirim pertanyaan mentah | Dimitigasi thread-safe di `integration/catalog.py` dengan menonaktifkan `_router_enabled` selama pencocokan KB lokal. Rekomendasi Anggota 5: sanitasi PII dan dahulukan filter keselamatan/template. |
| `.gitignore` (root) | 1–33 | Hanya mengabaikan `.env` di bawah `/bendase/`, belum mencakup `ai/.env` | Risiko API key di `ai/.env` tidak sengaja ter-commit lewat `git add .` | Jangan commit `ai/.env`; packager ZIP juga memblokir seluruh `.env` dan `.env.*`. Rekomendasi Anggota 3/5: tambahkan `/ai/.env` pada `.gitignore` root (perlu persetujuan pemilik repo). |
| `frontend/package.json` | 9 | `"lint": "oxlint"` tanpa path target ikut memindai `node_modules/` | Ribuan warning dari paket pihak ketiga | Diverifikasi bersih lewat `npx oxlint src` (`0 warnings, 0 errors`). Rekomendasi Anggota 2: ubah ke `"oxlint src"`. |

## 2. Bagian yang Masih Menunggu Anggota Lain

- **Antarmuka Web Dosen (`LECTURER`) & Petugas (`OFFICER`):** desain PNG dan halaman React khusus kedua peran ini belum tersedia pada commit `bba86ea`. Seluruh API backend keduanya sudah siap dan teruji; portal menampilkan keterangan peran yang jelas tanpa antarmuka rekaan.
- **Layanan Prioritas Awal `HIGH` pada JSON Anggota 6:** 16 layanan pada `knowledge_base/layanan_*.json` saat ini bertanda `LOW` atau `MEDIUM`. Prioritas `HIGH` tetap berfungsi penuh lewat aging 180 menit, ubah prioritas manual di Portal Admin, atau penambahan/pengubahan layanan menjadi `HIGH` di Portal Admin.
- **Verifikasi Ketentuan Kampus & Koneksi Live 9Router:** isi materi akademik masih perlu verifikasi resmi kampus, dan API eksternal 9Router belum diuji live karena tanpa API key.
