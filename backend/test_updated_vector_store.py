
from app.rag.loader import load_single_pdf
from app.rag.splitter import split_documents
from app.rag.embeddings import get_embedding_model
from app.rag.vector_store import create_vector_store, load_vector_store

# Load sample PDF
documents = load_single_pdf("documents/attendance_policy.pdf")

# Split PDF into chunks
chunks = split_documents(documents)

# Initialize embedding model
embedding_model = get_embedding_model()

# Store document chunks with document ID and version
vector_store = create_vector_store(
    chunks=chunks,
    embedding_model=embedding_model,
    document_id="TEST-DOC-001",
    version=1
)

# Verify stored records
stored_records = vector_store.get(
    where={"document_id": "TEST-DOC-001"}
)

print("\n========== VECTOR STORAGE TEST ==========")
print("Document ID: TEST-DOC-001")
print("Version: 1")
print("Stored chunks:", len(stored_records["ids"]))

print("\nSample chunk IDs:")
for chunk_id in stored_records["ids"][:5]:
    print(chunk_id)

print("\nVersion-based vector storage test completed!")
