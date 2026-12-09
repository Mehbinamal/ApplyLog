# Development

## Environment

ApplyLog targets Windows and Python 3.11 or later. Dependencies are declared in `pyproject.toml` and `requirements.txt`.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
```

The editable install exposes the `applylog` command. Run the server with `applylog` or `python .\cli.py`. To run the application directly, use `python .\app.py`.

## Tests

Run the test suite from the repository root:

```powershell
python -m unittest discover -s tests -v
```

The tests configure an isolated temporary database, resume directory, and backup directory. They cover backup and restore, dashboard metrics and reminder timing, application filters, and application CRUD. Test setup cleans its temporary data on completion.

## Project layout

```text
app.py                  Flask app setup and blueprint registration
cli.py                  Windows single-instance Waitress launcher
database/db.py          SQLite connection and schema initialization
routes/                 Flask blueprints and HTTP handlers
services/               Resume, backup, restore-lock, and reminder logic
templates/              Jinja-rendered pages
static/css/style.css    Shared dark-theme styles
static/js/app.js       Browser-side interactions
tests/                  unittest integration tests
docs/                   Architecture and development documentation
```

See [Architecture](architecture.md) for module responsibilities, data relationships, and the restore lifecycle.

## Contribution checklist

- Keep application data under the ignored `data/` directory; never commit a database, resume, log, or backup.
- Prefer parameterized SQL for values supplied by users.
- Preserve the local-only trust boundary unless authentication and deployment security are intentionally designed.
- Keep route changes aligned with the existing blueprint/service patterns.
- Add focused tests for behavior changes and run the complete `unittest` command.
- Review `git status --short` and `git diff --check` before submitting a change.
- Do not commit personal application records or screenshots containing real user data.
