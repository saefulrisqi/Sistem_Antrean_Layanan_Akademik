# QDEMIC: Modul Algoritma Antrean Layanan Akademik

Inti logika Sistem Antrean Layanan Akademik: mengatur urutan tiket, membagi tiket ke agen AI, mengalihkan ke petugas manusia, memperkirakan waktu tunggu, dan membandingkan kinerja dengan antrean FIFO.

Modul ini ditulis dengan Python murni tanpa dependensi pihak ketiga. Antrean dan heap dibuat sendiri, tanpa `heapq` maupun `queue.PriorityQueue`.

## Daftar Isi

1. [Ringkasan fitur](#ringkasan-fitur)
2. [Struktur berkas](#struktur-berkas)
3. [Alur sistem](#alur-sistem)
4. [Penjelasan algoritma](#penjelasan-algoritma)
5. [Cara menjalankan](#cara-menjalankan)
6. [Kompleksitas](#kompleksitas)
7. [Hasil simulasi](#hasil-simulasi)
8. [Batasan yang perlu diketahui](#batasan-yang-perlu-diketahui)

## Ringkasan Fitur

| Fitur | Aturan |
| --- | --- |
| Tingkat prioritas | `HIGH`, `MEDIUM`, `LOW` |
| Urutan dalam satu tingkat | Yang masuk lebih dulu dilayani lebih dulu |
| Aging | Naik satu tingkat setiap 180 menit kerja |
| Agen AI bawaan | 7 agen: `T-1..T-3` (HIGH), `S-1..S-2` (MEDIUM), `R-1..R-2` (LOW) |
| Jam layanan bawaan | Senin–Jumat, 08.00–16.00 WIB |
| Rata-rata durasi | 10 sampel terakhir per layanan |

## Struktur Berkas

| Berkas | Fungsi | Komponen utama |
| --- | --- | --- |
| `enums.py` | Nilai baku status, prioritas, peran, dan transisi status | `TicketStatus`, `Priority`, `AIStatus` |
| `models.py` | Model data dan validasi | `Ticket`, `AIAgent`, `Officer`, `Assignment` |
| `linked_queue.py` | Antrean FIFO berbasis linked list | `LinkedQueue` |
| `binary_heap.py` | Min-heap dengan peta posisi | `BinaryMinHeap` |
| `priority_queue.py` | Tiga heap, satu per prioritas | `PriorityQueue` |
| `aging.py` | Kenaikan prioritas otomatis | `AgingManager` |
| `operating_calendar.py` | Jam kerja, libur, dan hitungan menit kerja | `OperatingCalendar` |
| `multi_server_scheduler.py` | Pembagian tiket ke agen AI | `MultiServerScheduler` |
| `officer_assignment.py` | Pembagian tiket eskalasi ke petugas | `OfficerAssigner` |
| `moving_average.py` | Rata-rata durasi layanan | `CircularDurationBuffer`, `MovingAverageTracker` |
| `wait_time_estimator.py` | Perkiraan waktu tunggu | `WaitTimeEstimator` |
| `simulation.py` | Simulasi FIFO dan Priority Queue | `compare_fifo_and_priority` |
| `visualization.py` | Ubah struktur data menjadi JSON | `serialize_priority_queue`, `capture_operation_diff` |
| `benchmark.py` | Pengukuran kinerja | `run_full_benchmark_suite` |

## Alur Sistem

```mermaid
flowchart TD
    A[Tiket masuk: WAITING] --> B[PriorityQueue<br/>HIGH / MEDIUM / LOW]
    B -->|180 menit kerja| C[Aging: naik satu tingkat]
    C --> B
    B --> D{Layanan buka dan<br/>agen serta slot tersedia?}
    D -->|Tidak| B
    D -->|Ya| E[MultiServerScheduler: AI_PROCESSING]
    E -->|AI atau TEMPLATE| F[AI_RESPONDED]
    E -->|ESCALATE| G[ESCALATED]
    F -->|Selesai| H[COMPLETED]
    F -->|Belum puas| G
    G --> I[OfficerAssigner memilih petugas]
    I -->|Petugas menerima| J[HUMAN_PROCESSING]
    J --> H
```

### Siklus status tiket

| Dari | Boleh menjadi |
| --- | --- |
| `WAITING` | `WAITING`, `AI_PROCESSING`, `CANCELLED` |
| `AI_PROCESSING` | `AI_RESPONDED`, `ESCALATED` |
| `AI_RESPONDED` | `COMPLETED`, `ESCALATED` |
| `ESCALATED` | `HUMAN_PROCESSING` |
| `HUMAN_PROCESSING` | `HUMAN_PROCESSING`, `ESCALATED`, `COMPLETED` |
| `COMPLETED` | `ESCALATED` |
| `CANCELLED` | (akhir) |

## Penjelasan Algoritma

### 1. Linked Queue (FIFO)

Linked list satu arah dengan penunjuk `head` dan `tail`. `enqueue` menambah di ekor, `dequeue` mengambil dari kepala, keduanya O(1). Antrean kosong mengembalikan penanda `EMPTY`.

Dipakai sebagai **pembanding** di simulasi, untuk menunjukkan hasil jika tiket dilayani murni menurut urutan datang.

### 2. Binary Min-Heap

Pohon biner yang disimpan dalam array. Elemen dengan kunci terkecil selalu di akar (indeks 0).

- Induk indeks `i`: `(i - 1) // 2`
- Anak: `2i + 1` dan `2i + 2`
- `insert`: taruh di akhir, lalu **sift up** selama lebih kecil dari induknya.
- `extract_min` / `remove`: tukar dengan elemen terakhir, buang, lalu **sift up** atau **sift down**.
- `heapify`: bangun heap dari banyak data sekaligus dalam O(n).

Peta `id → indeks` diperbarui pada setiap pertukaran. Karena itu tiket tertentu dapat ditemukan dalam O(1) dan dihapus dalam O(log n) tanpa menelusuri seluruh array.

### 3. Priority Queue

Terdiri dari tiga min-heap terpisah. Kunci setiap tiket adalah `(queue_entered_at, entry_seq)`: waktu masuk, lalu nomor urut sebagai pemecah seri.

Pengambilan tiket memeriksa `HIGH`, lalu `MEDIUM`, lalu `LOW`.

| Operasi | Kegunaan |
| --- | --- |
| `insert` | Memasukkan tiket `WAITING` |
| `extract_min` | Mengambil tiket paling berhak |
| `remove` | Mengeluarkan tiket, misalnya dibatalkan |
| `update_priority` | Memindahkan tiket ke heap lain |
| `requeue_back` | Memindahkan ke belakang pada tingkat yang sama |
| `to_ordered_list` | Melihat urutan tanpa mengubah antrean |

Tiket yang keluar dari antrean lewat operasi baca adalah salinan, sehingga perubahan dari luar tidak merusak heap.

### 4. Aging (anti-starvation)

Tanpa aging, tiket `LOW` bisa tidak pernah dilayani jika tiket prioritas tinggi terus datang.

1. Hanya tiket `LOW` dan `MEDIUM` yang diperiksa.
2. Jadwal naik = `aging_started_at` + 180 menit **kerja**.
3. Semua kenaikan yang jatuh tempo dimasukkan ke heap peristiwa dan diproses urut waktu.
4. Tiket naik satu tingkat. Waktu masuk antreannya diubah menjadi waktu promosi, sehingga ia berada di belakang tiket yang lebih dulu ada di tingkat itu.
5. Hitungan diulang dari nol untuk kenaikan berikutnya. Versi tiket bertambah.

Contoh: tiket `LOW` masuk Senin 15.00.

| Waktu | Kejadian |
| --- | --- |
| Senin 15.00–16.00 | Terhitung 60 menit |
| Selasa 08.00–10.00 | Genap 180 menit, naik ke `MEDIUM` |
| Selasa 13.00 | 180 menit berikutnya, naik ke `HIGH` |

### 5. Kalender Operasional

Menghitung apakah layanan buka, berapa menit kerja di antara dua waktu, kapan suatu durasi kerja terpenuhi, dan kapan buka berikutnya. Mendukung jadwal mingguan, beberapa sesi per hari, hari libur, dan jadwal khusus per tanggal. Jadwal khusus per tanggal mengalahkan jadwal mingguan.

### 6. Multi-Server Scheduler

Setiap agen punya **prioritas utama** dan urutan **bantuan lintas tingkat**.

| Agen utama | Jika antreannya kosong, membantu |
| --- | --- |
| HIGH | MEDIUM, lalu LOW |
| MEDIUM | HIGH, lalu LOW |
| LOW | HIGH, lalu MEDIUM |

Alur `select_next` (hanya mengusulkan, tidak mengubah antrean):

1. Berhenti jika layanan tutup atau slot habis.
2. Ambil agen yang tersedia, urut menurut kode.
3. Putaran pertama: tiap agen mengambil tiket dari tingkatnya sendiri.
4. Putaran kedua: agen yang belum mendapat tiket membantu tingkat lain.
5. Usulan diurutkan menurut prioritas dan waktu masuk, lalu dipotong sesuai `max_concurrency`.

`claim` mengunci usulan: memeriksa jam layanan, ketersediaan agen, batas konkurensi, penugasan ganda, dan versi tiket. Jika lolos, tiket keluar dari antrean, berstatus `AI_PROCESSING`, dan agen menjadi `BUSY`.

`finish_ai` menutup penugasan dengan hasil `AI`, `TEMPLATE`, atau `ESCALATE`, lalu membebaskan agen.

### 7. Penugasan Petugas

Untuk tiket `ESCALATED`, petugas dipilih dari yang aktif dan program studinya sesuai, dengan urutan:

1. Beban tugas terbuka paling sedikit.
2. Yang belum pernah ditugaskan.
3. Yang paling lama tidak mendapat tugas.
4. ID terkecil.

Jika tidak ada yang cocok, tiket tetap menunggu. Alurnya: `assign_officer` → `accept_assignment` → `complete_assignment`. Tersedia juga `transfer_officer` dan `deactivate_officer`, yang menutup penugasan lama dan mengalihkannya otomatis.

### 8. Moving Average

Setiap layanan punya **circular buffer** berisi 10 durasi terakhir beserta jumlah berjalannya. Sampel baru menggantikan yang tertua, sehingga rata-rata dihitung dalam O(1). `Decimal` dipakai agar tidak ada galat pembulatan yang menumpuk.

Jika belum ada sampel, dipakai SPM (standar durasi layanan). Proses AI yang gagal tidak dicatat jika ditandai `is_failure=True`.

### 9. Estimasi Waktu Tunggu

Bukan sekadar "jumlah antrean × rata-rata". `WaitTimeEstimator` menjalankan **simulasi peristiwa** pada salinan antrean:

1. Catat kapan setiap agen sibuk akan selesai.
2. Jadwalkan peristiwa promosi aging dan jam buka.
3. Lompat dari satu peristiwa ke peristiwa berikutnya, sambil membagikan tiket dengan aturan yang sama seperti scheduler.
4. Waktu saat tiket mendapat agen dikurangi waktu sekarang adalah estimasinya, dibulatkan ke atas dalam menit.

Hasil `None` berarti tidak dapat diperkirakan, misalnya kapasitas tidak diketahui atau durasi layanan tidak ada.

### 10. Simulasi dan Visualisasi

`compare_fifo_and_priority` menjalankan data tiket yang sama pada dua mode, lalu melaporkan waktu tunggu rata-rata, maksimum, per prioritas, throughput, dan utilisasi agen. `visualization.py` mengubah heap dan antrean menjadi JSON (node, sisi pohon, posisi sebelum dan sesudah) untuk ditampilkan di antarmuka.

## Cara Menjalankan

Jalankan dari **akar repositori**, bukan dari dalam folder `algorithms/`. Disarankan Python 3.11 ke atas.

```python
from algorithms.simulation import compare_fifo_and_priority, create_default_scenario_tickets

hasil = compare_fifo_and_priority(create_default_scenario_tickets(), max_concurrency=1)
print(hasil.fifo.service_order)
print(hasil.priority_queue.service_order)
```

Contoh memakai antrean secara langsung:

```python
from datetime import datetime
from algorithms.models import Ticket, WIB
from algorithms.priority_queue import PriorityQueue
from algorithms.multi_server_scheduler import MultiServerScheduler
from algorithms.simulation import create_default_calendar

now = datetime(2026, 12, 21, 9, 0, tzinfo=WIB)
tiket = Ticket(
    ticket_id=1, ticket_number="A001", user_id="mhs-1", category_id=1, service_id=11,
    description="Perbaikan KRS", initial_priority="HIGH", current_priority="HIGH",
    status="WAITING", created_at=now, queue_entered_at=now, aging_started_at=now,
)

antrean = PriorityQueue()
antrean.insert(tiket)

penjadwal = MultiServerScheduler(create_default_calendar())
for tiket_diproses, penugasan in penjadwal.dispatch_available(antrean, now):
    print(tiket_diproses.ticket_number, "->", penugasan.agent_code)  # A001 -> T-1
```

Benchmark:

```bash
python -m algorithms.benchmark --quick
python -m algorithms.benchmark --format json --memory
```

## Kompleksitas

| Operasi | Waktu |
| --- | --- |
| Linked Queue `enqueue` / `dequeue` | O(1) |
| Heap `insert` / `extract_min` / `remove` | O(log n) |
| Heap `heapify` | O(n) |
| Cari tiket berdasarkan ID | O(1) |
| `update_priority` | O(log n) |
| `to_ordered_list` | O(n log n) |
| Aging `refresh` (k promosi) | O(n + k log n) |
| Moving average catat / baca | O(1) |
| Pilih petugas (h petugas) | O(h) |
| Estimasi seluruh antrean (a agen) | O((n + a)(a + log(n + a + 1))) |

## Hasil Simulasi

Skenario bawaan: 8 tiket datang berselang 1 menit.

Dengan `max_concurrency=1` (satu tiket diproses pada satu waktu):

| Waktu tunggu (menit) | FIFO | Priority Queue |
| --- | ---: | ---: |
| Rata-rata | 28,6 | 24,9 |
| Rata-rata HIGH | 40,5 | 10,0 |
| Rata-rata MEDIUM | 30,0 | 23,5 |
| Rata-rata LOW | 22,0 | 33,0 |
| Maksimum | 50,0 | 50,0 |

Tiket mendesak jauh lebih cepat dilayani, dengan konsekuensi tiket `LOW` menunggu lebih lama. Tanpa batas konkurensi (7 agen), rata-rata keduanya sama (0,375 menit) karena antrean hampir tidak terbentuk.

## Batasan yang Perlu Diketahui

- **Estimasi memakai menit kalender, bukan menit kerja.** Tiket yang diestimasi Jumat 17.00 menghasilkan 3.780 menit (menunggu sampai Senin 08.00). Antarmuka sebaiknya menampilkannya sebagai perkiraan waktu dilayani.
- **Data disimpan di memori.** Persistensi dan penguncian antarproses adalah tanggung jawab backend.
- **Konkurensi di integrasi web.** `integration/queue_bridge.py` memakai nilai cadangan 1 jika `ai_max_concurrency` tidak diatur, walaupun tersedia 7 agen.
- **Agen mendahulukan tingkatnya sendiri.** Agen `LOW` tetap mengambil tiket `LOW` walau masih ada tiket `HIGH` yang belum tertampung oleh agen `HIGH`.

\# QDEMIC - UI/UX Design



\## Deskripsi

QDEMIC merupakan rancangan antarmuka

website layanan akademik.



\## Design Tool

Figma



\## Figma Prototype

https://www.figma.com/design/WWwQ80DCmtN50tyYpiYCr5/QDEMIC---UI-UX-Design?node-id=9-68\&t=stNFbZuYYRYLIYGo-1(LINK\_FIGMA)





