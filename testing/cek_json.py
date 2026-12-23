
import json
import os

folder = "knowledge_base"

print("=== PENGUJIAN VALIDITAS JSON ===\n")

for nama_file in os.listdir(folder):
    if nama_file.endswith(".json"):
        lokasi = os.path.join(folder, nama_file)

        try:
            with open(lokasi, "r", encoding="utf-8") as file:
                json.load(file)

            print(f"[BERHASIL] {nama_file} - JSON valid")

        except json.JSONDecodeError as error:
            print(f"[GAGAL] {nama_file} - Format JSON salah")
            print(f"         Baris: {error.lineno}, Kolom: {error.colno}")

        except Exception as error:
            print(f"[ERROR] {nama_file} - {error}")
