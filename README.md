# ApplyLog

ApplyLog is a local-first job application tracker for keeping application details, resumes, and follow-up reminders together. It runs on your computer and stores its data in a local SQLite database and files.

## Features

- Track companies, roles, application dates, statuses, job types, and notes.
- Search applications by company, position, or location; filter by status and job type.
- View dashboard counts, status breakdowns, recent applications, and due reminders.
- Save PDF and LaTeX resumes against an application.
- Create, inspect, restore, and delete ZIP backups from the interface.
- Receive Windows desktop notifications from the optional reminder checker.



## Requirements

- Windows 10 or later (the bundled desktop launcher and Windows notifications are Windows-specific).
- Python 3.11 or later.

ApplyLog is designed for personal use on the same computer. It does not provide user accounts or authentication. Do not expose it to an untrusted network.

## Quick start

Open PowerShell in the cloned repository:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
applylog
```

The launcher opens ApplyLog in your browser at <http://127.0.0.1:5050>. The database schema is initialized on startup. If PowerShell blocks virtual-environment activation, run the commands using `.\.venv\Scripts\python.exe` instead.

For a source checkout without an editable install:

```powershell
python .\cli.py
```

To run the Flask application directly without the desktop launcher:

```powershell
python .\app.py
```

Both launchers bind to `127.0.0.1` on port `5050`.

## Reminder notifications

The web interface stores and displays reminders. Windows desktop notifications are handled by a separate optional process. Start it in another PowerShell window:

```powershell
.\.venv\Scripts\python.exe -m services.reminder_checker
```

Stop it with `Ctrl+C`. To run a single due-reminder check:

```powershell
.\.venv\Scripts\python.exe -m services.reminder_checker --once
```

The checker logs to `data/reminder.log`. Restart it after installing a code update so it uses the current database coordination logic.

## Data, backups, and privacy

All application data is local:

| Path | Contents |
| --- | --- |
| `data/applylog.db` | Applications, resume metadata, and reminders |
| `data/resumes/` | Uploaded resume files |
| `data/backups/` | ZIP archives containing the database and resume files |
| `data/reminder.log` | Reminder checker log |

These files may contain sensitive job-search information. Keep the `data/` directory private and make backups to storage you control. Do not commit the database, resume files, logs, or backups.

The Backup & Restore page creates a safety backup before restoring. Restore pauses HTTP requests in the running server and coordinates with the updated reminder checker. It cannot coordinate with unrelated programs that independently access the SQLite database. Close other ApplyLog instances and old reminder-checker processes before restoring.

See [Architecture](docs/architecture.md) for request, storage, and restore flows and [Development](docs/development.md) for tests and contribution guidance.
See [Publishing checklist](docs/publishing.md) before making a repository public or preparing a release.

## Development

Install the project in a virtual environment as shown above, then run:

```powershell
python -m unittest discover -s tests -v
```

The tests use temporary data locations and do not need the real `data/` database or resume folder. See [Development](docs/development.md) for test coverage and project structure.

## Repository status

This project is under active development. Database migrations are performed by `database/db.py` at application startup. Backups created by older releases may not contain columns introduced later; validate older archives before relying on them for restore.

## License

ApplyLog is licensed under the [MIT License](LICENSE). The copyright notice identifies the project contributors; retain it and the license text in copies or substantial portions of the software.
