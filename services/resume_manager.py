
from pathlib import Path
from werkzeug.utils import secure_filename
import uuid


BASE_DIR = Path(__file__).resolve().parent.parent

RESUME_DIR = BASE_DIR / "data" / "resumes"

ALLOWED_EXTENSIONS = {
    ".pdf": "PDF",
    ".tex": "TEX"
}

MAX_FILE_SIZE = 15 * 1024 * 1024  # 15 MB


def validate_file(file):

    if not file or not file.filename:
        raise ValueError("No file selected.")

    original_name = file.filename

    safe_name = secure_filename(original_name)

    if not safe_name:
        raise ValueError("Invalid filename.")

    extension = Path(safe_name).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError("Only PDF and TEX files are allowed.")

    # Read at most 15 MB + 1 byte to enforce the limit.
    content = file.stream.read(MAX_FILE_SIZE + 1)
    file.stream.seek(0)

    if not content:
        raise ValueError(f"{safe_name} is empty.")

    if len(content) > MAX_FILE_SIZE:
        raise ValueError(f"{safe_name} exceeds the 15 MB limit.")

    if extension == ".pdf" and not content.startswith(b"%PDF-"):
        raise ValueError(f"{safe_name} is not a valid PDF file.")

    if extension == ".tex" and b"\x00" in content:
        raise ValueError(f"{safe_name} is not a valid text file.")

    return {
        "filename": safe_name,
        "extension": extension,
        "file_type": ALLOWED_EXTENSIONS[extension],
        "content": content
    }


def save_file(application_id, file_info):

    folder = RESUME_DIR / str(application_id)
    folder.mkdir(parents=True, exist_ok=True)

    unique_name = (
        f"{uuid.uuid4().hex[:12]}_"
        f"{file_info['filename']}"
    )

    destination = folder / unique_name

    destination.write_bytes(file_info["content"])

    relative_path = destination.relative_to(RESUME_DIR)

    return relative_path.as_posix()


def delete_file(relative_path):

    if not relative_path:
        return

    root = RESUME_DIR.resolve()
    target = (RESUME_DIR / relative_path).resolve()

    # Prevent paths escaping the resume directory.
    if not target.is_relative_to(root):
        raise ValueError("Invalid file path.")

    if target.is_file():
        target.unlink()
