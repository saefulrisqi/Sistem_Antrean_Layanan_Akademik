> **Arsip versi sebelumnya.** Untuk build empat peran, gunakan [panduan saat ini](../README.md) dan [hasil pengujian terbaru](VERIFIKASI.md).

# Panduan Pembaruan Frontend (`FRONTEND_UPDATE.md`)

Panduan ini digunakan setiap kali Anggota 2 mendorong commit terbaru ke folder `frontend/` pada repositori utama.

## Alur Kerja Standar

```powershell
git pull origin main
python integration/build_ui.py --check
python integration/build_ui.py
python integration/run.py
```

Pengguna akhir juga tetap bisa langsung mengklik dua kali `integration/START.bat`. Launcher otomatis memanggil `build_ui.check_status()` sebelum server menyala.

## Mekanisme Deteksi Perubahan

`integration/build_ui.py` menghitung SHA-256 gabungan (manifest `.frontend_manifest.json`) atas:

- Seluruh file di `frontend/` (mengecualikan `node_modules/`, `dist/`, `.git/`, `__pycache__/`).
- Seluruh file di `integration/services/`, `integration/adapters/`, `integration/hooks/`, dan `integration/bindings/`.

Perbandingan manifest dilakukan terhadap `integration/site/.frontend_manifest.json`:

- Jika tidak ada perubahan → `--check` mengembalikan exit code `0` (`needs_rebuild: false`).
- Jika ada file CSS, logo, teks, layout, atau binding yang berubah → `--check` mengembalikan exit code `1` (`needs_rebuild: true`) disertai daftar `changed_files`.
- Ketika `python integration/run.py` dijalankan dan `needs_rebuild` bernilai `true`:
  - Bila Node.js/npm tersedia, `run.py` menjalankan rebuild otomatis ke direktori staging sementara.
  - Bila Node.js/npm **tidak** tersedia, `run.py` menampilkan **PERINGATAN** jujur bahwa build sebelumnya mungkin belum memuat perubahan terbaru.
  - Bila rebuild gagal (misalnya anchor binding berubah), `run.py` berhenti dengan pesan error jelas dan **tidak** menyajikan build lama seolah-olah versi terbaru.

## Keamanan Atomic Swap Build

`build_ui.py` membangun ke folder sementara `.site.new`, menyimpan `.frontend_manifest.json`, lalu menukar direktori secara atomik (`.site.bak` → rollback otomatis bila gagal). Jika terjadi `BindingError`, `npm ci` gagal, atau `vite build` gagal:

- `integration/site/` valid sebelumnya tetap utuh dan tidak terhapus.
- Tidak ada file di `frontend/` asli yang dimodifikasi.

## Penanganan Jika Binding Rusak Setelah `git pull`

Perubahan CSS, warna, font, logo, aset `public/`, dan layout di luar anchor ikut terbawa otomatis tanpa menyentuh `bindings.json`.

Jika Anggota 2 merombak struktur komponen yang berisi anchor (sehingga anchor tidak lagi muncul tepat 1 kali), `build_ui.py` keluar dengan kode `2` dan mencetak laporan terstruktur:

- `binding_id`
- `file`
- `component`
- `cause` (misal: `Anchor ditemukan 0 kali` atau `2 kali`)
- `recommendation`

Perbaiki hanya entri terkait di `integration/bindings/bindings.json`, lalu jalankan ulang:

```powershell
python integration/build_ui.py --lint
python integration/test_frontend_bindings.py
```

(Catatan: pada proyek ini `pytest` dijalankan dengan `PYTHONPATH=.` dari root repo, yaitu `python -m pytest -p no:cacheprovider integration/test_frontend_bindings.py`.)

## Batasan Kejujuran

Pembaruan otomatis 100% hanya berlaku untuk perubahan yang kompatibel dengan 21 anchor di `bindings.json` (CSS, warna, font, logo, aset, teks/layout di luar anchor). Perubahan besar pada struktur JSX yang mengubah blok anchor memerlukan penyesuaian manual pada `bindings.json`.
