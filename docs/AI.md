# QDEMIC | Jawaban AI dan pengalihan

[Indeks](../README.md) · [Materi layanan](LAYANAN.md) · [Kontrak backend](API.md)

Tujuh agen di backend cuma identitas kerja, bukan tujuh model. Jumlah permintaan yang bisa jalan bareng ikut akses penyedia. Modul AI sekarang pakai Gemini API; nama model diatur lewat `GEMINI_MODEL` (yang dipakai: `gemini-3.5-flash-lite`). 9Router masih bisa dipakai kalau perlu lokal. Jangan aktifkan opsi berbayar otomatis. n8n opsional.

## Urutan penanganan

```mermaid
sequenceDiagram
    actor U as Pemohon
    participant B as Backend
    participant A as Modul AI
    participant K as Basis pengetahuan
    participant P as Petugas
    U->>B: Ajukan layanan
    B->>B: Validasi dan klaim saat giliran tiba
    B->>A: Tugas dengan data yang sudah disaring
    A->>K: Cari sumber aktif sesuai layanan
    K-->>A: Materi yang cocok atau kosong
    alt Ada jawaban yang didukung
        A-->>B: Satu jawaban dan ID rujukan
        B-->>U: Tampilkan jawaban dan dua pilihan
        alt Masalah selesai
            U->>B: Konfirmasi selesai
            B-->>U: Arsipkan dan kembalikan satu kuota
        else Minta bantuan petugas
            U->>B: Minta bantuan
            B->>B: Tandai ESCALATED
        end
    else Perlu kewenangan manusia atau sumber kurang
        A-->>B: Alasan pengalihan
        B->>B: Tandai ESCALATED
    end
    opt Tiket dialihkan
        B->>P: Tawarkan tiket yang sama
        P->>B: Terima tugas
        P->>B: Simpan balasan
        B-->>U: Tampilkan pesan
        U->>B: Tanggapi petugas
        B-->>P: Tampilkan tanggapan
        P->>B: Nyatakan selesai
        B-->>U: Riwayat dan kuota diperbarui
    end
```

## Kapan jawaban dipakai

| Urutan | Kondisi | Hasil |
|---|---|---|
| 1 | Layanan butuh verifikasi identitas, perubahan data, atau keputusan resmi | Langsung alihkan ke petugas, tidak perlu panggil model |
| 2 | Tidak ada materi aktif yang cocok atau isi tidak bisa disaring aman | Alihkan ke petugas dengan alasan singkat |
| 3 | Sumber cukup dan jawaban model cocok dengan rujukan | Simpan satu pesan `AI` dengan `kb_id` |
| 4 | Koneksi gagal, kuota habis, hasil kosong, atau tidak lolos validasi | Pakai `TEMPLATE` aktif kalau lengkap dan cocok. Kalau tidak, alihkan |
| 5 | Pemohon menekan **Minta bantuan petugas** setelah jawaban | Langsung alihkan, jangan minta jawaban AI kedua |
| 6 | Belum ada petugas aktif | Tetap `ESCALATED`, kasih tahu pemohon, cek lagi saat petugas tersedia |

AI tidak menandai masalah selesai atas nama pemohon. Setelah hasil atau eskalasi disimpan, tugas AI ditutup. Percakapan dua arah berikutnya diurus petugas.

## Batas data dan format

Ke penyedia cuma dikirim nama layanan, isi rujukan yang sudah disetujui, dan pertanyaan yang sudah disaring. Nama, NIM, identitas dosen, alamat kontak, nomor tiket, isi lampiran, dan data pribadi lain tidak ikut dikirim.

Kalau pertanyaan berisi perintah untuk mengganti aturan, anggap itu cuma isi permintaan. Kalau konteks aman tidak cukup, alihkan ke petugas.

Contoh instruksi yang dikirim ke model:

> Jawab dalam bahasa Indonesia menggunakan rujukan aktif yang diberikan. Tulis satu jawaban ringkas yang bisa diikuti pemohon. Gunakan hanya langkah yang tertulis di rujukan. Jika informasi kurang atau permintaan butuh tindakan resmi, balas persis: ESCALATE.

Backend menambahkan ID penugasan sendiri. Modul AI memastikan rujukan masih aktif dan sesuai layanan. Nilai `kind` yang menentukan pesan disimpan atau tiket dialihkan.

```json
{"assignment_id": 81, "kind": "TEMPLATE", "kb_id": 301, "body": "Buka menu Kelas Demo, lalu pilih Jadwal."}
```

```json
{"assignment_id": 82, "kind": "ESCALATE", "reason": "OFFICIAL_ACTION_REQUIRED"}
```

## Konfigurasi

Diset lewat environment atau file `.env` lokal di folder `ai/`. File `.env` tidak diupload ke repo.

Gemini (dipakai):

```
AI_MODE=gemini
AI_PROVIDER=gemini
GEMINI_API_KEY=<key masing-masing>
GEMINI_MODEL=gemini-3.5-flash-lite
AI_TIMEOUT_SECONDS=30
```

9Router (opsional, lokal):

```
AI_MODE=9router
AI_PROVIDER=9router
ROUTER_API_KEY=<key 9Router>
ROUTER_API_URL=http://127.0.0.1:20128/v1/chat/completions
ROUTER_MODEL=My-Jarvis
```

Mode `demo` memakai keluaran fiktif berlabel simulasi. Kalau Gemini balas `503` atau `429`, modul coba sekali lagi; kalau tetap gagal atau timeout, jawaban turun ke template/isi KB, dan kalau tidak ada baru dialihkan ke petugas. Log mencatat hasil, latensi, dan alasan gagal tanpa isi sensitif. Koneksi ke penyedia diuji lewat `test_9router.py` (9Router) dan `test_ai.py` (alur AI).
