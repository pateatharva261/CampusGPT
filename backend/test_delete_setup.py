
from pathlib import Path
from bson import ObjectId
from langchain_core.documents import Document

from app.database.mongodb import get_database
from app.rag.embeddings import get_embedding_model
from app.rag.vector_store import create_vector_store

# Generate a unique test document ID
document_id = ObjectId()
document_id_str = str(document_id)

# Create a dummy PDF file for deletion testing
test_file = Path("staging/delete_test.pdf")
test_file.parent.mkdir(parents=True, exist_ok=True)
test_file.write_text("Temporary test file for CampusGPT deletion.")

# Create a test MongoDB record
db = get_database()

test_record = {
    "_id": document_id,
    "title": "CampusGPT Deletion Test",
    "university_id": "TEST-UNI",
    "college_id": "TEST-COLLEGE",
    "department_id": "TEST-DEPT",
    "category": "Testing",
    "academic_year": "2026-2027",
    "versions": [
        {
            "version": 1,
            "file_path": str(test_file.resolve()),
            "status": "active"
        }
    ],
    "active_version": 1,
    "document_status": "active"
}

db.documents.insert_one(test_record)

# Create one test vector
embedding_model = get_embedding_model()

chunks = [
    Document(
        page_content="This is a temporary CampusGPT deletion test document.",
        metadata={
            "source": "delete_test.pdf",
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

print("\nTest document created successfully!")
print("TEST DOCUMENT ID:", document_id_str)
print("Test PDF exists:", test_file.exists())
