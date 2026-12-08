
import os
import json
import shutil
import sqlite3
import tempfile
import zipfile

from datetime import datetime
from pathlib import Path

from database.db import DB_PATH


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RESUMES_DIR = DATA_DIR / "resumes"
BACKUP_DIR = DATA_DIR / "backups"


def create_backup():
    """
    Create a ZIP backup containing:
    - A consistent SQLite database snapshot
    - All uploaded resume files
    - Backup metadata

    Returns the path to the created ZIP file.
    """

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"ApplyLog database not found: {DB_PATH}"
        )

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")
    backup_name = f"applylog_backup_{timestamp}.zip"
    backup_path = BACKUP_DIR / backup_name

    with tempfile.TemporaryDirectory(
        dir=BACKUP_DIR,
        prefix="applylog_backup_"
    ) as temp_dir:

        temp_path = Path(temp_dir)

        # Create a consistent SQLite snapshot.
        snapshot_path = temp_path / "applylog.db"

        source_conn = sqlite3.connect(str(DB_PATH))
        backup_conn = sqlite3.connect(str(snapshot_path))

        try:
            source_conn.backup(backup_conn)
            backup_conn.commit()
        finally:
            backup_conn.close()
            source_conn.close()

        # Copy uploaded resumes.
        temp_resumes = temp_path / "resumes"

        if RESUMES_DIR.exists():
            shutil.copytree(RESUMES_DIR, temp_resumes)
        else:
            temp_resumes.mkdir()

        # Store backup information.
        metadata = {
            "application": "ApplyLog",
            "backup_version": 1,
            "created_at": datetime.now().isoformat(timespec="microseconds"),
            "contents": [
                "applylog.db",
                "resumes/"
            ]
        }

        metadata_path = temp_path / "backup_info.json"
        metadata_path.write_text(
            json.dumps(metadata, indent=4),
            encoding="utf-8"
        )

        # Package everything into a ZIP archive.
        with zipfile.ZipFile(
            backup_path,
            mode="w",
            compression=zipfile.ZIP_DEFLATED
        ) as archive:

            archive.write(snapshot_path, "applylog.db")
            archive.write(metadata_path, "backup_info.json")

            for file_path in temp_resumes.rglob("*"):
                if file_path.is_file():
                    relative_path = file_path.relative_to(temp_path)
                    archive.write(file_path, relative_path.as_posix())

    return backup_path


def restore_backup(backup_path):
    """
    Restore an ApplyLog ZIP backup.

    Validates the archive first, creates a safety backup,
    then restores the database and resumes.
    """

    backup_path = Path(backup_path)

    if not backup_path.is_file() or backup_path.suffix.lower() != ".zip":
        raise ValueError("Please select a valid ZIP backup file.")

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Validate archive contents before changing anything.
    with tempfile.TemporaryDirectory(
        dir=DATA_DIR,
        prefix="applylog_restore_"
    ) as temp_dir:

        temp_path = Path(temp_dir)
        staged_db = temp_path / "applylog.db"
        staged_resumes = temp_path / "resumes"
        staged_resumes.mkdir()

        with zipfile.ZipFile(backup_path, "r") as archive:

            names = archive.namelist()

            if "applylog.db" not in names:
                raise ValueError("Backup does not contain applylog.db.")

            if "backup_info.json" not in names:
                raise ValueError("Backup metadata is missing.")

            for info in archive.infolist():
                name = info.filename

                if "\\" in name:
                    raise ValueError("Invalid backup file path.")

                relative = Path(name)

                if relative.is_absolute() or ".." in relative.parts:
                    raise ValueError("Unsafe path found in backup.")

                if not (
                    name in {"applylog.db", "backup_info.json"}
                    or name.startswith("resumes/")
                ):
                    raise ValueError(
                        f"Unexpected file in backup: {name}"
                    )

                # Reject symbolic links.
                import stat
                mode = info.external_attr >> 16

                if stat.S_ISLNK(mode):
                    raise ValueError("Backup contains a symbolic link.")

            metadata = json.loads(
                archive.read("backup_info.json").decode("utf-8")
            )

            if (
                metadata.get("application") != "ApplyLog"
                or metadata.get("backup_version") != 1
            ):
                raise ValueError("Unsupported or invalid backup format.")

            # Extract only the validated files.
            for info in archive.infolist():
                if info.is_dir():
                    continue

                name = info.filename

                if name == "applylog.db":
                    destination = staged_db
                elif name.startswith("resumes/"):
                    destination = staged_resumes / Path(
                        name.removeprefix("resumes/")
                    )
                else:
                    continue

                destination.parent.mkdir(
                    parents=True,
                    exist_ok=True
                )

                with archive.open(info) as source:
                    with destination.open("wb") as target:
                        shutil.copyfileobj(source, target)

        # 2. Validate the restored SQLite database.
        if not staged_db.is_file():
            raise ValueError("Database file is missing.")

        conn = sqlite3.connect(str(staged_db))

        try:
            integrity = conn.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

            if integrity != "ok":
                raise ValueError("Backup database failed integrity check.")

            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }

            required_tables = {"applications", "resumes", "reminders"}

            if not required_tables.issubset(tables):
                raise ValueError(
                    "Backup database is missing required ApplyLog tables."
                )

        finally:
            conn.close()

        # 3. Create a safety backup of current data.
        safety_backup = create_backup()

        # 4. Prepare to replace the current resumes folder.
        old_resumes = temp_path / "old_resumes"
        had_old_resumes = RESUMES_DIR.exists()

        if had_old_resumes:
            RESUMES_DIR.rename(old_resumes)

        try:
            staged_resumes.rename(RESUMES_DIR)

            # Ensure the current database has no pending WAL changes.
            if DB_PATH.exists():
                conn = sqlite3.connect(str(DB_PATH))

                try:
                    checkpoint = conn.execute(
                        "PRAGMA wal_checkpoint(TRUNCATE)"
                    ).fetchone()
                finally:
                    conn.close()

                    if checkpoint and checkpoint[0] != 0:
                        raise RuntimeError(
                            "Database is busy. Close ApplyLog and try again."
                        )

                # Remove stale SQLite sidecar files after checkpointing.
                for suffix in ("-wal", "-shm"):
                    sidecar = Path(str(DB_PATH) + suffix)
                    if sidecar.exists():
                        sidecar.unlink()

            # Replace the database only after the resumes are in place.
            os.replace(staged_db, DB_PATH)

        except Exception:
            # Restore the original resumes folder if anything fails.
            if RESUMES_DIR.exists():
                shutil.rmtree(RESUMES_DIR)

            if had_old_resumes and old_resumes.exists():
                old_resumes.rename(RESUMES_DIR)

            raise

        return {
            "restored_from": backup_path.name,
            "safety_backup": str(safety_backup),
            "status": "success"
        }
