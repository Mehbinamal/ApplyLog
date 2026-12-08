import json
import logging
import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    url_for
)

from services import backup_manager
from services.restore_safety import (
    RestoreAlreadyInProgress,
    quiesce_app_requests,
    reminder_checker_lock
)


backups_bp = Blueprint("backups", __name__)
logger = logging.getLogger(__name__)


def _backup_root():
    backup_manager.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    return backup_manager.BACKUP_DIR.resolve(strict=True)


def _resolve_backup(filename):
    if (
        not filename
        or filename in {".", ".."}
        or "/" in filename
        or "\\" in filename
        or Path(filename).name != filename
        or Path(filename).suffix.lower() != ".zip"
    ):
        abort(404)

    root = _backup_root()
    candidate = root / filename

    try:
        if candidate.is_symlink():
            abort(404)

        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        abort(404)

    if resolved.parent != root or not resolved.is_file():
        abort(404)

    return resolved


def _format_size(size):
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(size)

    for unit in units:
        if value < 1024 or unit == units[-1]:
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024


def _backup_created_at(path):
    try:
        with zipfile.ZipFile(path, "r") as archive:
            metadata_info = archive.getinfo("backup_info.json")
            if metadata_info.file_size > 65536:
                raise ValueError("Backup metadata is too large.")

            metadata = json.loads(
                archive.read(metadata_info).decode("utf-8")
            )
            if not isinstance(metadata, dict):
                raise ValueError("Backup metadata is invalid.")

            created_at = metadata.get("created_at")
            if not isinstance(created_at, str):
                raise ValueError("Backup creation date is missing.")

            created = datetime.fromisoformat(created_at)
            return (
                created.strftime("%Y-%m-%d %H:%M:%S"),
                created.timestamp()
            )
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        logger.warning(
            "Creation date unavailable for backup %s",
            path.name,
            exc_info=True
        )
        return "Unavailable", None


def _list_backups():
    root = _backup_root()
    backups = []

    for path in root.iterdir():
        if path.suffix.lower() != ".zip" or path.is_symlink():
            continue

        try:
            resolved = path.resolve(strict=True)
            if resolved.parent != root or not resolved.is_file():
                continue

            stat = resolved.stat()
        except (OSError, RuntimeError):
            logger.exception("Could not inspect a backup entry")
            continue

        created_at, creation_time = _backup_created_at(resolved)
        backups.append({
            "filename": path.name,
            "created_at": created_at,
            "sort_time": (
                creation_time if creation_time is not None else stat.st_mtime
            ),
            "modified_time": stat.st_mtime,
            "size_bytes": stat.st_size,
            "size": _format_size(stat.st_size)
        })

    backups.sort(
        key=lambda backup: (backup["sort_time"], backup["modified_time"]),
        reverse=True
    )
    return backups


@backups_bp.route("/backups/")
def backup_list():
    try:
        backups = _list_backups()
    except OSError:
        logger.exception("Could not list ApplyLog backups")
        flash("Could not read the backup folder. Check its permissions.", "error")
        backups = []
        listing_failed = True
    else:
        listing_failed = False

    total_bytes = sum(backup["size_bytes"] for backup in backups)

    return render_template(
        "backups.html",
        backups=backups,
        backup_count=len(backups),
        latest_backup=backups[0]["created_at"] if backups else None,
        total_size=_format_size(total_bytes),
        listing_failed=listing_failed
    )


@backups_bp.route("/backups/create", methods=["POST"])
def create_backup():
    try:
        backup_path = backup_manager.create_backup()
    except (OSError, sqlite3.Error, ValueError, zipfile.BadZipFile):
        logger.exception("Could not create an ApplyLog backup")
        flash(
            "Backup creation failed. Check available disk space and folder permissions.",
            "error"
        )
    else:
        flash(f"Backup created successfully: {backup_path.name}", "success")

    return redirect(url_for("backups.backup_list"))


@backups_bp.route("/backups/restore/<filename>", methods=["POST"])
def restore_selected_backup(filename):
    backup_path = _resolve_backup(filename)

    try:
        with quiesce_app_requests():
            with reminder_checker_lock():
                backup_path = _resolve_backup(filename)
                result = backup_manager.restore_backup(backup_path)
    except RestoreAlreadyInProgress:
        flash("Another restore is already in progress.", "error")
    except (OSError, sqlite3.Error, ValueError, RuntimeError, zipfile.BadZipFile):
        logger.exception("Could not restore ApplyLog backup %s", filename)
        flash(
            "Restore failed. Close other ApplyLog processes and the reminder checker, then try again.",
            "error"
        )
    else:
        safety_backup = Path(result["safety_backup"]).name
        flash(
            f"Restore completed. A safety backup was created: {safety_backup}.",
            "success"
        )

    return redirect(url_for("backups.backup_list"))


@backups_bp.route("/backups/delete/<filename>", methods=["POST"])
def delete_backup(filename):
    backup_path = _resolve_backup(filename)

    try:
        backup_path.unlink()
    except OSError:
        logger.exception("Could not delete ApplyLog backup %s", filename)
        flash("Could not delete the selected backup.", "error")
    else:
        flash(f"Backup deleted: {backup_path.name}", "success")

    return redirect(url_for("backups.backup_list"))
