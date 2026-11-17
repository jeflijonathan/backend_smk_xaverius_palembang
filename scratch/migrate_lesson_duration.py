"""
Script migrasi: Menambahkan kolom lesson_duration ke tabel school_informations.
Jalankan: python scratch/migrate_lesson_duration.py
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
            "WHERE table_name = 'school_informations' AND column_name = 'lesson_duration'"
        ))
        row = result.fetchone()
        if row and row[0] > 0:
            print("[migrate_lesson_duration] Kolom 'lesson_duration' sudah ada. Tidak perlu migrasi.")
            return

        # Tambahkan kolom lesson_duration
        conn.execute(text(
            "ALTER TABLE school_informations ADD COLUMN lesson_duration INT NOT NULL DEFAULT 45"
        ))
        conn.commit()
        print("[migrate_lesson_duration] Kolom 'lesson_duration' berhasil ditambahkan dengan default 45 menit.")

        # Update semua record yang belum punya nilai
        conn.execute(text(
            "UPDATE school_informations SET lesson_duration = 45 WHERE lesson_duration IS NULL"
        ))
        conn.commit()
        print("[migrate_lesson_duration] Semua record diperbarui ke default 45 menit.")

if __name__ == "__main__":
    migrate()

