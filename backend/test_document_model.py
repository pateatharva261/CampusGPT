
from app.models.document_model import create_document_record

document = create_document_record(
    title="Attendance Policy",
    university_id="UNI001",
    college_id="COL001",
    department_id="DEPT001",
    category="Attendance",
    academic_year="2026-2027",
    file_path="uploads/UNI001/COL001/attendance_policy.pdf",
    uploaded_by="admin001"
)

print("\n========== DOCUMENT MODEL TEST ==========")
print("Document ID:", document["_id"])
print("Title:", document["title"])
print("University:", document["university_id"])
print("Category:", document["category"])
print("Active Version:", document["active_version"])
print("Version Status:", document["versions"][0]["status"])

print("\nDocument model created successfully!")
