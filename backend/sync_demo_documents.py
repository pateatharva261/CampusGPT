
from pathlib import Path
from datetime import datetime, timezone
from collections import defaultdict
import json

import chromadb
from bson import ObjectId

from app.database.mongodb import get_database


db = get_database()

client = chromadb.PersistentClient(path="./chroma_db")
collection = client.get_collection("campusgpt_documents")

pdf_files = {
    "academic_calendar": {
        "title": "Academic Calendar",
        "file": "academic_calendar.pdf"
    },
    "attendance_policy": {
        "title": "Attendance Policy",
        "file": "attendance_policy.pdf"
    },
    "examination_policy": {
        "title": "Examination Policy",
        "file": "examination_policy.pdf"
    }
}

# Read existing demo vectors
result = collection.get(
    where={"university_id": "DEMO_UNI"},
    include=["metadatas"]
)

# Group ChromaDB vector IDs and metadata
grouped = defaultdict(list)

for vector_id, metadata in zip(result["ids"], result["metadatas"]):
    grouped[metadata["document_id"]].append(
        (vector_id, metadata)
    )

# Prepare all changes before updating ChromaDB
updates = []

for old_document_id, items in grouped.items():

    config = pdf_files.get(old_document_id)

    if not config:
        print("Skipping unknown document:", old_document_id)
        continue

    file_path = Path("documents") / config["file"]

    if not file_path.exists():
        raise FileNotFoundError(f"Missing PDF: {file_path}")

    metadata = items[0][1]

    existing = db.documents.find_one({
        "title": config["title"],
        "university_id": metadata["university_id"],
        "college_id": metadata["college_id"],
        "department_id": metadata["department_id"]
    })

    if existing:
        mongo_id = existing["_id"]
        print("Existing MongoDB record:", config["title"])
    else:
        mongo_id = ObjectId()

        now = datetime.now(timezone.utc)

        record = {
            "_id": mongo_id,
            "title": config["title"],
            "university_id": metadata["university_id"],
            "college_id": metadata["college_id"],
            "department_id": metadata["department_id"],
            "category": metadata["category"],
            "academic_year": metadata["academic_year"],
            "versions": [{
                "version": 1,
                "file_path": str(file_path),
                "status": "active",
                "uploaded_at": now,
                "uploaded_by": "system_sync"
            }],
            "active_version": 1,
            "document_status": "active",
            "created_at": now,
            "updated_at": now
        }

        db.documents.insert_one(record)
        print("Created MongoDB record:", config["title"])

    # Prepare updated ChromaDB metadata
    for vector_id, old_metadata in items:
        new_metadata = dict(old_metadata)
        new_metadata["document_id"] = str(mongo_id)

        updates.append({
            "id": vector_id,
            "metadata": new_metadata
        })


# Back up original ChromaDB metadata before changing it
backup_folder = Path("staging")
backup_folder.mkdir(parents=True, exist_ok=True)

backup_path = backup_folder / "demo_chroma_metadata_backup.json"

backup_data = [
    {
        "id": vector_id,
        "metadata": metadata
    }
    for vector_id, metadata in zip(
        result["ids"],
        result["metadatas"]
    )
]

with backup_path.open("w", encoding="utf-8") as backup_file:
    json.dump(backup_data, backup_file, indent=2)

print("ChromaDB backup created:", backup_path)

# Update only metadata. Embeddings remain unchanged.
if updates:
    collection.update(
        ids=[item["id"] for item in updates],
        metadatas=[item["metadata"] for item in updates]
    )

print("\nSynchronization completed!")
print("Vectors updated:", len(updates))
print("Embeddings regenerated: No")
print("Existing vector IDs preserved: Yes")
