
from pathlib import Path
from datetime import datetime, timezone
from bson import ObjectId
from langchain_core.documents import Document

from app.database.mongodb import get_database
from app.rag.embeddings import get_embedding_model
from app.rag.vector_store import create_vector_store

document_id = ObjectId()
document_id_str = str(document_id)

# Create original Version 1 PDF
file_path = Path("staging/version_test_v1.pdf")
file_path.parent.mkdir(parents=True, exist_ok=True)

file_path.write_bytes(
    b"%PDF-1.4\n% Test PDF placeholder\n%%EOF"
)

# Create MongoDB document
db = get_database()

record = {
    "_id": document_id,
    "title": "CampusGPT Version Test",
    "university_id": "TEST-UNI",
    "college_id": "TEST-COLLEGE",
    "department_id": "TEST-DEPT",
    "category": "Testing",
    "academic_year": "2026-2027",
    "versions": [
        {
            "version": 1,
            "file_path": str(file_path.resolve()),
            "status": "active",
            "uploaded_at": datetime.now(timezone.utc),
            "uploaded_by": "test_admin"
        }
    ],
    "active_version": 1,
    "document_status": "active"
}

db.documents.insert_one(record)

# Create Version 1 vector
embedding_model = get_embedding_model()

chunks = [
    Document(
        page_content="CampusGPT version test: Original examination policy version one.",
        metadata={
            "source": "version_test_v1.pdf",
            "page_number": 1
        }
    )
]

create_vector_store(
    chunks=chunks,
    embedding_model=embedding_model,
    document_id=document_id_str,
    version=1
)

print("\nVersion test setup successful!")
print("Document ID:", document_id_str)
print("Active Version: 1")
print("Original PDF exists:", file_path.exists())
