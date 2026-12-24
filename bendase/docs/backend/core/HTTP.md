# API sesi, katalog dan administrasi QDEMIC

Pasangkan panduan ini dengan [API tiket, penugasan dan notifikasi](../tickets/README.md).

Semua rute di bawah relatif terhadap `http://127.0.0.1:8000/api/v1`. Gunakan JSON, satu cookie jar, dan header `X-CSRF-Token` pada semua operasi tulis, termasuk login. Ambil token lewat `GET /csrf` sebelum menulis. Setelah login, perubahan kata sandi, atau logout, ambil token baru. Cookie sesi ditandai HttpOnly dan SameSite=Lax untuk server HTTP lokal.

## Contoh masuk melalui PowerShell

```powershell
$base = 'http://127.0.0.1:8000/api/v1'
$csrf = Invoke-RestMethod "$base/csrf" -SessionVariable jar
$pw = [System.Net.NetworkCredential]::new('', (Read-Host "Kata sandi demo" -AsSecureString)).Password
try {
    Invoke-RestMethod "$base/session" -Method Post -WebSession $jar -ContentType 'application/json' -Headers @{'X-CSRF-Token'=$csrf.csrf_token} -Body (@{login_id='ADM001';password=$pw} | ConvertTo-Json)
} finally { Remove-Variable pw }
$csrf = Invoke-RestMethod "$base/csrf" -WebSession $jar
Invoke-RestMethod "$base/me" -WebSession $jar
Invoke-RestMethod "$base/admin/reports?format=json" -WebSession $jar
Invoke-RestMethod "$base/session" -Method Delete -WebSession $jar -Headers @{'X-CSRF-Token'=$csrf.csrf_token}
```

## Sesi dan pemantauan

| Metode dan rute | Akses | Masukan dan respons |
|---|---|---|
| GET /csrf | Publik | 200, objek `csrf_token` |
| POST /session | Publik | `login_id` dan `password` wajib. 200 berisi `user_id, login_id, display_name, role_code, program_code` |
| GET /me | Akun aktif | Identitas, `active_count` dihitung dari tiket selain COMPLETED dan CANCELLED. `quota_limit` bernilai 3 untuk pemohon dan 0 untuk peran lain |
| PATCH /me/password | Akun aktif | `old_password, new_password`, wajib berbeda. 204, sesi lain dicabut |
| DELETE /session | Akun aktif | 204, sesi dicabut |
| GET /services | STUDENT, LECTURER | Layanan dan kategori aktif sesuai peran. `category_name`, `form_schema` termasuk kolom bertipe file bila ada, `requires_officer` dan atribut layanan |
| GET /agents | OFFICER, ADMIN | Daftar `agent_id, code, home_priority, status, enabled` |

Daftar menerima `page` mulai 1 dan `per_page` bawaan 50, maksimal 100. Bentuk respons daftar adalah `{"items":[],"page":1,"total":0}`. Respons objek dikirim langsung. Tidak ada registrasi mandiri.

## Pengelolaan oleh ADMIN

Untuk setiap sumber daya, gunakan GET `/admin/{resource}` untuk daftar, POST `/admin/{resource}` untuk membuat data (201), serta PATCH `/admin/{resource}/{id}` untuk mengubah sebagian kolom (200). Nilai id adalah bilangan bulat. ID dibuat oleh database. Kolom bertanda ? opsional pada POST. Gunakan boolean JSON dan nonaktifkan referensi lama untuk menjaga riwayat.

| resource | id | Kolom permintaan |
|---|---|---|
| users | user_id | login_id, password, role_code, display_name, program_code, is_active? |
| agents | agent_id | code, home_priority, enabled?, status? |
| categories | category_id | name, is_active? |
| services | service_id | category_id, role_code, name, default_priority, spm_minutes, difficulty, success_criteria, form_schema, requires_officer?, is_active? |
| knowledge-base | kb_id | service_id, title, source_ref, content, answer_template?, revision?, is_active? |
| operational-hours | schedule_id | weekday atau specific_date, is_closed?, opens_at dan closes_at untuk hari buka |

- Akun dan agen baru aktif secara bawaan. Peran dan identitas login tetap. Admin bisa mengatur ulang kata sandi akun lain. Gunakan `/me/password` untuk diri sendiri. Server tidak mengembalikan hash. Kode `reason` opsional untuk audit perubahan admin adalah `ADMIN_REQUEST` (bawaan), `UNAVAILABLE`, atau `OTHER`. Hindari data pribadi dalam alasan.
- Tingkat yang diterima adalah HIGH, MEDIUM, LOW. Agen diberi status AVAILABLE, ERROR atau INACTIVE oleh admin. BUSY berasal dari penugasan. PATCH `{"enabled":false}` mempertahankan tugas berjalan sampai selesai.
- Layanan memakai peran STUDENT atau LECTURER dan SPM bilangan bulat positif. Kategori dan peran dikunci setelah digunakan tiket. `form_schema` berupa daftar objek dengan `key` unik, `label`, `type`, `required` boolean. Tipe tersedia text, textarea, number, integer, date, select, radio, multiselect, checkbox, boolean, file dan email. Untuk select, radio dan multiselect, sertakan `options` berisi teks unik.
- PATCH materi rujukan menghasilkan `kb_id` baru, menambah `revision` dan menonaktifkan versi lama. PATCH khusus `is_active` hanya mengubah aktivasi. Gunakan POST untuk sumber berbeda. Periksa ID hasil PATCH sebelum menyimpan referensi.
- Kalender memakai WIB, weekday ISO 1 (Senin) sampai 7, tanggal YYYY-MM-DD, jam HH:MM. Contoh libur fiktif `{"specific_date":"2026-12-22","is_closed":true}`. Interval buka pada hari yang sama boleh bersebelahan. Tanggal khusus mengesampingkan aturan mingguan saat adapter kalender membacanya.

## Pengaturan, audit dan laporan ADMIN

| Metode dan rute | Perilaku |
|---|---|
| GET /admin/settings | Objek `timezone`, `ai_max_concurrency`, `estimate_sample_size` |
| PATCH /admin/settings | Kirim sebagian kunci. Zona waktu Asia/Jakarta tetap. Kapasitas dan sampel bilangan bulat positif. Kunci internal dan rahasia ditolak |
| GET /admin/logs | Filter opsional `ticket_id`, `actor_id`, `from`, `to` dan paginasi. Peristiwa terbaru lebih dulu |
| GET /admin/reports | `from`, `to` opsional, `format=json` (bawaan), `pdf` atau `xlsx`. Unduhan memakai nama qdemic.pdf atau qdemic.xlsx |
| POST /admin/simulations | Meneruskan objek JSON ke `algorithm.simulate(payload)`. Tanpa simulator, 503 SIMULATION_UNAVAILABLE |

Filter periode inklusif mengikuti WIB dari awal tanggal pertama hingga sebelum tengah malam sesudah tanggal terakhir. Audit memakai waktu peristiwa. Laporan memakai waktu pengajuan dan status terkini, misalnya `/admin/reports?from=2026-12-21&to=2026-12-22&format=xlsx`.

Semua format berbagi satu rekap tanpa identitas. `total` adalah jumlah tiket, `active` mengecualikan tiket selesai dan batal. `by_status` serta `by_priority` dihitung per tiket. Rerata menit tunggu hingga mulai memakai tiket yang sudah mulai. Rerata waktu hingga selesai dan rerata kerja aktif memakai tiket selesai dengan waktu yang tersedia. Kerja aktif menjumlahkan selisih mulai dan akhir setiap tugas, sehingga jeda konfirmasi tidak dihitung. `spm_met` dan `spm_exceeded` membandingkan durasi itu dengan SPM layanan saat laporan dibuat. `spm_unknown` menghitung tiket selesai tanpa rekaman kerja. Nilai kosong adalah null dalam JSON dan tanda minus di berkas. Ekspor meratakan kelompok dengan tanda titik.

## Kesalahan

Contoh respons `{"error":{"code":"AUTH_REQUIRED","message":"Silakan masuk."}}`. HTTP 401 untuk sesi atau kredensial tidak sah, 403 untuk peran atau CSRF, 404 untuk data tak ditemukan, 409 untuk konflik, 422 untuk validasi dan 503 untuk dependensi tidak tersedia. Jika `TICKET_HOOK_UNAVAILABLE` muncul, status petugas tidak berubah dan tugas terbukanya tetap utuh.
