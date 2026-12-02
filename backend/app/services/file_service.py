
from pathlib import Path
from uuid import uuid4
from fastapi import UploadFile
import re

UPLOAD_FOLDER = Path("uploads")


async def validate_uploaded_pdf(uploaded_file: UploadFile):
    """Validate the filename and PDF signature, then rewind the upload."""
    if not uploaded_file or not uploaded_file.filename:
        raise ValueError("No file selected.")

    if Path(uploaded_file.filename).suffix.lower() != ".pdf":
        raise ValueError("Only PDF files are allowed.")

    header = await uploaded_file.read(5)
    await uploaded_file.seek(0)

    if header != b"%PDF-":
        raise ValueError("The uploaded file is not a valid PDF.")


async def save_pdf(
    uploaded_file: UploadFile,
    university_id: str,
    college_id: str,
    department_id: str
):
    file_path = None
    try:
        await validate_uploaded_pdf(uploaded_file)

        original_name = Path(uploaded_file.filename).name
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

        with file_path.open("wb") as destination:
            while content := await uploaded_file.read(1024 * 1024):
                destination.write(content)
    except Exception:
        if file_path:
            file_path.unlink(missing_ok=True)
        raise
    finally:
        await uploaded_file.close()

    print("PDF saved successfully:", file_path)

    return str(file_path)
