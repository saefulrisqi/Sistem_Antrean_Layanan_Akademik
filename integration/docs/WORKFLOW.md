> **Arsip versi sebelumnya.** Untuk build empat peran, gunakan [panduan saat ini](../README.md) dan [hasil pengujian terbaru](VERIFIKASI.md).

# Alur Bisnis & Siklus Tiket QDEMIC

Mengacu pada `PRD.md`, `ERD.md`, `ALGORITMA.md`, `AI.md`, dan `ANTARMUKA.md`.

## Peran & Status Antarmuka

- `STUDENT`: Portal Mahasiswa lengkap end-to-end (`LM001`–`LM009` → `101`–`109`, kuota maks. 3 aktif, validasi angka NIM di UI & server).
- `ADMIN`: Portal Administrator lengkap end-to-end (`ADM001`, terhubung penuh ke `/api/v1/admin/*`, `/api/v1/tickets/{id}/priority`, ekspor PDF/Excel, dan simulasi visualisasi algoritma).
- `LECTURER`: API backend lengkap (`LD001`–`LD007` → `201`–`207`, validasi angka NIDN di server, kuota maks. 3 aktif); menunggu frontend dosen dari tim.
- `OFFICER`: API backend lengkap (`PTG001`–`PTG006`, penawaran beban terendah satu prodi, `accept`, chat 2 arah, `transfer`, `complete`, pelepasan otomatis saat dinonaktifkan); menunggu frontend petugas dari tim.

## Siklus Status & Aturan Kuota

| Status | Memakai Kuota? | Perilaku & Hak Akses |
|---|---|---|
| `WAITING` | Ya | Masuk `PriorityQueue` (`BinaryMinHeap`), posisi & estimasi langsung dihitung `WaitTimeEstimator`; pemohon boleh edit/unggah lampiran (mereset aging & urutan tingkat) atau batal (kuota kembali 1); Admin boleh mengubah prioritas manual dengan alasan. |
| `AI_PROCESSING` | Ya | Diklaim atomik oleh salah satu dari 7 agen AI (`3/2/2`); edit/batal ditutup. |
| `AI_RESPONDED` | Ya | Maksimal 1 jawaban otomatis tersimpan; kuota **tetap terpakai** sampai pemohon memilih **Masalah selesai** (`COMPLETED`) atau **Minta bantuan petugas** (`ESCALATED`). |
| `ESCALATED` | Ya | Ditawarkan otomatis ke petugas aktif satu prodi dengan tugas terbuka paling sedikit. |
| `HUMAN_PROCESSING` | Ya | Percakapan 2 arah pemohon ↔ petugas penanggung jawab; petugas lain satu prodi hanya melihat ringkasan tanpa PII/pesan/lampiran. |
| `COMPLETED` | Tidak | Kuota kembali 1; pemohon dapat memberi rating (1–5) atau membuka kembali (`reopen` → `ESCALATED` bila kuota aktif < 3, nomor tiket tetap). |
| `CANCELLED` | Tidak | Kuota kembali 1; riwayat tetap tersimpan. |
