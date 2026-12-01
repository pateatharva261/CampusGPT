
from bson import ObjectId

from app.database.mongodb import get_database
from app.rag.embeddings import get_embedding_model
from app.rag.vector_store import load_vector_store

DOCUMENT_ID = "6b0c836ea032cdfbdafcac57"

# Check MongoDB
db = get_database()

document = db.documents.find_one({
    "_id": ObjectId(DOCUMENT_ID)
})

print("\n========== MONGODB VERSION HISTORY ==========")

if document:
    print("Active version:", document.get("active_version"))

    for version in document.get("versions", []):
        print(
            "Version:", version["version"],
            "| Status:", version["status"]
        )
else:
    print("Document not found.")

# Check ChromaDB
embedding_model = get_embedding_model()
vector_store = load_vector_store(embedding_model)

records = vector_store.get(
    where={"document_id": DOCUMENT_ID}
)

print("\n========== CHROMADB VERSION DETAILS ==========")

for metadata in records["metadatas"]:
    print(
        "Version:", metadata.get("version"),
        "| Status:", metadata.get("status")
    )

# Verify results
mongo_versions = {
    version["version"]: version["status"]
    for version in document.get("versions", [])
}

chroma_versions = {
    metadata.get("version"): metadata.get("status")
    for metadata in records["metadatas"]
}

success = (
    document is not None
    and document.get("active_version") == 3
    and mongo_versions.get(1) == "archived"
    and mongo_versions.get(2) == "archived"
    and mongo_versions.get(3) == "active"
    and chroma_versions.get(1) == "archived"
    and chroma_versions.get(2) == "archived"
    and chroma_versions.get(3) == "active"
)

print("\n========== VERIFICATION RESULT ==========")

if success:
    print("SUCCESS: Version management is working!")
else:
    print("WARNING: Version information needs investigation.")
