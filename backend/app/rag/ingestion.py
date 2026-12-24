"""PDF ingestion, MiniLM embeddings and persistent Chroma storage."""

from __future__ import annotations

import json
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING
from uuid import NAMESPACE_URL, uuid5

import pymupdf as fitz

from ..core.academic_catalog import ALL_YEARS
from ..core.config import storage_path

if TYPE_CHECKING:
    from langchain_chroma import Chroma
    from langchain_text_splitters import RecursiveCharacterTextSplitter

DB_PATH = storage_path("CHROMA_PERSIST_DIR", "./chroma_db")
_pdf_lock = Lock()
COLLECTION = "campus_minilm_cosine_v1"
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


@lru_cache(maxsize=1)
def _client():
    import chromadb

    return chromadb.PersistentClient(path=str(DB_PATH))


@lru_cache(maxsize=1)
def _store() -> Chroma:
    from langchain_chroma import Chroma
    from langchain_huggingface import HuggingFaceEmbeddings

    embeddings = HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL,
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True},
    )
    return Chroma(
        collection_name=COLLECTION,
        client=_client(),
        embedding_function=embeddings,
        collection_configuration={"hnsw": {"space": "cosine"}},
    )


@lru_cache(maxsize=1)
def _splitter() -> RecursiveCharacterTextSplitter:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    from transformers import AutoTokenizer

    # Leave room for special tokens within MiniLM's 256-token input limit.
    return RecursiveCharacterTextSplitter.from_huggingface_tokenizer(
        AutoTokenizer.from_pretrained(EMBEDDING_MODEL),
        chunk_size=220,
        chunk_overlap=35,
    )


def _required(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string.")
    return value.strip()


def _document_filter(college_id: str, doc_id: str) -> dict:
    return {"$and": [{"college_id": {"$eq": college_id}}, {"doc_id": {"$eq": doc_id}}]}


def set_document_status(college_id: str, doc_id: str, status: str, expected_count: int) -> None:
    """Change only Chroma metadata. Never re-embed text or recreate a missing index."""
    if status not in ("active", "archived"):
        raise ValueError("Invalid document status.")
    client = _client()
    collection = client.get_collection(COLLECTION, embedding_function=None)
    ids = collection.get(where=_document_filter(college_id, doc_id), include=[])["ids"]
    if not ids or len(ids) != expected_count:
        raise RuntimeError("The local index is missing document chunks.")
    batch_size = client.get_max_batch_size()
    for start in range(0, len(ids), batch_size):
        batch = ids[start:start + batch_size]
        collection.update(ids=batch, metadatas=[{"status": status} for _ in batch])


def discard_document(college_id: str, doc_id: str) -> None:
    """Remove any partially written chunks from a failed API upload."""
    collection = _client().get_collection(COLLECTION, embedding_function=None)
    collection.delete(where=_document_filter(college_id, doc_id))


def ingest_pdf(
    pdf_path: str | Path, college_id: str, department: str, academic_year: str,
    *, doc_id: str | None = None, filename: str | None = None,
    on_stage: Callable[[str], None] | None = None,
) -> int:
    """Index a PDF. API uploads use unique IDs, CLI re-ingests replace by filename."""
    academic_year = _required(academic_year, "academic_year")
    if academic_year.casefold() == ALL_YEARS.casefold():
        raise ValueError("Select a specific academic year.")
    path = Path(pdf_path)
    metadata = {
        "college_id": _required(college_id, "college_id"),
        "department": _required(department, "department"),
        "academic_year": academic_year,
        "filename": filename or path.name,
    }
    file_id = doc_id or str(uuid5(NAMESPACE_URL, json.dumps(metadata, sort_keys=True)))
    if doc_id:
        metadata["doc_id"] = doc_id
    if on_stage:
        on_stage("extracting")
    pages = []
    with _pdf_lock, fitz.open(path) as pdf:
        if not pdf.is_pdf or pdf.needs_pass:
            raise ValueError("Select a PDF that does not require a password.")
        for page_number, page in enumerate(pdf, start=1):
            text = page.get_text("text", sort=True).strip()
            if text:
                pages.append((page_number, text))
    if not pages:
        raise ValueError("No extractable text found. Run OCR on scanned PDFs before ingestion.")

    if on_stage:
        on_stage("chunking")
    chunks = []
    for page_number, text in pages:
        # API uploads stay invisible to retrieval until every batch is present.
        page_meta = dict(metadata, file_id=file_id, status="indexing" if doc_id else "active",
                         page_number=page_number)
        chunks.extend(_splitter().create_documents([text], metadatas=[page_meta]))
    if not chunks:
        raise ValueError("No indexable text in the PDF.")
    if on_stage:
        on_stage("embedding")
    store = _store()
    previous = store.get(where={"$and": [{"college_id": metadata["college_id"]},
                                        {"file_id": file_id}]}, include=[])["ids"]
    ids = [f"{metadata['college_id']}:{file_id}:{index}" for index in range(len(chunks))]
    # Chroma upserts by ID. Remove any leftover chunks when a PDF gets shorter.
    for start in range(0, len(chunks), 128):
        store.add_documents(chunks[start:start + 128], ids=ids[start:start + 128])
    stale = set(previous).difference(ids)
    if stale:
        store.delete(ids=list(stale))
    if doc_id:
        set_document_status(college_id, doc_id, "active", len(chunks))
    return len(chunks)
