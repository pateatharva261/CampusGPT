
from pathlib import Path

from app.database.mongodb import get_database
from app.rag.embeddings import get_embedding_model
from app.rag.vector_store import load_vector_store

DOCUMENT_ID = "6b0c7fba8fc8797cbbbb9a34"

# Check MongoDB
db = get_database()
mongo_record = db.documents.find_one({
    "_id": __import__("bson").ObjectId(DOCUMENT_ID)
})

# Check ChromaDB
embedding_model = get_embedding_model()
vector_store = load_vector_store(embedding_model)

vectors = vector_store.get(
    where={"document_id": DOCUMENT_ID}
)

# Check uploaded file
test_file = Path("staging/delete_test.pdf")

print("\n========== DELETION VERIFICATION ==========")
print("MongoDB record exists:", mongo_record is not None)
print("Remaining vectors:", len(vectors["ids"]))
print("Test PDF exists:", test_file.exists())

if (
    mongo_record is None
    and len(vectors["ids"]) == 0
    and not test_file.exists()
):
    print("\nSUCCESS: Complete document deletion verified!")
else:
    print("\nWARNING: Some test data still exists.")
