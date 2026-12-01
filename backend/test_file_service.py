
import asyncio
from pathlib import Path
from fastapi import UploadFile
from app.services.file_service import save_pdf


async def main():

    pdf_path = Path("documents/attendance_policy.pdf")

    if not pdf_path.exists():
        print("Sample PDF not found:", pdf_path)
        return

    with pdf_path.open("rb") as pdf:
        uploaded_file = UploadFile(
            filename="attendance_policy.pdf",
            file=pdf
        )

        saved_path = await save_pdf(
            uploaded_file=uploaded_file,
            university_id="UNI001",
            college_id="COL001",
            department_id="DEPT001"
        )

    print("\n========== PDF UPLOAD TEST ==========")
    print("Saved location:", saved_path)
    print("File exists:", Path(saved_path).exists())
    print("\nPDF upload test completed successfully!")


asyncio.run(main())
