
from app.models.document_model import create_document_record
from app.services.document_service import save_document, get_all_documents

# Create a sample document record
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

# Save record in MongoDB
document_id = save_document(document)

# Retrieve records from MongoDB
print("\n========== SAVED DOCUMENTS ==========")

documents = get_all_documents()

for doc in documents:
    print("Title:", doc["title"])
    print("Document ID:", doc["_id"])
    print("Category:", doc["category"])
    print("Active Version:", doc["active_version"])

print("\nMongoDB document insertion test completed!")
