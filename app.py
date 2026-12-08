
from flask import Flask
from pathlib import Path

from database.db import initialize_database
from routes.dashboard import dashboard_bp
from routes.applications import applications_bp
from routes.resumes import resumes_bp
from routes.reminders import reminders_bp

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


if __name__ == "__main__":
    from waitress import serve
    serve(app, host="127.0.0.1", port=5050)
