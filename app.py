
from flask import Flask, g
from pathlib import Path

from database.db import initialize_database
from routes.dashboard import dashboard_bp
from routes.applications import applications_bp
from routes.resumes import resumes_bp
from routes.reminders import reminders_bp
from routes.backups import backups_bp
from services.restore_safety import begin_app_request, end_app_request

BASE_DIR = Path(__file__).resolve().parent

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "templates"),
    static_folder=str(BASE_DIR / "static")
)

app.config["SECRET_KEY"] = "change-this-local-secret"
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024

initialize_database()

app.register_blueprint(dashboard_bp)
app.register_blueprint(applications_bp)
app.register_blueprint(resumes_bp)
app.register_blueprint(reminders_bp)
app.register_blueprint(backups_bp)


@app.before_request
def track_app_request():
    if not begin_app_request():
        return "ApplyLog is restoring a backup. Please retry shortly.", 503

    g.applylog_request_tracked = True


@app.teardown_request
def release_app_request(_error=None):
    if getattr(g, "applylog_request_tracked", False):
        end_app_request()

    if _error is not None:
        app.logger.debug("Flask request completed with an exception.")


if __name__ == "__main__":
    from waitress import serve
    serve(app, host="127.0.0.1", port=5050)
