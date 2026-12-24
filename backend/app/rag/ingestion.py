"""PDF ingestion, remote Jina embeddings and persistent Chroma storage."""

from __future__ import annotations

import asyncio
import json
import math
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

import httpx
import pymupdf as fitz

from ..core.academic_catalog import ALL_YEARS, normalize
from ..core.config import embedding_api_settings, setting, storage_path

DB_PATH = storage_path("CHROMA_PERSIST_DIR", "./chroma_db")
_pdf_lock = Lock()
EMBEDDING_MODEL = setting("EMBEDDING_MODEL", "jina-embeddings-v3")
EMBEDDING_DIMENSIONS = int(setting("EMBEDDING_DIMENSIONS", "1024"))
_MODEL_COLLECTION_ID = EMBEDDING_MODEL.replace("/", "_").replace("-", "_")
COLLECTION = f"campus_{_MODEL_COLLECTION_ID}_{EMBEDDING_DIMENSIONS}_cosine_v1"
EMBEDDING_BATCH_SIZE = 64
EmbeddingTask = Literal["retrieval.query", "retrieval.passage"]


class EmbeddingAPIError(RuntimeError):
    """The embedding provider could not return valid vectors."""


@lru_cache(maxsize=1)
def _client():
    import chromadb

    return chromadb.PersistentClient(path=str(DB_PATH))


@lru_cache(maxsize=1)
def _collection():
    # Supplying precomputed vectors and disabling Chroma's default embedding
    # function keeps torch/ONNX model loading out of the API process.
    return _client().get_or_create_collection(
        name=COLLECTION,
        embedding_function=None,
        metadata={"hnsw:space": "cosine"},
    )


# Compatibility alias for older maintenance scripts and tests (shares lru_cache).
_store = _collection


@lru_cache(maxsize=1)
def _splitter():
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    # About the same text size as the old 220-token MiniLM chunks, without a
    # local tokenizer or transformers dependency.
    return RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=120)


async def get_embeddings(
    texts: list[str], *, task: EmbeddingTask = "retrieval.passage"
) -> list[list[float]]:
    """Fetch Jina v3 vectors in bounded batches with strict response checks."""
    if not texts:
        return []
    if task not in ("retrieval.query", "retrieval.passage"):
        raise ValueError("Unsupported embedding task.")
    if any(not isinstance(text, str) or not text.strip() for text in texts):
        raise ValueError("Embedding inputs must be non-empty strings.")

    api_key, api_url, model, dimensions = embedding_api_settings()
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    vectors: list[list[float]] = []

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(45.0, connect=10.0), follow_redirects=False
    ) as client:
        for start in range(0, len(texts), EMBEDDING_BATCH_SIZE):
            batch = texts[start:start + EMBEDDING_BATCH_SIZE]
            try:
                response = await client.post(
                    api_url,
                    headers=headers,
                    json={"model": model, "task": task, "input": batch, "dimensions": dimensions},
                )
                response.raise_for_status()
            except httpx.TimeoutException as exc:
                raise EmbeddingAPIError("Embedding API request timed out.") from exc
            except httpx.HTTPStatusError as exc:
                raise EmbeddingAPIError(
                    f"Embedding API request failed with HTTP {exc.response.status_code}."
                ) from exc
            except httpx.RequestError as exc:
                raise EmbeddingAPIError("Could not connect to the embedding API.") from exc

            try:
                rows = response.json()["data"]
                if not isinstance(rows, list) or len(rows) != len(batch):
                    raise ValueError("Unexpected embedding count.")
                ordered: list[list[float] | None] = [None] * len(batch)
                for fallback_index, row in enumerate(rows):
                    index = row.get("index", fallback_index)
                    vector = [float(value) for value in row["embedding"]]
                    if (
                        type(index) is not int
                        or index < 0
                        or index >= len(batch)
                        or len(vector) != dimensions
                        or not all(math.isfinite(value) for value in vector)
                        or ordered[index] is not None
                    ):
                        raise ValueError("Invalid embedding vector.")
                    ordered[index] = vector
                if any(vector is None for vector in ordered):
                    raise ValueError("Embedding response omitted an input.")
                vectors.extend(vector for vector in ordered if vector is not None)
            except (KeyError, TypeError, ValueError) as exc:
                raise EmbeddingAPIError("Embedding API returned an invalid response.") from exc

    return vectors


def get_embeddings_sync(
    texts: list[str], *, task: EmbeddingTask = "retrieval.passage"
) -> list[list[float]]:
    """Bridge the async HTTP helper for synchronous RAG entry points."""
    coroutine = get_embeddings(texts, task=task)
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coroutine)

    # In normal FastAPI paths ingestion/retrieval already runs in a worker
    # thread. This fallback also supports callers inside an active event loop.
    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(asyncio.run, coroutine).result()


def _required(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string.")
    return value.strip()


def _normalized_label(value: str, name: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a non-empty string.")
    cleaned = normalize(value)
    if not cleaned:
        raise ValueError(f"{name} must be a non-empty string.")
    return cleaned


def _document_filter(college_id: str, doc_id: str) -> dict:
    return {
        "$and": [
            {"college_id": {"$eq": _required(college_id, "college_id")}},
            {"doc_id": {"$eq": _required(str(doc_id), "doc_id")}},
        ]
    }


def set_document_status(college_id: str, doc_id: str, status: str, expected_count: int) -> None:
    """Change visibility while preserving each chunk's tenant and citation metadata."""
    if status not in ("active", "archived"):
        raise ValueError("Invalid document status.")
    college_id = _required(college_id, "college_id")
    doc_id = _required(str(doc_id), "doc_id")
    collection = _collection()
    records = collection.get(
        where=_document_filter(college_id, doc_id), include=["metadatas"]
    )
    raw_ids = records.get("ids") or []
    raw_metadatas = records.get("metadatas") or []
    matched = [
        (chunk_id, meta)
        for chunk_id, meta in zip(raw_ids, raw_metadatas)
        if isinstance(meta, dict)
        and meta.get("college_id") == college_id
        and str(meta.get("doc_id")) == doc_id
    ]
    ids = [chunk_id for chunk_id, _ in matched]
    metadatas = [meta for _, meta in matched]
    if not ids or len(ids) != expected_count:
        if status == "archived":
            # Render's local Chroma data can be absent after a restart while the
            # Mongo document record remains. Remove any partial chunks for this
            # exact doc_id so none can remain visible to student queries.
            to_delete = set(ids)
            if expected_count > 0:
                deterministic_ids = [
                    f"{college_id}:{doc_id}:{index}" for index in range(expected_count)
                ]
                existing_ids = collection.get(ids=deterministic_ids, include=[])["ids"]
                to_delete.update(existing_ids)
            if to_delete:
                collection.delete(ids=sorted(to_delete))
            return
        raise RuntimeError(
            "The local index is missing document chunks; re-upload the PDF before restoring it."
        )
    batch_size = _client().get_max_batch_size()
    for start in range(0, len(ids), batch_size):
        end = start + batch_size
        batch_ids = ids[start:end]
        batch_metadatas = metadatas[start:end]
        collection.update(
            ids=batch_ids,
            metadatas=[
                {**metadata, "doc_id": doc_id, "status": status}
                for metadata in batch_metadatas
            ],
        )


def discard_document(college_id: str, doc_id: str) -> None:
    """Remove any partially written chunks from a failed API upload."""
    collection = _collection()
    collection.delete(where=_document_filter(college_id, str(doc_id)))


def ingest_pdf(
    pdf_path: str | Path,
    college_id: str,
    department: str,
    academic_year: str,
    *,
    doc_id: str | None = None,
    filename: str | None = None,
    on_stage: Callable[[str], None] | None = None,
) -> int:
    """Index one PDF using provider-computed vectors and explicit Chroma data."""
    college_id = _required(college_id, "college_id")
    department = _normalized_label(department, "department")
    academic_year = _normalized_label(academic_year, "academic_year")
    if academic_year.casefold() == ALL_YEARS.casefold():
        raise ValueError("Select a specific academic year.")
    path = Path(pdf_path)
    doc_id_str = _required(str(doc_id), "doc_id") if doc_id is not None else None
    metadata = {
        "college_id": college_id,
        "department": department,
        "academic_year": academic_year,
        "filename": filename or path.name,
    }
    file_id = doc_id_str or str(uuid5(NAMESPACE_URL, json.dumps(metadata, sort_keys=True)))
    if doc_id_str:
        metadata["doc_id"] = doc_id_str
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
        page_meta = dict(
            metadata,
            file_id=file_id,
            status="indexing" if doc_id_str else "active",
            page_number=page_number,
        )
        chunks.extend(_splitter().create_documents([text], metadatas=[page_meta]))
    if not chunks:
        raise ValueError("No indexable text in the PDF.")

    if on_stage:
        on_stage("embedding")
    texts = [chunk.page_content for chunk in chunks]
    embeddings = get_embeddings_sync(texts, task="retrieval.passage")
    collection = _collection()
    where = {"$and": [{"college_id": {"$eq": college_id}}, {"file_id": {"$eq": file_id}}]}
    previous = collection.get(where=where, include=[])["ids"]
    if previous:
        collection.delete(ids=previous)

    ids = [f"{college_id}:{file_id}:{index}" for index in range(len(chunks))]
    batch_size = min(_client().get_max_batch_size(), 128)
    for start in range(0, len(chunks), batch_size):
        end = start + batch_size
        collection.add(
            ids=ids[start:end],
            documents=texts[start:end],
            metadatas=[chunk.metadata for chunk in chunks[start:end]],
            embeddings=embeddings[start:end],
        )
    if doc_id_str:
        set_document_status(college_id, doc_id_str, "active", len(chunks))
    return len(chunks)
