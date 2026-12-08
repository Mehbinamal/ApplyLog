
from flask import (
    Blueprint,
    request,
    redirect,
    url_for,
    flash,
    send_file,
    abort,
    render_template
)

from pathlib import Path

from database.db import get_connection
from services.resume_manager import (
    RESUME_DIR,
    validate_file,
    save_file,
    delete_file
)


resumes_bp = Blueprint(
    "resumes",
    __name__,
    url_prefix="/applications"
)


def get_application(application_id):

    with get_connection() as conn:
        return conn.execute(
            "SELECT id FROM applications WHERE id = ?",
            (application_id,)
        ).fetchone()


@resumes_bp.route(
    "/<int:application_id>/resumes/upload",
    methods=["POST"]
)
def upload_resumes(application_id):

    if not get_application(application_id):
        abort(404)

    uploaded_files = request.files.getlist("files")

    uploaded_files = [
        file for file in uploaded_files
        if file and file.filename
    ]

    if not uploaded_files:
        flash("Please select at least one file.", "error")
        return redirect(url_for(
            "applications.application_detail",
            application_id=application_id
        ))

    # Validate every file before saving anything.
    try:
        file_infos = [
            validate_file(file)
            for file in uploaded_files
        ]

    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for(
            "applications.application_detail",
            application_id=application_id
        ))

    saved_paths = []

    try:
        with get_connection() as conn:

            for info in file_infos:

                stored_path = save_file(
                    application_id,
                    info
                )

                saved_paths.append(stored_path)

                version = conn.execute("""
                    SELECT COALESCE(MAX(version), 0) + 1
                    FROM resumes
                    WHERE application_id = ?
                    AND file_type = ?
                """, (
                    application_id,
                    info["file_type"]
                )).fetchone()[0]

                conn.execute("""
                    INSERT INTO resumes (
                        application_id,
                        filename,
                        stored_path,
                        file_type,
                        version
                    )
                    VALUES (?, ?, ?, ?, ?)
                """, (
                    application_id,
                    info["filename"],
                    stored_path,
                    info["file_type"],
                    version
                ))

    except Exception:
        # Remove files if the database operation fails.
        for path in saved_paths:
            try:
                delete_file(path)
            except OSError:
                pass

        raise

    flash(
        f"{len(file_infos)} resume file(s) uploaded successfully.",
        "success"
    )

    return redirect(url_for(
        "applications.application_detail",
        application_id=application_id
    ))


def get_resume(application_id, resume_id):

    with get_connection() as conn:
        return conn.execute("""
            SELECT *
            FROM resumes
            WHERE id = ?
            AND application_id = ?
        """, (
            resume_id,
            application_id
        )).fetchone()


def get_safe_file_path(resume):

    if not resume or not resume["stored_path"]:
        abort(404)

    root = RESUME_DIR.resolve()
    path = (RESUME_DIR / resume["stored_path"]).resolve()

    if not path.is_relative_to(root) or not path.is_file():
        abort(404)

    return path


@resumes_bp.route(
    "/<int:application_id>/resumes/<int:resume_id>/preview"
)
def preview_resume(application_id, resume_id):

    resume = get_resume(application_id, resume_id)

    if not resume:
        abort(404)

    if resume["file_type"] != "PDF":
        abort(404)

    path = get_safe_file_path(resume)

    return send_file(
        path,
        mimetype="application/pdf",
        as_attachment=False,
        download_name=resume["filename"]
    )


@resumes_bp.route(
    "/<int:application_id>/resumes/<int:resume_id>/download"
)
def download_resume(application_id, resume_id):

    resume = get_resume(application_id, resume_id)

    if not resume:
        abort(404)

    path = get_safe_file_path(resume)

    return send_file(
        path,
        as_attachment=True,
        download_name=resume["filename"]
    )


@resumes_bp.route(
    "/<int:application_id>/resumes/<int:resume_id>/delete",
    methods=["POST"]
)
def delete_resume(application_id, resume_id):

    resume = get_resume(application_id, resume_id)

    if not resume:
        abort(404)

    # Remove the physical file first.
    try:
        delete_file(resume["stored_path"])
    except OSError:
        flash("Could not delete the resume file.", "error")
        return redirect(url_for(
            "applications.application_detail",
            application_id=application_id
        ))

    with get_connection() as conn:
        conn.execute(
            "DELETE FROM resumes WHERE id = ? AND application_id = ?",
            (resume_id, application_id)
        )

    flash("Resume deleted successfully.", "success")

    return redirect(url_for(
        "applications.application_detail",
        application_id=application_id
    ))

@resumes_bp.route("/library")
def resume_library():

    with get_connection() as conn:

        resumes = conn.execute("""
            SELECT
                resumes.id,
                resumes.application_id,
                resumes.filename,
                resumes.file_type,
                resumes.version,
                resumes.uploaded_at,
                applications.company,
                applications.position
            FROM resumes
            INNER JOIN applications
                ON resumes.application_id = applications.id
            WHERE resumes.stored_path IS NOT NULL
            ORDER BY resumes.uploaded_at DESC, resumes.id DESC
        """).fetchall()

    return render_template(
        "resumes.html",
        resumes=resumes
    )
