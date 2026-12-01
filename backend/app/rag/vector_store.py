
from langchain_chroma import Chroma

COLLECTION_NAME = "campusgpt_documents"
PERSIST_DIRECTORY = "./chroma_db"


# ==========================================
# 1. CREATE VECTOR STORE
# ==========================================

def create_vector_store(
    chunks,
    embedding_model,
    document_id,
    version,
    persist_directory=PERSIST_DIRECTORY,
    university_id="default_university",
    college_id="default_college",
    department_id="general",
    category="general",
    academic_year="2026-2027"
):
    if not chunks:
        raise ValueError("No document chunks provided.")

    vector_store = Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=embedding_model,
        persist_directory=persist_directory
    )

    chunk_ids = []

    for index, chunk in enumerate(chunks):
        chunk.metadata.update({
            "document_id": str(document_id),
            "version": int(version),
            "status": "active",
            "university_id": str(university_id),
            "college_id": str(college_id),
            "department_id": str(department_id),
            "category": str(category),
            "academic_year": str(academic_year)
        })

        chunk_id = f"{document_id}-v{version}-chunk-{index}"
        chunk_ids.append(chunk_id)

    vector_store.add_documents(
        documents=chunks,
        ids=chunk_ids
    )

    print("\n========== VECTOR STORE SUMMARY ==========")
    print("Document ID:", document_id)
    print("Version:", version)
    print("University:", university_id)
    print("College:", college_id)
    print("Department:", department_id)
    print("Category:", category)
    print("Academic Year:", academic_year)
    print("Stored chunks:", len(chunks))

    return vector_store


# ==========================================
# 2. LOAD EXISTING VECTOR STORE
# ==========================================

def load_vector_store(
    embedding_model,
    persist_directory=PERSIST_DIRECTORY
):
    return Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=embedding_model,
        persist_directory=persist_directory
    )


# ==========================================
# 3. DELETE ALL VECTORS OF A DOCUMENT
# ==========================================

def delete_document_vectors(
    embedding_model,
    document_id,
    persist_directory=PERSIST_DIRECTORY
):
    vector_store = load_vector_store(
        embedding_model,
        persist_directory
    )

    records = vector_store.get(
        where={"document_id": str(document_id)}
    )

    chunk_ids = records["ids"]

    if chunk_ids:
        vector_store.delete(ids=chunk_ids)

    print("\n========== VECTOR DELETION SUMMARY ==========")
    print("Document ID:", document_id)
    print("Deleted chunks:", len(chunk_ids))

    return len(chunk_ids)


# ==========================================
# 4. DELETE VECTORS OF A SPECIFIC VERSION
# ==========================================

def delete_document_version_vectors(
    embedding_model,
    document_id,
    version,
    persist_directory=PERSIST_DIRECTORY
):
    vector_store = load_vector_store(
        embedding_model,
        persist_directory
    )

    records = vector_store.get(
        where={
            "$and": [
                {"document_id": str(document_id)},
                {"version": int(version)}
            ]
        }
    )

    chunk_ids = records["ids"]

    if chunk_ids:
        vector_store.delete(ids=chunk_ids)

    print("\n========== VERSION DELETION SUMMARY ==========")
    print("Document ID:", document_id)
    print("Version:", version)
    print("Deleted chunks:", len(chunk_ids))

    return len(chunk_ids)
