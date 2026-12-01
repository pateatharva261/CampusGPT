
from pathlib import Path
from uuid import uuid4
from fastapi import UploadFile
import re

UPLOAD_FOLDER = Path("uploads")


async def save_pdf(
    uploaded_file: UploadFile,
    university_id: str,
    college_id: str,
    department_id: str
):
    if not uploaded_file or not uploaded_file.filename:
        raise ValueError("No file selected.")

    original_name = Path(uploaded_file.filename).name

    if Path(original_name).suffix.lower() != ".pdf":
        raise ValueError("Only PDF files are allowed.")

    # Sanitize filename
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", original_name)

    folder = (
        UPLOAD_FOLDER
        / university_id
        / college_id
        / department_id
    )

    folder.mkdir(parents=True, exist_ok=True)

    unique_filename = f"{uuid4().hex}_{safe_name}"
    file_path = folder / unique_filename

    try:
        with file_path.open("wb") as destination:
            while content := await uploaded_file.read(1024 * 1024):
                destination.write(content)
    except Exception:
        file_path.unlink(missing_ok=True)
        raise
    finally:
        await uploaded_file.close()

    print("PDF saved successfully:", file_path)

    return str(file_path)
