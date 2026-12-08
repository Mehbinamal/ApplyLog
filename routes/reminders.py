
from datetime import date, datetime
from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    abort
)

from database.db import get_connection


reminders_bp = Blueprint("reminders", __name__)


def application_exists(application_id):
    with get_connection() as conn:
        return conn.execute(
            "SELECT id FROM applications WHERE id = ?",
            (application_id,)
        ).fetchone()


@reminders_bp.route("/reminders/")
def reminder_list():

    today = date.today().isoformat()
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    with get_connection() as conn:
        reminders = conn.execute("""
            SELECT
                reminders.*,
                applications.company,
                applications.position,
                applications.status
            FROM reminders
            JOIN applications
                ON reminders.application_id = applications.id
            ORDER BY
                reminders.completed ASC,
                reminders.reminder_date ASC,
                reminders.reminder_time ASC
        """).fetchall()

    return render_template(
        "reminders.html",
        reminders=reminders,
        today=today,
        now=now
    )


@reminders_bp.route(
    "/applications/<int:application_id>/reminders/add",
    methods=["POST"]
)
def add_reminder(application_id):

    if not application_exists(application_id):
        abort(404)

    reminder_date = request.form.get("reminder_date", "").strip()
    reminder_time = request.form.get("reminder_time", "").strip()
    reminder_type = request.form.get("reminder_type", "Follow-up").strip()

    if not reminder_date or not reminder_time:
        flash("Please enter a reminder date and time.", "error")
        return redirect(url_for(
            "applications.application_detail",
            application_id=application_id
        ))

    try:
        parsed_date = date.fromisoformat(reminder_date)

        from datetime import time
        time.fromisoformat(reminder_time)

        if len(reminder_time) != 5:
            raise ValueError

    except ValueError:
        flash("Please enter a valid date and time.", "error")
        return redirect(url_for(
            "applications.application_detail",
            application_id=application_id
        ))

    allowed_types = {
        "Follow-up",
        "Interview",
        "Assessment",
        "Deadline",
        "Other"
    }

    if reminder_type not in allowed_types:
        reminder_type = "Other"

    if parsed_date < date.today():
        flash("Choose today or a future date.", "error")
        return redirect(url_for(
            "applications.application_detail",
            application_id=application_id
        ))

    with get_connection() as conn:
        conn.execute("""
            INSERT INTO reminders (
                application_id,
                reminder_date,
                reminder_time,
                reminder_type
            )
            VALUES (?, ?, ?, ?)
        """, (
            application_id,
            reminder_date,
            reminder_time,
            reminder_type
        ))

    flash("Reminder created successfully.", "success")

    return redirect(url_for(
        "applications.application_detail",
        application_id=application_id
    ))


@reminders_bp.route(
    "/reminders/<int:reminder_id>/complete",
    methods=["POST"]
)
def complete_reminder(reminder_id):

    with get_connection() as conn:
        reminder = conn.execute(
            "SELECT * FROM reminders WHERE id = ?",
            (reminder_id,)
        ).fetchone()

        if not reminder:
            abort(404)

        conn.execute("""
            UPDATE reminders
            SET completed = 1
            WHERE id = ?
        """, (reminder_id,))

        application_id = reminder["application_id"]

    flash("Reminder marked as completed.", "success")

    return redirect(request.referrer or url_for("reminders.reminder_list"))


@reminders_bp.route(
    "/reminders/<int:reminder_id>/delete",
    methods=["POST"]
)
def delete_reminder(reminder_id):

    with get_connection() as conn:
        reminder = conn.execute(
            "SELECT * FROM reminders WHERE id = ?",
            (reminder_id,)
        ).fetchone()

        if not reminder:
            abort(404)

        conn.execute(
            "DELETE FROM reminders WHERE id = ?",
            (reminder_id,)
        )

    flash("Reminder deleted.", "success")

    return redirect(request.referrer or url_for("reminders.reminder_list"))
