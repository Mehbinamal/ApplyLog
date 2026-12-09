# Architecture

ApplyLog is a small, single-user Flask application. The browser communicates with a local Waitress server; Flask routes use SQLite for structured records and the filesystem for resume uploads and backup archives.

## System overview

```mermaid
flowchart LR
    Browser[Web browser]
    Launcher[cli.py<br/>Waitress on 127.0.0.1:5050]
    Flask[app.py<br/>Flask application]
    Routes[Route blueprints<br/>dashboard · applications<br/>reminders · resumes · backups]
    Services[Services<br/>backup · restore safety<br/>resume management]
    Database[(SQLite<br/>data/applylog.db)]
    Files[(Local files<br/>resumes and ZIP backups)]
    Checker[Optional reminder checker<br/>Windows notifications]

    Browser --> Launcher
    Launcher --> Flask
    Flask --> Routes
    Routes --> Services
    Routes --> Database
    Services --> Database
    Services --> Files
    Checker --> Services
    Checker --> Database
```

The route modules are registered as Flask blueprints in `app.py`. HTML is rendered with Jinja templates in `templates/`, and the shared dark theme is in `static/css/style.css`.

## Components

| Component | Responsibility |
| --- | --- |
| `cli.py` | Acquires a Windows single-instance mutex, starts Waitress, and opens the browser. |
| `app.py` | Creates the Flask application, initializes the schema, registers blueprints, and tracks requests during restore. |
| `routes/dashboard.py` | Queries dashboard totals, application status groups, recent applications, and reminder lists. |
| `routes/applications.py` | Creates, lists, searches, filters, edits, and deletes application records. |
| `routes/reminders.py` | Creates, completes, deletes, and lists application reminders. |
| `routes/resumes.py` | Validates resume uploads and serves preview/download actions. |
| `routes/backups.py` | Lists and manages backups; validates selected archive names and paths. |
| `database/db.py` | Defines the SQLite database location, connection setup, schema, and startup migrations. |
| `services/resume_manager.py` | Validates PDF/TEX uploads, stores them under the resumes directory, and prevents path escape on deletion. |
| `services/backup_manager.py` | Creates ZIP archives and validates/stages restore contents before replacing current data. |
| `services/restore_safety.py` | Quiesces in-process HTTP requests and supplies an inter-process lock shared with the reminder checker. |
| `services/reminder_checker.py` | Checks due reminders and uses Windows toast notifications. |

## Data model

SQLite stores three primary tables:

- **applications**: company and position, application date, status, job type, URL, location, salary, contact details, source, notes, and timestamps.
- **resumes**: application relationship, original filename, stored relative path, file type, version, and upload time.
- **reminders**: application relationship, reminder type, scheduled date and time, completion state, notification state, and creation time.

An application may have multiple resumes and reminders. Foreign keys are enabled on database connections, with dependent records configured to cascade when an application is removed. Resume file bytes are stored on disk; SQLite holds their metadata and relative paths.

Schema creation and lightweight migrations run through `initialize_database()` when the web app starts. The reminder checker also calls the initializer before checking reminders.

## Request and query flow

1. The browser sends a request to the local Waitress server.
2. Flask runs request tracking hooks and dispatches to the matching blueprint.
3. Routes use `database.db.get_connection()` for parameterized SQLite queries.
4. The route passes the results to a Jinja template or redirects after a form action.
5. Uploaded resumes are validated and saved by the resume service; resume metadata is recorded in SQLite.

Dashboard counters and lists are queried in SQLite. Application search and filters are composed from validated filter choices and parameterized values; result rows and the matching count are queried separately.

## Backup and restore flow

### Backup creation

1. `backup_manager.create_backup()` obtains a consistent SQLite snapshot through the SQLite backup API.
2. The snapshot, resume files, and `backup_info.json` are written into a ZIP archive under `data/backups/`.
3. The web page lists ZIPs with size and creation information.

### Restore

1. The POST route accepts a filename, not an arbitrary path, and confirms that it resolves to a regular ZIP file directly inside the backup directory.
2. The UI asks for confirmation because the selected archive replaces current applications and resumes.
3. The server stops admitting new requests and waits for active requests to finish.
4. The route takes the lock shared with the reminder checker.
5. The backup service validates archive paths, metadata, required database tables, and SQLite integrity before changing current data.
6. It creates a safety backup, stages resume files, checkpoints SQLite WAL state, and replaces the database and resume directory.
7. The request gate and checker lock are released.

These safeguards coordinate the normal Waitress process and the updated reminder checker. They do not prevent arbitrary external programs from opening the database or its files during restore; close other ApplyLog processes and old checker processes first.

## Runtime storage

```text
data/
├── applylog.db
├── reminder.log
├── resumes/
│   └── <application-id>/
└── backups/
    └── applylog_backup_<timestamp>.zip
```

The application creates required directories as needed. This directory is runtime state, should remain untracked, and may contain private information.

## Trust boundary and security notes

- The supported launcher binds to `127.0.0.1`, not a public interface. ApplyLog has no account authentication or multi-user authorization.
- Keep the server on a trusted local machine; do not expose it to the internet or an untrusted LAN.
- Resume uploads are limited to PDF and TEX files and are size-limited by the upload service.
- Backup restore/delete routes accept only POST requests and validate archive filenames and resolved paths.
- Backups contain the complete local application database and uploaded resumes; protect them like the source files.
- Restore safety locking covers the supported application processes, not unrelated tools that access SQLite directly.
