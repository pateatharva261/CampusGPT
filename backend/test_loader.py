
from pathlib import Path

from app.rag.loader import load_multiple_pdfs


# Folder containing sample university PDFs
documents_folder = Path("documents")

# Find all PDF files automatically
pdf_files = list(documents_folder.glob("*.pdf"))

if not pdf_files:
    print("No PDF files found in documents folder.")

else:
    # Load all PDFs
    documents = load_multiple_pdfs(
        [str(pdf) for pdf in pdf_files]
    )

    print("\n========== SAMPLE EXTRACTED DATA ==========")

    for document in documents[:5]:

        print("\nSource:", document.metadata["source"])
        print("Page:", document.metadata["page_number"])

        print("Text:")
        print(document.page_content[:300])

        print("-" * 50)
