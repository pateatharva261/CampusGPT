
from pathlib import Path
from typing import List

from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document


def load_single_pdf(file_path: str) -> List[Document]:
    """
    Load a single PDF and return page-wise LangChain Documents.
    """

    pdf_path = Path(file_path)

    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError("Only PDF files are supported.")

    loader = PyPDFLoader(str(pdf_path))
    documents = loader.load()

    # Add consistent source metadata
    for document in documents:
        document.metadata["source"] = pdf_path.name
        document.metadata["file_path"] = str(pdf_path.resolve())
        document.metadata["page_number"] = (
            document.metadata.get("page", 0) + 1
        )

    print(f"Loaded: {pdf_path.name}")
    print(f"Pages: {len(documents)}")

    return documents


def load_multiple_pdfs(file_paths: List[str]) -> List[Document]:
    """
    Load multiple PDFs and combine their page-wise Documents.
    """

    all_documents = []

    for file_path in file_paths:
        documents = load_single_pdf(file_path)
        all_documents.extend(documents)

    print("\n========== LOADING SUMMARY ==========")
    print("Total PDFs:", len(file_paths))
    print("Total Pages:", len(all_documents))

    return all_documents
