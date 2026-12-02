
from datetime import datetime, timezone
from pathlib import Path

from bson import ObjectId

from app.database.mongodb import get_database
from app.rag.loader import load_single_pdf
from app.rag.splitter import split_documents
from app.rag.embeddings import get_embedding_model
from app.rag.vector_store import (
    load_vector_store,
    create_vector_store
)


def update_document_version(
    document_id,
    new_file_path,
    uploaded_by,
    academic_year=None,
):
    db = get_database()

    try:
        object_id = ObjectId(document_id)
    except Exception:
        raise ValueError("Invalid document ID.")

    document = db.documents.find_one({
        "_id": object_id,
        "document_status": "active"
    })

    if not document:
        raise ValueError("Active document not found.")

    versions = document.get("versions", [])

    new_version = max(
        [item["version"] for item in versions],
        default=0
    ) + 1

    # Get organization metadata from MongoDB
    university_id = document.get("university_id", "default_university")
    college_id = document.get("college_id", "default_college")
    department_id = document.get("department_id", "general")
    category = document.get("category", "general")
    academic_year = academic_year or document.get("academic_year", "2026-2027")

    embedding_model = get_embedding_model()
    vector_store = load_vector_store(embedding_model)

    # Step 1: Find old active vectors
    old_records = vector_store.get(
        where={
            "$and": [
                {"document_id": document_id},
                {"status": "active"}
            ]
        }
    )

    old_ids = old_records["ids"]
    old_metadata = old_records["metadatas"]

    new_vectors_created = False
    old_vectors_archived = False

    try:
        # Step 2: Load and split new PDF
        pages = load_single_pdf(new_file_path)
        chunks = split_documents(pages)

        if not chunks:
            raise ValueError(
                "The new PDF contains no extractable text."
            )

        # Step 3: Store new version vectors with organization metadata
        create_vector_store(
            chunks=chunks,
            embedding_model=embedding_model,
            document_id=document_id,
            version=new_version,
            university_id=university_id,
            college_id=college_id,
            department_id=department_id,
            category=category,
            academic_year=academic_year
        )

        new_vectors_created = True

        # Step 4: Archive old active vectors
        if old_ids:
            archived_metadata = []

            for metadata in old_metadata:
                updated_metadata = dict(metadata or {})
                updated_metadata["status"] = "archived"
                archived_metadata.append(updated_metadata)

            vector_store._collection.update(
                ids=old_ids,
                metadatas=archived_metadata
            )

            old_vectors_archived = True

        # Step 5: Prepare MongoDB version history
        updated_versions = []

        for version_record in versions:
            updated_record = dict(version_record)

            if updated_record.get("status") == "active":
                updated_record["status"] = "archived"

            updated_versions.append(updated_record)

        new_version_record = {
            "version": new_version,
            "file_path": str(Path(new_file_path).resolve()),
            "status": "active",
            "uploaded_at": datetime.now(timezone.utc),
            "uploaded_by": uploaded_by
        }

        updated_versions.append(new_version_record)

        # Step 6: Update MongoDB
        result = db.documents.update_one(
            {
                "_id": object_id,
                "active_version": document.get("active_version")
            },
            {
                "$set": {
                    "versions": updated_versions,
                    "active_version": new_version,
                    "academic_year": academic_year,
                    "updated_at": datetime.now(timezone.utc)
                }
            }
        )

        if result.modified_count != 1:
            raise RuntimeError(
                "MongoDB version update failed."
            )

        print("\n========== VERSION UPDATE SUMMARY ==========")
        print("Document ID:", document_id)
        print("Previous version:", new_version - 1)
        print("New active version:", new_version)
        print("University:", university_id)
        print("College:", college_id)
        print("Department:", department_id)
        print("Category:", category)
        print("Academic Year:", academic_year)
        print("New chunks:", len(chunks))
        print("Old chunks archived:", len(old_ids))

        return {
            "message": "Document version updated successfully.",
            "document_id": document_id,
            "active_version": new_version,
            "archived_chunks": len(old_ids),
            "new_chunks": len(chunks)
        }

    except Exception:
        # Remove newly created version vectors
        if new_vectors_created:
            vector_store.delete(
                where={
                    "$and": [
                        {"document_id": document_id},
                        {"version": new_version}
                    ]
                }
            )

        # Restore old vector metadata
        if old_vectors_archived and old_ids:
            vector_store._collection.update(
                ids=old_ids,
                metadatas=old_metadata
            )

        raise
