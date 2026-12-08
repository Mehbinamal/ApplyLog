
import sys
import time
import logging

from datetime import datetime
from pathlib import Path

from winotify import Notification

from database.db import get_connection, initialize_database
from services.restore_safety import reminder_checker_lock


BASE_DIR = Path(__file__).resolve().parent.parent

LOG_DIR = BASE_DIR / "data"
LOG_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    filename=LOG_DIR / "reminder.log",
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)


def check_reminders():
    with reminder_checker_lock():
        initialize_database()
        _check_reminders()


def _check_reminders():
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    with get_connection() as conn:
        due_reminders = conn.execute("""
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
                ON reminders.application_id = applications.id
            WHERE reminders.completed = 0
              AND reminders.notified = 0
              AND (
                    reminders.reminder_date || ' ' ||
                    reminders.reminder_time
                  ) <= ?
            ORDER BY reminders.reminder_date,
                     reminders.reminder_time
        """, (now,)).fetchall()

    for reminder in due_reminders:

        try:
            notification = Notification(
                app_id="ApplyLog",
                title=f"{reminder['reminder_type']} reminder",
                msg=(
                    f"{reminder['company']} - "
                    f"{reminder['position']}"
                ),
                duration="long"
            )

            notification.show()

            with get_connection() as conn:
                conn.execute("""
                    UPDATE reminders
                    SET notified = 1
                    WHERE id = ?
                      AND completed = 0
                      AND notified = 0
                """, (reminder["id"],))

            logging.info(
                "Notification sent for reminder ID %s",
                reminder["id"]
            )

        except Exception:
            logging.exception(
                "Failed to send reminder ID %s",
                reminder["id"]
            )


def main():

    logging.info("ApplyLog reminder checker started.")

    run_once = "--once" in sys.argv

    if run_once:
        check_reminders()
        return

    while True:
        try:
            check_reminders()
        except Exception:
            logging.exception("Reminder check failed.")

        time.sleep(60)


if __name__ == "__main__":
    main()
