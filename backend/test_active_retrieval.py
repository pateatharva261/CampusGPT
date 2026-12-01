
from langchain_core.documents import Document

from app.rag.embeddings import get_embedding_model
from app.rag.vector_store import load_vector_store
from app.rag.retriever import create_retriever

TEST_IDS = [
    "active-filter-test-1",
    "active-filter-test-2"
]

embedding_model = get_embedding_model()
vector_store = load_vector_store(embedding_model)

# Remove previous test data if the test is rerun
vector_store.delete(ids=TEST_IDS)

# Create one active and one archived test chunk
test_documents = [
    Document(
        page_content="CampusGPT test policy: Active version contains the latest examination schedule.",
        metadata={
            "document_id": "TEST-ACTIVE-FILTER",
            "version": 2,
            "status": "active",
            "source": "active_test.pdf",
            "page_number": 1
        }
    ),
    Document(
        page_content="CampusGPT test policy: Archived version contains the previous examination schedule.",
        metadata={
            "document_id": "TEST-ACTIVE-FILTER",
            "version": 1,
            "status": "archived",
            "source": "archived_test.pdf",
            "page_number": 1
        }
    )
]

vector_store.add_documents(
    documents=test_documents,
    ids=TEST_IDS
)

# Search using the active-only retriever
retriever = create_retriever(
    embedding_model=embedding_model,
    k=5
)

results = retriever.invoke(
    "CampusGPT examination schedule test policy"
)

print("\n========== ACTIVE VERSION TEST ==========")

for result in results:
    print("Source:", result.metadata.get("source"))
    print("Version:", result.metadata.get("version"))
    print("Status:", result.metadata.get("status"))

# Verify that archived chunks are excluded
all_active = all(
    result.metadata.get("status") == "active"
    for result in results
)

active_test_found = any(
    result.metadata.get("document_id") == "TEST-ACTIVE-FILTER"
    for result in results
)

# Clean up temporary test vectors
vector_store.delete(ids=TEST_IDS)

print("\nArchived chunks excluded:", all_active)
print("Active test chunk retrieved:", active_test_found)

if all_active and active_test_found:
    print("\nSUCCESS: Active-only retrieval is working!")
else:
    print("\nTEST FAILED: Check the retriever filter.")
