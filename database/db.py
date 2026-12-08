
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "applylog.db"


def get_connection():
    DATA_DIR.mkdir(exist_ok=True)

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


def initialize_database():
    with get_connection() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company TEXT NOT NULL,
                position TEXT NOT NULL,
                job_url TEXT,
                location TEXT,
                applied_date TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Applied',
                job_type TEXT,
                notes TEXT,
                salary TEXT,
                contact_person TEXT,
                contact_email TEXT,
                source TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Migrate existing databases safely.
        existing_columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(applications)"
            ).fetchall()
        }

        new_columns = {
            "salary": "TEXT",
            "contact_person": "TEXT",
            "contact_email": "TEXT",
            "source": "TEXT"
        }

        for column, data_type in new_columns.items():
            if column not in existing_columns:
                conn.execute(
                    f"ALTER TABLE applications ADD COLUMN {column} {data_type}"
                )

        
        conn.execute("""
            CREATE TABLE IF NOT EXISTS resumes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                application_id INTEGER NOT NULL,
                pdf_path TEXT,
                tex_path TEXT,
                filename TEXT,
                stored_path TEXT,
                file_type TEXT,
                version INTEGER DEFAULT 1,
                uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (application_id)
                    REFERENCES applications(id)
                    ON DELETE CASCADE
            )
        """)

        # Migrate existing resume tables.
        resume_columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(resumes)"
            ).fetchall()
        }

        resume_new_columns = {
            "filename": "TEXT",
            "stored_path": "TEXT",
            "file_type": "TEXT",
            "version": "INTEGER DEFAULT 1"
        }

        for column, data_type in resume_new_columns.items():
            if column not in resume_columns:
                conn.execute(
                    f"ALTER TABLE resumes ADD COLUMN {column} {data_type}"
                )


        
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                application_id INTEGER NOT NULL,
                reminder_date TEXT NOT NULL,
                reminder_time TEXT NOT NULL DEFAULT '09:00',
                reminder_type TEXT DEFAULT 'Follow-up',
                completed INTEGER DEFAULT 0,
                notified INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (application_id)
                    REFERENCES applications(id)
                    ON DELETE CASCADE
            )
        """)

        # Migrate existing reminder tables.
        reminder_columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(reminders)"
            ).fetchall()
        }

        reminder_new_columns = {
            "reminder_time": "TEXT NOT NULL DEFAULT '09:00'",
            "created_at": "TEXT"
        }

        for column, data_type in reminder_new_columns.items():
            if column not in reminder_columns:
                conn.execute(
                    f"ALTER TABLE reminders ADD COLUMN {column} {data_type}"
                )


        conn.commit()
