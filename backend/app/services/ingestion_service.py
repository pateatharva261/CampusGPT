
from pathlib import Path
from bson import ObjectId

from app.rag.loader import load_single_pdf
from app.rag.splitter import split_documents
from app.rag.embeddings import get_embedding_model
from app.rag.vector_store import create_vector_store
from app.services.document_service import save_document
from app.models.document_model import create_document_record


def ingest_document(
    file_path,
    title,
    university_id,
    college_id,
    department_id,
    category,
    academic_year,
    uploaded_by
):
    # Step 1: Load PDF
    documents = load_single_pdf(file_path)

    # Step 2: Split PDF into chunks
    chunks = split_documents(documents)

    if not chunks:
        raise ValueError("No text chunks extracted from PDF.")

    # Step 3: Initialize embedding model
    embedding_model = get_embedding_model()

    # Step 4: Generate document ID
    document_id = ObjectId()

    # Step 5: Store chunks with organization metadata
    create_vector_store(
        chunks=chunks,
        embedding_model=embedding_model,
        document_id=str(document_id),
        version=1,
        university_id=university_id,
        college_id=college_id,
        department_id=department_id,
        category=category,
        academic_year=academic_year
    )

    # Step 6: Create MongoDB document record
    document_record = create_document_record(
        title=title,
        university_id=university_id,
        college_id=college_id,
        department_id=department_id,
        category=category,
        academic_year=academic_year,
        file_path=str(Path(file_path).resolve()),
        uploaded_by=uploaded_by
    )

    # Use the same ID in MongoDB and ChromaDB
    document_record["_id"] = document_id

    # Step 7: Save metadata in MongoDB
    saved_id = save_document(document_record)

    print("\n========== INGESTION SUMMARY ==========")
    print("Document ID:", saved_id)
    print("Title:", title)
    print("University:", university_id)
    print("College:", college_id)
    print("Department:", department_id)
    print("Category:", category)
    print("Academic Year:", academic_year)
    print("Chunks stored:", len(chunks))
    print("Version: 1")
    print("Ingestion completed successfully!")

    return saved_id
