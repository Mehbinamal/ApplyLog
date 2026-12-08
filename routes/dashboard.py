
from datetime import date, datetime

from flask import Blueprint, render_template
from database.db import get_connection

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
def dashboard():
    today = date.today()
    month_start = today.replace(day=1).isoformat()
    if today.month == 12:
        next_month = date(today.year + 1, 1, 1).isoformat()
    else:
        next_month = date(today.year, today.month + 1, 1).isoformat()

    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    with get_connection() as conn:
        application_stats = conn.execute("""
            SELECT
                COUNT(*) AS total,
                COALESCE(SUM(
                    CASE
                        WHEN applied_date >= ? AND applied_date < ? THEN 1
                        ELSE 0
                    END
                ), 0) AS submitted_this_month,
                COALESCE(SUM(
                    CASE WHEN status = 'Interview' THEN 1 ELSE 0 END
                ), 0) AS interviews,
                COALESCE(SUM(
                    CASE WHEN status = 'Offer' THEN 1 ELSE 0 END
                ), 0) AS offers
            FROM applications
        """, (month_start, next_month)).fetchone()

        reminder_stats = conn.execute("""
            SELECT
                COALESCE(SUM(
                    CASE
                        WHEN reminder_date || ' ' ||
                            COALESCE(reminder_time, '09:00') >= ? THEN 1
                        ELSE 0
                    END
                ), 0) AS upcoming,
                COALESCE(SUM(
                    CASE
                        WHEN reminder_date || ' ' ||
                            COALESCE(reminder_time, '09:00') < ? THEN 1
                        ELSE 0
                    END
                ), 0) AS overdue
            FROM reminders
            WHERE completed = 0
        """, (now, now)).fetchone()

        status_groups = conn.execute("""
            SELECT status, COUNT(*) AS count
            FROM applications
            GROUP BY status
            ORDER BY count DESC, status
        """).fetchall()

        upcoming_reminders = conn.execute("""
            SELECT
                reminders.id,
                reminders.application_id,
                reminders.reminder_type,
                reminders.reminder_date,
                reminders.reminder_time,
                applications.company,
                applications.position
            FROM reminders
            JOIN applications
                ON applications.id = reminders.application_id
            WHERE reminders.completed = 0
              AND reminders.reminder_date || ' ' ||
                  COALESCE(reminders.reminder_time, '09:00') >= ?
            ORDER BY reminders.reminder_date, reminders.reminder_time
            LIMIT 5
        """, (now,)).fetchall()

        overdue_reminders = conn.execute("""
            SELECT
                reminders.id,
                reminders.application_id,
                reminders.reminder_type,
                reminders.reminder_date,
                reminders.reminder_time,
                applications.company,
                applications.position
            FROM reminders
            JOIN applications
                ON applications.id = reminders.application_id
            WHERE reminders.completed = 0
              AND reminders.reminder_date || ' ' ||
                  COALESCE(reminders.reminder_time, '09:00') < ?
            ORDER BY reminders.reminder_date DESC, reminders.reminder_time DESC
            LIMIT 5
        """, (now,)).fetchall()

        recent_applications = conn.execute("""
            SELECT id, company, position, applied_date, status
            FROM applications
            ORDER BY created_at DESC, id DESC
            LIMIT 5
        """).fetchall()

    stats = {
        **dict(application_stats),
        **dict(reminder_stats)
    }

    return render_template(
        "dashboard.html",
        stats=stats,
        status_groups=status_groups,
        upcoming_reminders=upcoming_reminders,
        overdue_reminders=overdue_reminders,
        recent_applications=recent_applications
    )
