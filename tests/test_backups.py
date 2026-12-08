import json
import re
import shutil
import sqlite3
import tempfile
import unittest
import zipfile
from datetime import datetime
from pathlib import Path

import database.db as database


TEST_ROOT = Path(tempfile.mkdtemp(prefix="applylog-backup-tests-"))
TEST_DATA_DIR = TEST_ROOT / "data"
TEST_DATA_DIR.mkdir()
database.DATA_DIR = TEST_DATA_DIR
database.DB_PATH = TEST_DATA_DIR / "applylog.db"


class ClosingConnection(sqlite3.Connection):
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


def get_test_connection():
    TEST_DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(
        database.DB_PATH,
        factory=ClosingConnection
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


database.get_connection = get_test_connection

from app import app
from services import backup_manager


backup_manager.DATA_DIR = TEST_DATA_DIR
backup_manager.DB_PATH = database.DB_PATH
backup_manager.BACKUP_DIR = TEST_DATA_DIR / "backups"
backup_manager.RESUMES_DIR = TEST_DATA_DIR / "resumes"
app.config["TESTING"] = True


def tearDownModule():
    shutil.rmtree(TEST_ROOT)


class BackupRoutesTests(unittest.TestCase):
    def setUp(self):
        for directory in (
            backup_manager.BACKUP_DIR,
            backup_manager.RESUMES_DIR
        ):
            if directory.exists():
                shutil.rmtree(directory)

        database.initialize_database()

        with database.get_connection() as connection:
            connection.execute("DELETE FROM applications")
            cursor = connection.execute(
                """
                INSERT INTO applications (
                    company,
                    position,
                    applied_date
                )
                VALUES (?, ?, ?)
                """,
                ("Example Co", "Engineer", datetime.now().date().isoformat())
            )
            self.application_id = cursor.lastrowid
            connection.execute(
                """
                INSERT INTO resumes (
                    application_id,
                    filename,
                    stored_path,
                    file_type
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    self.application_id,
                    "resume.pdf",
                    "1/resume.pdf",
                    "PDF"
                )
            )

        self.resume_path = (
            backup_manager.RESUMES_DIR
            / str(self.application_id)
            / "resume.pdf"
        )
        self.resume_path.parent.mkdir(parents=True)
        self.resume_path.write_bytes(b"original resume")
        self.client = app.test_client()

    def test_empty_state_create_backup_and_summary(self):
        response = self.client.get("/backups/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"No backups yet", response.data)

        response = self.client.post("/backups/create")
        self.assertEqual(response.status_code, 302)

        backups = list(backup_manager.BACKUP_DIR.glob("*.zip"))
        self.assertEqual(len(backups), 1)

        with zipfile.ZipFile(backups[0]) as archive:
            names = set(archive.namelist())
            self.assertIn("applylog.db", names)
            self.assertIn("backup_info.json", names)
            self.assertIn(
                f"resumes/{self.application_id}/resume.pdf",
                names
            )
            metadata = json.loads(archive.read("backup_info.json"))

        page = self.client.get("/backups/").get_data(as_text=True)
        self.assertIn(backups[0].name, page)
        self.assertIn(metadata["created_at"][:10], page)
        self.assertRegex(page, r"\d+(?:\.\d+)? (?:B|KB|MB|GB)")
        self.assertIn("Creating backup...", page)
        self.assertIn("window.confirm", page)

    def test_invalid_filenames_and_selected_only_delete(self):
        self.client.post("/backups/create")
        self.client.post("/backups/create")
        backups = list(backup_manager.BACKUP_DIR.glob("*.zip"))
        self.assertEqual(len(backups), 2)

        for path in (
            "/backups/delete/not-a-zip.txt",
            "/backups/delete/%2E%2E%2Foutside.zip",
            "/backups/delete/%2E%2E%5Coutside.zip",
            "/backups/restore/not-a-zip.txt",
            "/backups/restore/%2E%2E%2Foutside.zip"
        ):
            with self.subTest(path=path):
                response = self.client.post(path)
                self.assertEqual(response.status_code, 404)

        selected = backups[0]
        remaining = backups[1]
        response = self.client.post(
            f"/backups/delete/{selected.name}",
            follow_redirects=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Backup deleted", response.data)
        self.assertFalse(selected.exists())
        self.assertTrue(remaining.is_file())

    def test_restore_restores_data_and_keeps_safety_backup(self):
        response = self.client.post("/backups/create")
        self.assertEqual(response.status_code, 302)
        source_backup = next(backup_manager.BACKUP_DIR.glob("*.zip"))

        with database.get_connection() as connection:
            connection.execute(
                "UPDATE applications SET company = ? WHERE id = ?",
                ("Changed Co", self.application_id)
            )
        self.resume_path.write_bytes(b"changed resume")

        response = self.client.post(
            f"/backups/restore/{source_backup.name}",
            follow_redirects=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Restore completed", response.data)
        self.assertIn(b"safety backup was created", response.data.lower())

        with database.get_connection() as connection:
            company = connection.execute(
                "SELECT company FROM applications WHERE id = ?",
                (self.application_id,)
            ).fetchone()["company"]

        self.assertEqual(company, "Example Co")
        self.assertEqual(self.resume_path.read_bytes(), b"original resume")

        safety_message = re.search(
            rb"safety backup was created: ([^.<]+\.zip)",
            response.data,
            re.IGNORECASE
        )
        self.assertIsNotNone(safety_message)
        safety_backup = (
            backup_manager.BACKUP_DIR
            / safety_message.group(1).decode("utf-8")
        )
        self.assertTrue(safety_backup.is_file())

        with zipfile.ZipFile(safety_backup) as archive:
            self.assertEqual(
                archive.read(
                    f"resumes/{self.application_id}/resume.pdf"
                ),
                b"changed resume"
            )
            restored_db = TEST_ROOT / "safety-check.db"
            restored_db.write_bytes(archive.read("applylog.db"))

        with sqlite3.connect(restored_db) as connection:
            safety_company = connection.execute(
                "SELECT company FROM applications WHERE id = ?",
                (self.application_id,)
            ).fetchone()[0]

        self.assertEqual(safety_company, "Changed Co")
        self.assertEqual(
            len(list(backup_manager.BACKUP_DIR.glob("*.zip"))),
            2
        )

    def test_bad_archive_and_get_requests_do_not_restore_or_delete(self):
        self.client.post("/backups/create")
        backup = next(backup_manager.BACKUP_DIR.glob("*.zip"))
        bad_archive = backup_manager.BACKUP_DIR / "invalid.zip"
        bad_archive.write_bytes(b"not a zip file")

        response = self.client.post(
            "/backups/restore/invalid.zip",
            follow_redirects=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Restore failed", response.data)

        with database.get_connection() as connection:
            company = connection.execute(
                "SELECT company FROM applications WHERE id = ?",
                (self.application_id,)
            ).fetchone()["company"]
        self.assertEqual(company, "Example Co")

        self.assertEqual(
            self.client.get("/backups/create").status_code,
            405
        )
        self.assertEqual(
            self.client.get(f"/backups/restore/{backup.name}").status_code,
            405
        )
        self.assertEqual(
            self.client.get(f"/backups/delete/{backup.name}").status_code,
            405
        )

    def test_sidebar_navigation_and_dark_styles(self):
        for path in (
            "/",
            "/applications/",
            "/applications/add",
            f"/applications/{self.application_id}"
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertIn(b'href="/backups/"', response.data)

        response = self.client.get("/static/css/style.css")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b".backup-panel", response.data)
        self.assertIn(b"--surface", response.data)
        response.close()
