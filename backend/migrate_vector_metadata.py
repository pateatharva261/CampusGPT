
import json
from pathlib import Path

from app.database.mongodb import get_database
from app.rag.embeddings import get_embedding_model
from app.rag.vector_store import load_vector_store

DEMO_DOCUMENTS = {
    "academic_calendar": {
        "university_id": "DEMO_UNI",
        "college_id": "DEMO_COLLEGE",
        "department_id": "DEMO_DEPT",
        "category": "Academic Calendar",
        "academic_year": "2026-2027"
    },
    "attendance_policy": {
        "university_id": "DEMO_UNI",
        "college_id": "DEMO_COLLEGE",
        "department_id": "DEMO_DEPT",
        "category": "Attendance",
        "academic_year": "2026-2027"
    },
    "examination_policy": {
        "university_id": "DEMO_UNI",
        "college_id": "DEMO_COLLEGE",
        "department_id": "DEMO_DEPT",
        "category": "Examination",
        "academic_year": "2026-2027"
    }
}


def main():
    db = get_database()
    embedding_model = get_embedding_model()
    vector_store = load_vector_store(embedding_model)

    records = vector_store.get(include=["metadatas"])

    documents = {
        str(doc["_id"]): doc
        for doc in db.documents.find({})
    }

    updates = []

    # Step 1: Prepare metadata updates
    for chunk_id, metadata in zip(
        records["ids"],
        records["metadatas"]
    ):
        document_id = metadata.get("document_id")

        if document_id in DEMO_DOCUMENTS:
            organization = DEMO_DOCUMENTS[document_id]

        elif document_id in documents:
            doc = documents[document_id]

            organization = {
                "university_id": doc["university_id"],
                "college_id": doc["college_id"],
                "department_id": doc["department_id"],
                "category": doc["category"],
                "academic_year": doc["academic_year"]
            }

        else:
            raise ValueError(
                f"Unmapped document found: {document_id}"
            )

        updated_metadata = dict(metadata)
        updated_metadata.update(organization)

        updates.append({
            "id": chunk_id,
            "metadata": updated_metadata
        })

    if len(updates) != len(records["ids"]):
        raise RuntimeError("Chunk count validation failed.")

    # Step 2: Save metadata backup
    backup_dir = Path("staging")
    backup_dir.mkdir(exist_ok=True)

    backup_path = (
        backup_dir / "chroma_metadata_backup.json"
    )

    backup_data = [
        {
            "id": item["id"],
            "metadata": item["metadata"]
        }
        for item in updates
    ]

    with open(backup_path, "w", encoding="utf-8") as file:
        json.dump(backup_data, file, indent=2)

    print("Metadata backup saved:", backup_path)

    # Step 3: Update ChromaDB metadata
    for start in range(0, len(updates), 100):
        batch = updates[start:start + 100]

        vector_store._collection.update(
            ids=[item["id"] for item in batch],
            metadatas=[item["metadata"] for item in batch]
        )

    print("\n========== MIGRATION SUMMARY ==========")
    print("Total chunks updated:", len(updates))
    print("Backup file:", backup_path)
    print("Embeddings regenerated: No")
    print("Version history changed: No")
    print("Metadata migration completed!")


if __name__ == "__main__":
    main()
