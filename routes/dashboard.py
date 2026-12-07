
from flask import Blueprint, render_template
from database.db import get_connection

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
def dashboard():
    with get_connection() as conn:

        total = conn.execute(
            "SELECT COUNT(*) FROM applications"
        ).fetchone()[0]

        interviews = conn.execute(
            "SELECT COUNT(*) FROM applications WHERE status = 'Interview'"
        ).fetchone()[0]

        offers = conn.execute(
            "SELECT COUNT(*) FROM applications WHERE status = 'Offer'"
        ).fetchone()[0]

        upcoming = conn.execute("""
            SELECT COUNT(*)
            FROM reminders
            WHERE completed = 0
              AND date(reminder_date) <= date('now', 'localtime')
        """).fetchone()[0]

        recent = conn.execute("""
            SELECT *
            FROM applications
            ORDER BY created_at DESC
            LIMIT 5
        """).fetchall()

    stats = {
        "total": total,
        "interviews": interviews,
        "offers": offers,
        "upcoming": upcoming
    }

    return render_template(
        "dashboard.html",
        stats=stats,
        recent=recent
    )
