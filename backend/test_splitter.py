
from pathlib import Path

from app.rag.loader import load_multiple_pdfs
from app.rag.splitter import split_documents


# Find all PDF files automatically
documents_folder = Path("documents")

pdf_files = list(documents_folder.glob("*.pdf"))

if not pdf_files:
    print("No PDF documents found.")

else:

    # STEP 1: Load PDFs
    documents = load_multiple_pdfs(
        [str(pdf) for pdf in pdf_files]
    )

    # STEP 2: Split documents
    chunks = split_documents(
        documents,
        chunk_size=300,
        chunk_overlap=50
    )

    # STEP 3: Display sample chunks
    print("\n========== SAMPLE TEXT CHUNKS ==========")

    for index, chunk in enumerate(chunks[:10]):

        print(f"\nChunk {index + 1}")

        print("Source:", chunk.metadata["source"])

        print("Page:", chunk.metadata["page_number"])

        print("Text:", chunk.page_content)

        print("-" * 60)
