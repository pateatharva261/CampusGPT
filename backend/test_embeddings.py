
from pathlib import Path

from app.rag.loader import load_multiple_pdfs
from app.rag.splitter import split_documents
from app.rag.embeddings import (
    get_embedding_model,
    generate_embeddings
)


# STEP 1: Find PDF documents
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

    # STEP 4: Initialize embedding model
    embedding_model = get_embedding_model()

    # STEP 5: Generate embeddings
    vectors = generate_embeddings(
        chunks,
        embedding_model
    )

    print("\nEmbedding generation completed successfully!")
