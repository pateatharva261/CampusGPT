
from pathlib import Path

from app.database.mongodb import get_database
from app.rag.embeddings import get_embedding_model
from app.rag.vector_store import delete_document_vectors
from bson import ObjectId


def delete_document_completely(document_id: str):

    db = get_database()

    # Step 1: Validate document ID
    try:
        object_id = ObjectId(document_id)
    except Exception:
        raise ValueError("Invalid document ID.")

    # Step 2: Find document in MongoDB
    document = db.documents.find_one({"_id": object_id})

    if not document:
        raise ValueError("Document not found.")

    # Step 3: Mark document as deleting
    db.documents.update_one(
        {"_id": object_id},
        {"$set": {"document_status": "deleting"}}
    )

    try:
        # Step 4: Delete vectors from ChromaDB
        embedding_model = get_embedding_model()

        deleted_vectors = delete_document_vectors(
            embedding_model=embedding_model,
            document_id=document_id
        )

        # Step 5: Delete original PDF files
        deleted_files = 0

        for version in document.get("versions", []):
            file_path = version.get("file_path")

            if file_path:
                path = Path(file_path)

                if path.exists() and path.is_file():
                    path.unlink()
                    deleted_files += 1

        # Step 6: Delete MongoDB record
        db.documents.delete_one({"_id": object_id})

        return {
            "message": "Document deleted successfully.",
            "document_id": document_id,
            "deleted_vectors": deleted_vectors,
            "deleted_files": deleted_files
        }

    except Exception:
        # Keep a record if deletion fails
        db.documents.update_one(
            {"_id": object_id},
            {"$set": {"document_status": "deletion_failed"}}
        )
        raise
