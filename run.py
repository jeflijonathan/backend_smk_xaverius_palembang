import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from config.database.db import engine, Base
from sqlalchemy import text
from main import router_instance

def ensure_columns_exist():
    try:
        with engine.connect() as conn:
            # Pastikan kolom nik ada di students
            res_nik = conn.execute(text(
                "SELECT COUNT(*) FROM information_schema.columns "
                "WHERE table_name = 'students' AND column_name = 'nik'"
            )).fetchone()
            if res_nik and res_nik[0] == 0:
                print("Adding missing column 'nik' to 'students' table...")
                conn.execute(text("ALTER TABLE students ADD COLUMN nik VARCHAR(50) NULL AFTER nisn;"))
                conn.commit()
                print("Column 'nik' successfully added to 'students' table.")

            # Pastikan kolom lesson_duration ada di school_informations
            res_ld = conn.execute(text(
                "SELECT COUNT(*) FROM information_schema.columns "
                "WHERE table_name = 'school_informations' AND column_name = 'lesson_duration'"
            )).fetchone()
            if res_ld and res_ld[0] == 0:
                print("Adding missing column 'lesson_duration' to 'school_informations' table...")
                conn.execute(text("ALTER TABLE school_informations ADD COLUMN lesson_duration INT NOT NULL DEFAULT 45;"))
                conn.commit()
                print("Column 'lesson_duration' successfully added.")
    except Exception as e:
        print(f"Warning during column synchronization: {e}")

if __name__ == "__main__":
    print("Checking and synchronizing database tables...")
    Base.metadata.create_all(bind=engine)
    ensure_columns_exist()
    print("Database synchronization completed!")
    router_instance.listen()
