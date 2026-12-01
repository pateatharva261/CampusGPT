
from app.rag.embeddings import get_embedding_model
from app.rag.vector_store import (
    load_vector_store,
    delete_document_vectors
)

DOCUMENT_ID = "TEST-DOC-001"

# Load embedding model
embedding_model = get_embedding_model()

# Check vectors before deletion
vector_store = load_vector_store(embedding_model)

before = vector_store.get(
    where={"document_id": DOCUMENT_ID}
)

print("Vectors before deletion:", len(before["ids"]))

if not before["ids"]:
    print("Test document not found. Nothing to delete.")

else:
    # Delete test document vectors
    deleted_count = delete_document_vectors(
        embedding_model=embedding_model,
        document_id=DOCUMENT_ID
    )

    # Verify deletion
    after = vector_store.get(
        where={"document_id": DOCUMENT_ID}
    )

    print("Deleted vectors:", deleted_count)
    print("Vectors after deletion:", len(after["ids"]))

    if len(after["ids"]) == 0:
        print("\nVector deletion successful!")
    else:
        print("\nSome vectors still exist.")
