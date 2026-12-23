
import json
import os

FOLDER_KB = "knowledge_base"
FOLDER_TEMPLATE = "service_templates"


# Membaca file JSON
def baca_json(folder, nama_file):
    lokasi = os.path.join(folder, nama_file)

    with open(lokasi, "r", encoding="utf-8") as file:
        return json.load(file)


# Memeriksa ID duplikat
def cek_duplikat(data, kolom):
    daftar = [item.get(kolom) for item in data]
    daftar = [nilai for nilai in daftar if nilai is not None]

    return len(daftar) != len(set(daftar))


# Memeriksa hubungan template dengan katalog layanan
def cek_relasi_template(data, id_layanan, kolom_id):
    kesalahan = []

    for item in data:
        id_item = item.get(kolom_id)
        id_lay = item.get("id_layanan")

        if not id_item or not id_lay:
            kesalahan.append(
                f"{id_item}: ID atau ID layanan kosong"
            )
        elif id_lay not in id_layanan:
            kesalahan.append(
                f"{id_item}: Layanan {id_lay} tidak ditemukan"
            )

    return kesalahan


# Memeriksa kelengkapan template untuk setiap layanan
def cek_kelengkapan(data, layanan, nama_file, kolom_id):
    kesalahan = []

    daftar_relasi = [
        item.get("id_layanan") for item in data
    ]

    for id_lay in layanan:
        jumlah = daftar_relasi.count(id_lay)

        if jumlah == 0:
            kesalahan.append(
                f"{nama_file}: Layanan {id_lay} belum memiliki template"
            )
        elif jumlah > 1:
            kesalahan.append(
                f"{nama_file}: Layanan {id_lay} memiliki {jumlah} template"
            )

    return kesalahan


print("=== PENGUJIAN KECOCOKAN DATA ANTARFILE ===\n")


# 1. Membaca seluruh data
try:
    mahasiswa = baca_json(FOLDER_KB, "layanan_mahasiswa.json")
    dosen = baca_json(FOLDER_KB, "layanan_dosen.json")
    template = baca_json(FOLDER_KB, "template_permasalahan.json")
    dataset = baca_json(FOLDER_KB, "dataset_permasalahan_akademik.json")
    prosedur = baca_json(FOLDER_KB, "prosedur_penyelesaian.json")
    informasi_akademik = baca_json(
        FOLDER_KB, "informasi_akademik.json"
    )

    formulir = baca_json(FOLDER_TEMPLATE, "template_formulir.json")
    jawaban = baca_json(FOLDER_TEMPLATE, "template_jawaban.json")
    persyaratan = baca_json(FOLDER_TEMPLATE, "persyaratan_layanan.json")
    dokumen = baca_json(
        FOLDER_TEMPLATE, "template_dokumen_layanan.json"
    )

except Exception as error:
    print("[ERROR] Gagal membaca file:", error)
    exit()


# Menggabungkan katalog layanan
layanan = mahasiswa + dosen

id_layanan = {
    item.get("id")
    for item in layanan
    if item.get("id") is not None
}


# 2. Pemeriksaan ID duplikat
print("1. PEMERIKSAAN ID DUPLIKAT")

pemeriksaan_duplikat = [
    ("ID layanan", layanan, "id"),
    ("ID permasalahan", template, "id_permasalahan"),
    ("ID dataset", dataset, "id"),
    ("ID formulir", formulir, "id"),
    ("ID template jawaban", jawaban, "id"),
    ("ID persyaratan", persyaratan, "id"),
    ("ID prosedur", prosedur, "id"),
    ("ID informasi akademik", informasi_akademik, "id"),
    ("ID dokumen layanan", dokumen, "id")
]

for nama, data, kolom in pemeriksaan_duplikat:
    if cek_duplikat(data, kolom):
        print(f"[GAGAL] Terdapat {nama} duplikat")
    else:
        print(f"[BERHASIL] Tidak ada {nama} duplikat")


# 3. Pemeriksaan template permasalahan
print("\n2. PEMERIKSAAN TEMPLATE DENGAN KATALOG LAYANAN")

kesalahan_template = cek_relasi_template(
    template, id_layanan, "id_permasalahan"
)

if kesalahan_template:
    print("[GAGAL] Ditemukan ketidaksesuaian:")
    for kesalahan in kesalahan_template:
        print("-", kesalahan)
else:
    print("[BERHASIL] Semua template terhubung dengan layanan yang tersedia")


# 4. Pemeriksaan dataset
print("\n3. PEMERIKSAAN DATASET DENGAN TEMPLATE")

kesalahan_dataset = []

template_dict = {
    item.get("id_permasalahan"): item
    for item in template
    if item.get("id_permasalahan") is not None
}

for item in dataset:
    id_dataset = item.get("id")
    id_perm = item.get("id_permasalahan")
    id_lay = item.get("id_layanan")

    if not id_dataset or not id_perm or not id_lay:
        kesalahan_dataset.append(
            f"{id_dataset}: Ada ID yang kosong"
        )
        continue

    if id_perm not in template_dict:
        kesalahan_dataset.append(
            f"{id_dataset}: Template {id_perm} tidak ditemukan"
        )
        continue

    if id_lay not in id_layanan:
        kesalahan_dataset.append(
            f"{id_dataset}: Layanan {id_lay} tidak ditemukan"
        )
        continue

    layanan_template = template_dict[id_perm].get("id_layanan")

    if id_lay != layanan_template:
        kesalahan_dataset.append(
            f"{id_dataset}: Layanan dataset tidak sesuai dengan template"
        )

if kesalahan_dataset:
    print("[GAGAL] Ditemukan ketidaksesuaian:")
    for kesalahan in kesalahan_dataset:
        print("-", kesalahan)
else:
    print("[BERHASIL] Semua dataset terhubung dengan template dan layanan yang sesuai")


# 5. Pemeriksaan template formulir
print("\n4. PEMERIKSAAN TEMPLATE FORMULIR")

kesalahan_formulir = cek_relasi_template(
    formulir, id_layanan, "id"
)

kesalahan_formulir += cek_kelengkapan(
    formulir, id_layanan, "template_formulir.json", "id"
)

for item in formulir:
    for field in item.get("field", []):
        if not field.get("nama") or not field.get("tipe"):
            kesalahan_formulir.append(
                f"{item.get('id')}: Ada field tanpa nama atau tipe"
            )

        if "wajib" not in field:
            kesalahan_formulir.append(
                f"{item.get('id')}: Field {field.get('nama')} belum memiliki status wajib"
            )

        if not isinstance(field.get("validasi"), dict):
            kesalahan_formulir.append(
                f"{item.get('id')}: Field {field.get('nama')} belum memiliki validasi"
            )

if kesalahan_formulir:
    print("[GAGAL] Ditemukan ketidaksesuaian:")
    for kesalahan in kesalahan_formulir:
        print("-", kesalahan)
else:
    print("[BERHASIL] Semua formulir terhubung dengan 16 layanan dan memiliki validasi field")


# 6. Pemeriksaan template jawaban
print("\n5. PEMERIKSAAN TEMPLATE JAWABAN")

kesalahan_jawaban = cek_relasi_template(
    jawaban, id_layanan, "id"
)

kesalahan_jawaban += cek_kelengkapan(
    jawaban, id_layanan, "template_jawaban.json", "id"
)

if kesalahan_jawaban:
    print("[GAGAL] Ditemukan ketidaksesuaian:")
    for kesalahan in kesalahan_jawaban:
        print("-", kesalahan)
else:
    print("[BERHASIL] Semua template jawaban terhubung dengan 16 layanan")


# 7. Pemeriksaan persyaratan layanan
print("\n6. PEMERIKSAAN PERSYARATAN LAYANAN")

kesalahan_persyaratan = cek_relasi_template(
    persyaratan, id_layanan, "id"
)

kesalahan_persyaratan += cek_kelengkapan(
    persyaratan, id_layanan, "persyaratan_layanan.json", "id"
)

if kesalahan_persyaratan:
    print("[GAGAL] Ditemukan ketidaksesuaian:")
    for kesalahan in kesalahan_persyaratan:
        print("-", kesalahan)
else:
    print("[BERHASIL] Semua persyaratan terhubung dengan 16 layanan")


# 8. Pemeriksaan prosedur penyelesaian
print("\n7. PEMERIKSAAN PROSEDUR PENYELESAIAN")

kesalahan_prosedur = cek_relasi_template(
    prosedur, id_layanan, "id"
)

kesalahan_prosedur += cek_kelengkapan(
    prosedur, id_layanan, "prosedur_penyelesaian.json", "id"
)

for item in prosedur:
    if not item.get("langkah_penyelesaian"):
        kesalahan_prosedur.append(
            f"{item.get('id')}: Langkah penyelesaian kosong"
        )

if kesalahan_prosedur:
    print("[GAGAL] Ditemukan ketidaksesuaian:")
    for kesalahan in kesalahan_prosedur:
        print("-", kesalahan)
else:
    print("[BERHASIL] Semua prosedur terhubung dengan 16 layanan")


# 9. Pemeriksaan informasi akademik
print("\n8. PEMERIKSAAN INFORMASI AKADEMIK")

kesalahan_informasi = []

for item in informasi_akademik:
    if not item.get("id"):
        kesalahan_informasi.append("Ada ID informasi yang kosong")

    if not item.get("topik"):
        kesalahan_informasi.append(
            f"{item.get('id')}: Topik kosong"
        )

    if not item.get("informasi"):
        kesalahan_informasi.append(
            f"{item.get('id')}: Isi informasi kosong"
        )

    if not item.get("sumber_informasi"):
        kesalahan_informasi.append(
            f"{item.get('id')}: Sumber informasi kosong"
        )

if kesalahan_informasi:
    print("[GAGAL] Ditemukan ketidaksesuaian:")
    for kesalahan in kesalahan_informasi:
        print("-", kesalahan)
else:
    print("[BERHASIL] Semua informasi akademik memiliki ID, topik, isi, dan sumber informasi")


# 10. Pemeriksaan template dokumen layanan
print("\n9. PEMERIKSAAN TEMPLATE DOKUMEN LAYANAN")

kesalahan_dokumen = cek_relasi_template(
    dokumen, id_layanan, "id"
)

for item in dokumen:
    if not item.get("nama_dokumen"):
        kesalahan_dokumen.append(
            f"{item.get('id')}: Nama dokumen kosong"
        )

    if not item.get("isi_template"):
        kesalahan_dokumen.append(
            f"{item.get('id')}: Isi template kosong"
        )

    if item.get("perlu_verifikasi_petugas") is not True:
        kesalahan_dokumen.append(
            f"{item.get('id')}: Dokumen harus memerlukan verifikasi petugas"
        )

if kesalahan_dokumen:
    print("[GAGAL] Ditemukan ketidaksesuaian:")
    for kesalahan in kesalahan_dokumen:
        print("-", kesalahan)
else:
    print("[BERHASIL] Semua dokumen memiliki layanan, isi, dan verifikasi petugas")


# 11. Ringkasan
print("\n=== RINGKASAN PENGUJIAN ===")
print("Jumlah layanan:", len(layanan))
print("Jumlah template permasalahan:", len(template))
print("Jumlah dataset:", len(dataset))
print("Jumlah formulir:", len(formulir))
print("Jumlah template jawaban:", len(jawaban))
print("Jumlah persyaratan layanan:", len(persyaratan))
print("Jumlah prosedur penyelesaian:", len(prosedur))
print("Jumlah informasi akademik:", len(informasi_akademik))
print("Jumlah template dokumen:", len(dokumen))

print("\n=== PENGUJIAN SELESAI ===")
