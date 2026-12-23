
import json
import os

folder_list = ["knowledge_base", "service_templates"]

print("=== PENGUJIAN VALIDITAS JSON ===\n")

total_file = 0
total_berhasil = 0
total_gagal = 0

for folder in folder_list:
    print(f"\n--- Folder: {folder} ---")

    if not os.path.exists(folder):
        print(f"[ERROR] Folder {folder} tidak ditemukan")
        continue

    for nama_file in os.listdir(folder):
        if nama_file.endswith(".json"):
            total_file += 1
            lokasi = os.path.join(folder, nama_file)

            try:
                with open(lokasi, "r", encoding="utf-8") as file:
                    json.load(file)

                print(f"[BERHASIL] {nama_file} - JSON valid")
                total_berhasil += 1

            except json.JSONDecodeError as error:
                print(f"[GAGAL] {nama_file} - Format JSON salah")
                print(f"         Baris: {error.lineno}, Kolom: {error.colno}")
                total_gagal += 1

            except Exception as error:
                print(f"[ERROR] {nama_file} - {error}")
                total_gagal += 1

print("\n=== RINGKASAN PENGUJIAN ===")
print(f"Total file: {total_file}")
print(f"Berhasil: {total_berhasil}")
print(f"Gagal: {total_gagal}")
