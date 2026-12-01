
from typing import List

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter


def split_documents(
    documents: List[Document],
    chunk_size: int = 300,
    chunk_overlap: int = 50
) -> List[Document]:

    """
    Split loaded university documents into smaller chunks.
    Original metadata is preserved.
    """

    if not documents:
        raise ValueError("No documents provided for splitting.")

    if chunk_overlap >= chunk_size:
        raise ValueError(
            "chunk_overlap must be smaller than chunk_size."
        )

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len,
        separators=["\n\n", "\n", ". ", " ", ""]
    )

    chunks = splitter.split_documents(documents)

    print("\n========== TEXT SPLITTING SUMMARY ==========")

    print("Original pages:", len(documents))
    print("Total chunks:", len(chunks))
    print("Chunk size:", chunk_size)
    print("Chunk overlap:", chunk_overlap)

    return chunks
