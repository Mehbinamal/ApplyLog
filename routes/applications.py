
from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash
)

from database.db import get_connection
from datetime import date
from urllib.parse import urlparse

applications_bp = Blueprint(
    "applications",
    __name__,
    url_prefix="/applications"
)

STATUSES = [
    "Saved",
    "Applied",
    "Assessment",
    "Interview",
    "Offer",
    "Rejected",
    "Withdrawn"
]

JOB_TYPES = [
    "Internship",
    "Full-time",
    "Part-time",
    "Contract",
    "Freelance"
]

def valid_job_url(value):
    if not value:
        return True

    parsed = urlparse(value)

    return (
        parsed.scheme in ("http", "https")
        and bool(parsed.netloc)
    )

@applications_bp.route("/")
def list_applications():

    search = request.args.get("search", "").strip()
    status = request.args.get("status", "").strip()
    job_type = request.args.get("job_type", "").strip()

    filters = []
    params = []

    if search:
        escaped_search = (
            search
            .replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        search_term = f"%{escaped_search}%"
        filters.append("""
            (
                company LIKE ? ESCAPE char(92)
                OR position LIKE ? ESCAPE char(92)
                OR location LIKE ? ESCAPE char(92)
            )
        """)
        params.extend([search_term, search_term, search_term])

    if status in STATUSES:
        filters.append("status = ?")
        params.append(status)

    if job_type in JOB_TYPES:
        filters.append("job_type = ?")
        params.append(job_type)

    where_clause = (
        " WHERE " + " AND ".join(filters)
        if filters
        else ""
    )

    with get_connection() as conn:
        matching_count = conn.execute(
            f"SELECT COUNT(*) FROM applications{where_clause}",
            params
        ).fetchone()[0]

        applications = conn.execute(
            f"""
                SELECT id, company, position, location, applied_date, status
                FROM applications
                {where_clause}
                ORDER BY applied_date DESC, id DESC
            """,
            params
        ).fetchall()

    return render_template(
        "applications.html",
        applications=applications,
        statuses=STATUSES,
        job_types=JOB_TYPES,
        search=search,
        selected_status=status if status in STATUSES else "",
        selected_job_type=job_type if job_type in JOB_TYPES else "",
        matching_count=matching_count,
        has_filters=bool(search or status in STATUSES or job_type in JOB_TYPES)
    )


@applications_bp.route("/add", methods=["GET", "POST"])
def add_application():


    if request.method == "POST":

        company = request.form.get("company", "").strip()
        position = request.form.get("position", "").strip()
        applied_date = request.form.get("applied_date", "").strip()

        job_url = request.form.get("job_url", "").strip()

        if not valid_job_url(job_url):
             flash("Please enter a valid HTTP or HTTPS job URL.", "error")
            # Return the form with the submitted values.

        if not company or not position or not applied_date:
            flash("Company, position and applied date are required.", "error")

            return render_template(
                "application_form.html",
                application=request.form,
                statuses=STATUSES,
                job_types=JOB_TYPES,
                page_title="Add application"
            )

        try:
            date.fromisoformat(applied_date)
        except ValueError:
            flash("Please enter a valid application date.", "error")

            return render_template(
                "application_form.html",
                application=request.form,
                statuses=STATUSES,
                job_types=JOB_TYPES,
                page_title="Add application"
            )

        status = request.form.get("status", "Applied")
        job_type = request.form.get("job_type", "")

        if status not in STATUSES or (
            job_type and job_type not in JOB_TYPES
        ):
            flash("Please select a valid status and job type.", "error")
            return render_template(
                "application_form.html",
                application=request.form,
                statuses=STATUSES,
                job_types=JOB_TYPES,
                page_title="Add application"
            )

        with get_connection() as conn:
            cursor = conn.execute("""
                INSERT INTO applications (
                    company,
                    position,
                    job_url,
                    location,
                    applied_date,
                    status,
                    job_type,
                    salary,
                    contact_person,
                    contact_email,
                    source,
                    notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                company,
                position,
                request.form.get("job_url", "").strip(),
                request.form.get("location", "").strip(),
                applied_date,
                status,
                job_type,
                request.form.get("salary", "").strip(),
                request.form.get("contact_person", "").strip(),
                request.form.get("contact_email", "").strip(),
                request.form.get("source", "").strip(),
                request.form.get("notes", "").strip()
            ))

            application_id = cursor.lastrowid

        flash("Application added successfully!", "success")

        return redirect(
            url_for(
                "applications.application_detail",
                application_id=application_id
            )
        )

    return render_template(
        "application_form.html",
        application={},
        statuses=STATUSES,
        job_types=JOB_TYPES,
        page_title="Add application"
    )




@applications_bp.route("/<int:application_id>")
def application_detail(application_id):

    with get_connection() as conn:

        application = conn.execute("""
            SELECT *
            FROM applications
            WHERE id = ?
        """, (application_id,)).fetchone()

        if not application:
            flash("Application not found.", "error")
            return redirect(
                url_for("applications.list_applications")
            )

        resumes = conn.execute("""
            SELECT *
            FROM resumes
            WHERE application_id = ?
            ORDER BY uploaded_at DESC, id DESC
        """, (application_id,)).fetchall()

        reminders = conn.execute("""
            SELECT *
            FROM reminders
            WHERE application_id = ?
            ORDER BY completed ASC, reminder_date ASC, reminder_time ASC
        """, (application_id,)).fetchall()

    return render_template(
        "application_detail.html",
        application=application,
        resumes=resumes,
        reminders=reminders,
        now_date=date.today().isoformat()
    )



@applications_bp.route("/<int:application_id>/edit", methods=["GET", "POST"])
def edit_application(application_id):

    with get_connection() as conn:
        application = conn.execute("""
            SELECT *
            FROM applications
            WHERE id = ?
        """, (application_id,)).fetchone()

    if not application:
        flash("Application not found.", "error")
        return redirect(url_for("applications.list_applications"))

    application = dict(application)

    if request.method == "POST":

        company = request.form.get("company", "").strip()
        position = request.form.get("position", "").strip()
        applied_date = request.form.get("applied_date", "").strip()
        status = request.form.get("status", "")
        job_type = request.form.get("job_type", "")

        if not company or not position or not applied_date:
            flash("Company, position and applied date are required.", "error")
        elif status not in STATUSES or (
            job_type and job_type not in JOB_TYPES
        ):
            flash("Invalid status or job type.", "error")
        else:
            try:
                date.fromisoformat(applied_date)
            except ValueError:
                flash("Please enter a valid application date.", "error")
            else:
                with get_connection() as conn:
                    conn.execute("""
                        UPDATE applications
                        SET
                            company = ?,
                            position = ?,
                            job_url = ?,
                            location = ?,
                            applied_date = ?,
                            status = ?,
                            job_type = ?,
                            salary = ?,
                            contact_person = ?,
                            contact_email = ?,
                            source = ?,
                            notes = ?,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                    """, (
                        company,
                        position,
                        request.form.get("job_url", "").strip(),
                        request.form.get("location", "").strip(),
                        applied_date,
                        status,
                        job_type,
                        request.form.get("salary", "").strip(),
                        request.form.get("contact_person", "").strip(),
                        request.form.get("contact_email", "").strip(),
                        request.form.get("source", "").strip(),
                        request.form.get("notes", "").strip(),
                        application_id
                    ))

                flash("Application updated successfully!", "success")

                return redirect(
                    url_for(
                        "applications.application_detail",
                        application_id=application_id
                    )
                )

        # Refresh the form with the submitted values.
        application = request.form

    return render_template(
        "application_form.html",
        application=application,
        statuses=STATUSES,
        job_types=JOB_TYPES,
        page_title="Edit application"
    )


@applications_bp.route("/<int:application_id>/delete", methods=["POST"])
def delete_application(application_id):

    with get_connection() as conn:
        cursor = conn.execute("""
            DELETE FROM applications WHERE id = ?
        """, (application_id,))

    if cursor.rowcount:
        flash("Application deleted successfully.", "success")
    else:
        flash("Application not found.", "error")

    return redirect(url_for("applications.list_applications"))
