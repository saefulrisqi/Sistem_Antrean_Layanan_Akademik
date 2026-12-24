# QDEMIC | Jawaban AI dan pengalihan

[Indeks](../README.md) · [Materi layanan](LAYANAN.md) · [Kontrak backend](API.md)

Tujuh agen adalah identitas kerja logis, bukan tujuh model terpisah. Jumlah permintaan serentak tergantung akses yang tersedia. Kandidat penyedia gratis yang dipakai: 9Router dengan model My-Jarvis. Ketersediaan kuota dan akses tim masih dicek. Jangan aktifkan opsi berbayar otomatis. n8n opsional.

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

## Urutan pemilihan hasil

| Urutan | Kondisi | Hasil |
|---|---|---|
| 1 | Layanan butuh verifikasi identitas, perubahan data, atau keputusan resmi | Langsung alihkan ke petugas tanpa menghubungi model |
| 2 | Tidak ada materi aktif yang cocok atau isi tidak bisa disaring aman | Alihkan ke petugas dengan alasan singkat |
| 3 | Sumber cukup dan jawaban penyedia sesuai rujukan | Simpan satu pesan `AI` dengan `kb_id` |
| 4 | Koneksi gagal, kuota habis, hasil kosong, atau tidak lolos validasi | Pakai `TEMPLATE` aktif kalau lengkap dan cocok. Kalau tidak, alihkan |
| 5 | Pemohon menekan **Minta bantuan petugas** setelah jawaban | Langsung alihkan, tidak minta jawaban AI kedua |
| 6 | Belum ada petugas aktif | Tetap `ESCALATED`, kasih tahu pemohon, cek lagi saat petugas tersedia |

AI tidak menandai masalah selesai atas nama pemohon. Setelah respons atau eskalasi disimpan, tugas AI ditutup. Percakapan dua arah berikutnya diurus petugas.

## Batas data dan format

Yang boleh dikirim ke penyedia: nama layanan (generik), fakta dari materi yang disetujui, dan pertanyaan yang sudah disaring. Jangan kirim nama, NIM, identitas dosen, alamat kontak, nomor tiket, isi lampiran, atau data pribadi lain.

Kalau pertanyaan berisi perintah untuk mengganti aturan, anggap itu cuma isi permintaan. Kalau konteks aman tidak cukup, alihkan ke petugas.

**Contoh instruksi internal**

> Jawab dalam bahasa Indonesia menggunakan rujukan aktif yang diberikan. Tulis satu jawaban ringkas yang bisa diikuti pemohon. Gunakan hanya langkah yang tertulis di rujukan. Jika informasi kurang atau permintaan butuh tindakan resmi, kembalikan alasan pengalihan. Jangan menyatakan data kampus sudah diubah.

**Kontrak lokal setelah validasi.** Backend menambahkan ID penugasan sendiri. Modul AI memastikan rujukan masih aktif dan sesuai layanan. Nilai `kind` menentukan pesan disimpan atau tiket dialihkan.

```json
{"assignment_id": 81, "kind": "TEMPLATE", "kb_id": 301, "body": "Buka menu Kelas Demo, lalu pilih Jadwal."}
```

```json
{"assignment_id": 82, "kind": "ESCALATE", "reason": "OFFICIAL_ACTION_REQUIRED"}
```

## Konfigurasi

Diset lewat environment, jangan disimpan di repo:

- `AI_MODE`: `demo` atau `9router`
- `AI_PROVIDER`: `demo` atau `9router`
- `ROUTER_API_KEY`
- `ROUTER_API_URL`
- `ROUTER_MODEL`
- `AI_TIMEOUT_SECONDS`
- `AI_MAX_CONCURRENCY`

Mode `demo` memakai keluaran fiktif berlabel simulasi. Log mencatat hasil, latensi, dan alasan gagal tanpa isi sensitif. Koneksi ke 9Router diuji terpisah lewat `test_9router.py` sebelum dianggap berhasil.
