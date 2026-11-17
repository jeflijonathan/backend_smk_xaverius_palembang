"""
Script migrasi: Menambahkan kolom nik ke tabel students jika belum ada.
Jalankan: python scratch/migrate_student_nik.py
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.database.db import engine
from sqlalchemy import text

def migrate():
    with engine.connect() as conn:
        # Cek apakah kolom sudah ada
        result = conn.execute(text(
            "SELECT COUNT(*) as cnt FROM information_schema.columns "
            "WHERE table_name = 'students' AND column_name = 'nik'"
        ))
        row = result.fetchone()
        if row and row[0] > 0:
            print("[migrate_student_nik] Kolom 'nik' sudah ada di tabel students. Tidak perlu migrasi.")
            return

        # Tambahkan kolom nik
        print("[migrate_student_nik] Menambahkan kolom 'nik' ke tabel students...")
        conn.execute(text(
            "ALTER TABLE students ADD COLUMN nik VARCHAR(50) NULL AFTER nisn;"
        ))
        conn.commit()
        print("[migrate_student_nik] Kolom 'nik' berhasil ditambahkan ke tabel students.")

if __name__ == "__main__":
    migrate()

