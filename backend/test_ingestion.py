
from pathlib import Path
from app.services.ingestion_service import ingest_document

# Use the PDF already uploaded in Step 16.3
pdf_path = (
    "uploads/UNI001/COL001/DEPT001/"
    "58dc02622c754997b5847adf56c2f2d0_attendance_policy.pdf"
)

if not Path(pdf_path).exists():
    raise FileNotFoundError("Uploaded PDF not found!")

document_id = ingest_document(
    file_path=pdf_path,
    title="Attendance Policy",
    university_id="UNI001",
    college_id="COL001",
    department_id="DEPT001",
    category="Attendance",
    academic_year="2026-2027",
    uploaded_by="admin001"
)

print("\nFinal Document ID:", document_id)
print("Complete ingestion test finished!")
