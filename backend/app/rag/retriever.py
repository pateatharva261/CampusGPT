
from app.rag.vector_store import load_vector_store


def create_retriever(
    embedding_model,
    k: int = 4,
    university_id: str = None,
    college_id: str = None,
    department_id: str = None,
    category: str = None,
    academic_year: str = None
):
    vector_store = load_vector_store(embedding_model)

    # Always retrieve only active document versions
    filters = [
        {"status": "active"}
    ]

    # Add organization filters when provided
    if university_id:
        filters.append({"university_id": university_id})

    if college_id:
        filters.append({"college_id": college_id})

    if department_id:
        filters.append({"department_id": department_id})

    if category:
        filters.append({"category": category})

    if academic_year:
        filters.append({"academic_year": academic_year})

    # Build ChromaDB filter
    if len(filters) == 1:
        metadata_filter = filters[0]
    else:
        metadata_filter = {"$and": filters}

    retriever = vector_store.as_retriever(
        search_type="similarity",
        search_kwargs={
            "k": k,
            "filter": metadata_filter
        }
    )

    return retriever


def search_documents(retriever, question: str):

    if not question.strip():
        raise ValueError("Question cannot be empty.")

    results = retriever.invoke(question)

    print("\n========== RETRIEVAL RESULTS ==========")
    print("Question:", question)
    print("Retrieved chunks:", len(results))

    for index, document in enumerate(results):

        print(f"\nResult {index + 1}")
        print("Source:", document.metadata.get("source"))
        print("Page:", document.metadata.get("page_number"))
        print("Document ID:", document.metadata.get("document_id"))
        print("Version:", document.metadata.get("version"))
        print("University:", document.metadata.get("university_id"))
        print("College:", document.metadata.get("college_id"))
        print("Department:", document.metadata.get("department_id"))
        print("Category:", document.metadata.get("category"))
        print("Academic Year:", document.metadata.get("academic_year"))
        print("Status:", document.metadata.get("status"))
        print("Content:")
        print(document.page_content)
        print("-" * 60)

    return results
