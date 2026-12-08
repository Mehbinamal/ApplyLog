import json
import re
import shutil
import sqlite3
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta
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


class ApplyLogTestCase(unittest.TestCase):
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


class BackupRoutesTests(ApplyLogTestCase):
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
        self.assertIn(b".dashboard-quick-actions", response.data)
        self.assertIn(b".dashboard-reminder-grid", response.data)
        self.assertIn(b"--surface", response.data)
        response.close()


class DashboardApplicationsTests(ApplyLogTestCase):
    def test_dashboard_statistics_reminders_and_empty_state(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        empty_page = response.get_data(as_text=True)
        self.assertIn("Total applications", empty_page)
        self.assertIn("No upcoming reminders", empty_page)
        self.assertIn("You’re all caught up.", empty_page)

        today = datetime.now().date()
        this_month_date = today.replace(day=1).isoformat()
        previous_month_date = (
            today.replace(day=1) - timedelta(days=1)
        ).isoformat()
        current_minute = datetime.now().replace(second=0, microsecond=0)
        overdue_today = current_minute - timedelta(minutes=2)
        upcoming_today = current_minute + timedelta(minutes=2)

        with database.get_connection() as connection:
            connection.execute(
                """
                INSERT INTO applications (
                    company, position, applied_date, status, job_type
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    "Interview Co",
                    "QA Engineer",
                    this_month_date,
                    "Interview",
                    "Full-time"
                )
            )
            connection.execute(
                """
                INSERT INTO applications (
                    company, position, applied_date, status, job_type
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    "Offer Co",
                    "Product Designer",
                    previous_month_date,
                    "Offer",
                    "Contract"
                )
            )

            overdue_date = (today - timedelta(days=1)).isoformat()
            upcoming_date = (today + timedelta(days=1)).isoformat()
            connection.executemany(
                """
                INSERT INTO reminders (
                    application_id,
                    reminder_date,
                    reminder_time,
                    reminder_type,
                    completed
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (
                        self.application_id,
                        overdue_date,
                        "09:00",
                        "Follow-up",
                        0
                    ),
                    (
                        self.application_id,
                        upcoming_date,
                        "09:00",
                        "Deadline",
                        0
                    ),
                    (
                        self.application_id,
                        overdue_today.date().isoformat(),
                        overdue_today.strftime("%H:%M"),
                        "Meeting",
                        0
                    ),
                    (
                        self.application_id,
                        upcoming_today.date().isoformat(),
                        upcoming_today.strftime("%H:%M"),
                        "Interview",
                        0
                    ),
                    (
                        self.application_id,
                        overdue_date,
                        "09:00",
                        "Assessment",
                        1
                    )
                ]
            )

        response = self.client.get("/")
        page = response.get_data(as_text=True)
        self.assertRegex(page, r"Total applications</p>\s*<h2>3</h2>")
        self.assertRegex(page, r"Submitted this month</p>\s*<h2>2</h2>")
        self.assertRegex(page, r"Interviews</p>\s*<h2>1</h2>")
        self.assertRegex(page, r"Offers</p>\s*<h2>1</h2>")
        self.assertRegex(page, r"Upcoming reminders</p>\s*<h2>2</h2>")
        self.assertRegex(page, r"Overdue reminders</p>\s*<h2>2</h2>")
        self.assertIn("Applications by status", page)
        self.assertIn("Interview Co", page)
        self.assertIn("Deadline · Example Co", page)
        self.assertIn("Follow-up · Example Co", page)
        self.assertIn("Interview · Example Co", page)
        self.assertIn("Meeting · Example Co", page)
        self.assertNotIn("Assessment · Example Co", page)

        self.assertIn("<strong>Add reminder</strong>", page)
        self.assertIn('href="/applications/add"', page)
        self.assertIn('href="/backups/"', page)

    def test_dashboard_and_applications_show_empty_states(self):
        with database.get_connection() as connection:
            connection.execute("DELETE FROM applications")

        dashboard = self.client.get("/").get_data(as_text=True)
        applications = self.client.get(
            "/applications/"
        ).get_data(as_text=True)

        self.assertRegex(dashboard, r"Total applications</p>\s*<h2>0</h2>")
        self.assertIn("Applications by status will appear here.", dashboard)
        self.assertIn("No applications yet", dashboard)
        self.assertIn("No applications yet", applications)
        self.assertIn("0 matching applications", applications)

    def test_search_and_filters_work_independently_and_together(self):
        today = datetime.now().date()
        with database.get_connection() as connection:
            connection.executemany(
                """
                INSERT INTO applications (
                    company, position, applied_date, status, job_type
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (
                        "Alpha Systems",
                        "Data Engineer",
                        (today - timedelta(days=3)).isoformat(),
                        "Applied",
                        "Full-time"
                    ),
                    (
                        "Beta Labs",
                        "Product Engineer",
                        (today - timedelta(days=2)).isoformat(),
                        "Interview",
                        "Contract"
                    ),
                    (
                        "Alpha Retail",
                        "Designer",
                        (today - timedelta(days=1)).isoformat(),
                        "Applied",
                        "Contract"
                    ),
                    (
                        "100% Company",
                        "Platform Engineer",
                        today.isoformat(),
                        "Saved",
                        "Freelance"
                    )
                ]
            )

        cases = [
            (
                "/applications/?search=Alpha",
                "2 matching applications",
                "Alpha Systems",
                "Example Co"
            ),
            (
                "/applications/?search=Product",
                "1 matching application",
                "Beta Labs",
                "Alpha Systems"
            ),
            (
                "/applications/?status=Interview",
                "1 matching application",
                "Beta Labs",
                "Alpha Retail"
            ),
            (
                "/applications/?job_type=Full-time",
                "1 matching application",
                "Alpha Systems",
                "Beta Labs"
            ),
            (
                "/applications/?search=Alpha&status=Applied&job_type=Contract",
                "1 matching application",
                "Alpha Retail",
                "Alpha Systems"
            ),
            (
                "/applications/?search=100%25",
                "1 matching application",
                "100% Company",
                "Alpha Systems"
            )
        ]

        for path, count_text, included, excluded in cases:
            with self.subTest(path=path):
                response = self.client.get(path)
                page = response.get_data(as_text=True)
                self.assertEqual(response.status_code, 200)
                self.assertIn(count_text, page)
                self.assertIn(included, page)
                self.assertNotIn(excluded, page)

        response = self.client.get("/applications/?status=Rejected")
        page = response.get_data(as_text=True)
        self.assertIn("No applications match these filters", page)
        self.assertIn("Clear all filters", page)

        cleared = self.client.get("/applications/")
        self.assertIn("5 matching applications", cleared.get_data(as_text=True))

    def test_application_creation_editing_and_deletion_still_work(self):
        response = self.client.post(
            "/applications/add",
            data={
                "company": "CRUD Example",
                "position": "Developer",
                "applied_date": "2026-12-05",
                "status": "Applied",
                "job_type": "Full-time"
            }
        )
        self.assertEqual(response.status_code, 302)
        application_id = int(response.location.rstrip("/").split("/")[-1])

        response = self.client.post(
            f"/applications/{application_id}/edit",
            data={
                "company": "CRUD Example Updated",
                "position": "Senior Developer",
                "applied_date": "2026-12-06",
                "status": "Interview",
                "job_type": "Contract"
            }
        )
        self.assertEqual(response.status_code, 302)

        with database.get_connection() as connection:
            application = connection.execute(
                "SELECT company, position, status FROM applications WHERE id = ?",
                (application_id,)
            ).fetchone()
        self.assertEqual(application["company"], "CRUD Example Updated")
        self.assertEqual(application["position"], "Senior Developer")
        self.assertEqual(application["status"], "Interview")

        response = self.client.post(
            f"/applications/{application_id}/delete"
        )
        self.assertEqual(response.status_code, 302)

        with database.get_connection() as connection:
            deleted = connection.execute(
                "SELECT id FROM applications WHERE id = ?",
                (application_id,)
            ).fetchone()
        self.assertIsNone(deleted)
