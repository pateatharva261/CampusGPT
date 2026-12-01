
from pathlib import Path

from app.rag.loader import load_multiple_pdfs
from app.rag.splitter import split_documents
from app.rag.embeddings import get_embedding_model
from app.rag.vector_store import create_vector_store


# STEP 1: Find all PDF documents
documents_folder = Path("documents")

pdf_files = list(documents_folder.glob("*.pdf"))

if not pdf_files:
    print("No PDF documents found.")

else:

    # STEP 2: Load PDFs
    documents = load_multiple_pdfs(
        [str(pdf) for pdf in pdf_files]
    )

    # STEP 3: Split documents
    chunks = split_documents(
        documents,
        chunk_size=300,
        chunk_overlap=50
    )

    # STEP 4: Load embedding model
    embedding_model = get_embedding_model()

    # STEP 5: Store in ChromaDB
    vector_store = create_vector_store(
        chunks,
        embedding_model
    )

    # STEP 6: Verify stored records
    stored_data = vector_store.get()

    print("\n========== DATABASE VERIFICATION ==========")

    print("Total stored records:", len(stored_data["ids"]))

    print("\nSample stored IDs:")

    for chunk_id in stored_data["ids"][:5]:
        print(chunk_id)

    print("\nVector storage completed successfully!")
