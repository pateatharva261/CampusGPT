"""Regression tests for multi-PDF archiving and MongoDB active_doc_ids filtering.

These tests use real PyMuPDF PDFs and a real disposable persistent ChromaDB
index with deterministic local embeddings and an in-memory async MongoDB
double so they run offline without external API or daemon dependencies.
"""

from __future__ import annotations

import asyncio
import json
import math
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from bson import ObjectId

from app.api import college_admin, student as student_api
from app.core.models import DocumentStatusChange, StudentQuery
from app.rag import ingestion, retriever as rag


def make_pdf(text: str) -> bytes:
    with rag.fitz.open() as document:
        document.new_page()
        document.new_page().insert_text((40, 50), text)
        return document.tobytes()


def deterministic_embeddings(texts: list[str], *, task: str = "retrieval.passage") -> list[list[float]]:
    """Produce bag-of-keywords unit vectors padded to EMBEDDING_DIMENSIONS."""
    vocab = (
        "placement", "15", "companies", "unlock", "opportunities", "training",
        "attendance", "hostel", "curfew", "registration", "deadline", "march",
        "policy", "student", "fails", "selected", "counseling",
    )
    dim = max(ingestion.EMBEDDING_DIMENSIONS, len(vocab))
    vectors = []
    for text in texts:
        lower = text.lower()
        vec = [float(lower.count(word)) for word in vocab]
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        unit = [v / norm for v in vec]
        if len(unit) < dim:
            unit.extend([0.0] * (dim - len(unit)))
        vectors.append(unit)
    return vectors


class _FakeCursor:
    def __init__(self, rows: list[dict]):
        self._rows = list(rows)

    def __aiter__(self):
        self._iter = iter(self._rows)
        return self

    async def __anext__(self):
        try:
            return next(self._iter)
        except StopIteration:
            raise StopAsyncIteration


class _FakeDocumentsCollection:
    def __init__(self):
        self.rows: list[dict] = []

    def _matches(self, row: dict, query: dict) -> bool:
        for key, expected in query.items():
            actual = row.get(key)
            if isinstance(expected, dict) and "$in" in expected:
                if actual not in expected["$in"]:
                    return False
            elif actual != expected:
                return False
        return True

    def find(self, query: dict, projection: dict | None = None) -> _FakeCursor:
        matched = []
        for row in self.rows:
            if self._matches(row, query):
                if projection:
                    item = {"_id": row["_id"]}
                    for field, include in projection.items():
                        if include and field in row:
                            item[field] = row[field]
                    matched.append(item)
                else:
                    matched.append(dict(row))
        return _FakeCursor(matched)

    async def find_one(self, query: dict, projection: dict | None = None) -> dict | None:
        async for row in self.find(query, projection):
            return row
        return None

    async def insert_one(self, document: dict):
        self.rows.append(dict(document))
        return SimpleNamespace(inserted_id=document["_id"])

    async def update_one(self, query: dict, update: dict):
        for row in self.rows:
            if self._matches(row, query):
                row.update(update.get("$set", {}))
                return SimpleNamespace(matched_count=1)
        return SimpleNamespace(matched_count=0)


class ArchiveRetrievalRegressionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.tmp.name)
        self.patches = [
            patch.object(college_admin, "UPLOAD_ROOT", self.root / "uploads"),
            patch.object(ingestion, "DB_PATH", self.root / "chroma"),
            patch.object(ingestion, "get_embeddings_sync", side_effect=deterministic_embeddings),
            patch.object(rag, "get_embeddings_sync", side_effect=deterministic_embeddings),
        ]
        for p in self.patches:
            p.start()
        ingestion._collection.cache_clear()
        ingestion._client.cache_clear()
        self.db = SimpleNamespace(documents=_FakeDocumentsCollection())
        self.admin = {"college_id": "06146", "admin_id": str(ObjectId()), "role": "college_admin"}
        self.student = {
            "_id": ObjectId(),
            "college_id": "06146",
            "department": "Computer Engineering",
            "role": "student",
        }
        self.request = SimpleNamespace(
            app=SimpleNamespace(state=SimpleNamespace(status_lock=asyncio.Lock()))
        )

    def tearDown(self):
        ingestion._collection.cache_clear()
        if ingestion._client.cache_info().currsize:
            client = ingestion._client()
            if hasattr(client, "close"):
                client.close()
        ingestion._client.cache_clear()
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    async def _ingest_document(self, filename: str, text: str, *, department: str = "Computer Engineering", year: str = "BE") -> str:
        oid = ObjectId()
        doc_id = str(oid)
        directory = college_admin.upload_directory(self.admin["college_id"])
        directory.mkdir(parents=True, exist_ok=True)
        pdf_path = directory / f"{doc_id}.pdf"
        pdf_path.write_bytes(make_pdf(text))
        count = ingestion.ingest_pdf(
            pdf_path,
            self.admin["college_id"],
            department,
            year,
            doc_id=doc_id,
            filename=filename,
        )
        now = datetime.now(timezone.utc)
        await self.db.documents.insert_one({
            "_id": oid,
            "college_id": self.admin["college_id"],
            "filename": filename,
            "department": ingestion.normalize(department),
            "academic_year": ingestion.normalize(year),
            "uploaded_by": self.admin["admin_id"],
            "stage": "indexed",
            "status": "active",
            "chunk_count": count,
            "created_at": now,
            "updated_at": now,
        })
        return doc_id

    def test_archiving_one_pdf_preserves_second_active_pdf_retrieval(self):
        async def scenario():
            doc_a = await self._ingest_document(
                "Placement Policy.pdf",
                "Hostel curfew starts at 10 PM for all residents.",
            )
            doc_b = await self._ingest_document(
                "Placement Policy (1).pdf",
                "If a student fails to get selected in their first 15 companies, "
                "they must complete placement counseling and training to unlock more opportunities.",
            )

            # Archive Document A via the real college_admin status handler.
            updated = await college_admin.change_status(
                self.request,
                doc_a,
                DocumentStatusChange(status="archived"),
                self.admin,
                self.db,
            )
            self.assertEqual(updated["status"], "archived")

            # Verify ChromaDB metadata was updated ONLY for Document A and untouched for Document B.
            col = ingestion._collection()
            meta_a = col.get(where={"doc_id": {"$eq": doc_a}}, include=["metadatas"])["metadatas"]
            meta_b = col.get(where={"doc_id": {"$eq": doc_b}}, include=["metadatas"])["metadatas"]
            self.assertTrue(meta_a)
            self.assertTrue(meta_b)
            self.assertEqual({m["status"] for m in meta_a}, {"archived"})
            self.assertEqual({m["status"] for m in meta_b}, {"active"})
            self.assertEqual({m["filename"] for m in meta_b}, {"Placement Policy (1).pdf"})

            # Query about Document B should still retrieve passages and answer cleanly.
            question = (
                "What happens if a student fails to get selected in their first 15 companies? "
                "How can they unlock more opportunities?"
            )
            with self.assertLogs("app.rag.retriever", level="INFO") as logs:
                sources = await student_api._sources(self.db, StudentQuery(question=question), self.student)
            self.assertEqual(len(sources), 1)
            self.assertEqual(sources[0].metadata["doc_id"], doc_b)
            self.assertEqual(sources[0].metadata["filename"], "Placement Policy (1).pdf")
            self.assertTrue(any(doc_b in line and "top_scores=" in line for line in logs.output))

            with patch.object(rag, "ChatGroq") as groq:
                groq.return_value.bind.return_value.invoke.return_value.content = json.dumps({
                    "claims": [{
                        "answer": "They must complete placement counseling and training to unlock more opportunities.",
                        "evidence": [1],
                    }]
                })
                answer, citations = rag.generate_answer(question, sources)
            self.assertIn("placement counseling and training", answer)
            self.assertEqual(len(citations), 1)
            self.assertEqual(citations[0]["doc_id"], doc_b)
            self.assertEqual(citations[0]["filename"], "Placement Policy (1).pdf")

            # Query about archived Document A returns 0 passages.
            archived_sources = await student_api._sources(
                self.db, StudentQuery(question="When does hostel curfew start?"), self.student
            )
            self.assertEqual(archived_sources, [])

        asyncio.run(scenario())

    def test_mongodb_active_doc_ids_overrides_missing_chroma_status_key(self):
        async def scenario():
            doc_a = await self._ingest_document("Old.pdf", "Hostel curfew policy.")
            doc_b = await self._ingest_document(
                "Active.pdf",
                "Course registration deadline is March 12.",
            )
            # Simulate legacy ChromaDB chunk for doc_b missing the 'status' metadata key.
            col = ingestion._collection()
            existing = col.get(where={"doc_id": {"$eq": doc_b}}, include=["documents", "embeddings", "metadatas"])
            col.delete(ids=existing["ids"])
            legacy_meta = {k: v for k, v in existing["metadatas"][0].items() if k != "status"}
            col.add(
                ids=existing["ids"],
                documents=existing["documents"],
                embeddings=existing["embeddings"],
                metadatas=[legacy_meta],
            )
            # Archive doc_a; MongoDB still has doc_b as active.
            await college_admin.change_status(
                self.request, doc_a, DocumentStatusChange(status="archived"), self.admin, self.db
            )
            sources = await student_api._sources(
                self.db, StudentQuery(question="When is the registration deadline?"), self.student
            )
            self.assertEqual(len(sources), 1)
            self.assertEqual(sources[0].metadata["doc_id"], doc_b)

            # Archive doc_b too -> MongoDB has 0 active docs, so embedding API is NOT called.
            await self.db.documents.update_one({"_id": ObjectId(doc_b)}, {"$set": {"status": "archived"}})
            with patch.object(rag, "get_embeddings_sync") as embed_mock:
                empty = await student_api._sources(
                    self.db, StudentQuery(question="When is the registration deadline?"), self.student
                )
            self.assertEqual(empty, [])
            embed_mock.assert_not_called()

        asyncio.run(scenario())

    def test_department_whitespace_normalization_and_empty_expected_count_archive(self):
        async def scenario():
            doc_id = await self._ingest_document(
                "Placement.pdf",
                "Students unlock more placement opportunities after training.",
                department="  Computer   Engineering  ",
            )
            noisy_student = {**self.student, "department": "Computer\u00a0  Engineering "}
            sources = await student_api._sources(
                self.db, StudentQuery(question="How to unlock placement opportunities?"), noisy_student
            )
            self.assertEqual(len(sources), 1)
            self.assertEqual(sources[0].metadata["doc_id"], doc_id)

            # Archiving with expected_count=0 must not call Chroma get(ids=[]).
            ingestion.set_document_status("06146", str(ObjectId()), "archived", 0)

        asyncio.run(scenario())


class ArchiveEndToEndHttpTests(unittest.TestCase):
    """Full HTTP integration test using FastAPI, MongoDB, PyMuPDF and ChromaDB."""

    def test_upload_two_pdfs_archive_one_and_query_second_over_http(self):
        from tests.test_college_admin import LocalCollegeApp

        class _IsolatedApp(LocalCollegeApp):
            pass

        _IsolatedApp.setUpClass()
        try:
            student_user = {
                "name": "Asha",
                "department": "Computer Engineering",
                "email": f"asha@{_IsolatedApp.domains['06146']}",
                "college_id": "06146",
            }
            _IsolatedApp.db.students.insert_one(student_user)
            student_headers = _IsolatedApp.token(student_user, "student")
            admin_headers = _IsolatedApp.admins["06146"]

            with patch.object(ingestion, "get_embeddings_sync", side_effect=deterministic_embeddings), \
                    patch.object(rag, "get_embeddings_sync", side_effect=deterministic_embeddings):
                res_a = _IsolatedApp.api.post(
                    "/api/documents/upload",
                    headers=admin_headers,
                    data={"department": "Computer Engineering", "academic_year": "BE"},
                    files={"file": ("Placement Policy.pdf", make_pdf("Hostel curfew begins at 10 PM."), "application/pdf")},
                )
                self.assertEqual(res_a.status_code, 202)
                doc_a = res_a.json()["doc_id"]

                res_b = _IsolatedApp.api.post(
                    "/api/documents/upload",
                    headers=admin_headers,
                    data={"department": "Computer Engineering", "academic_year": "BE"},
                    files={
                        "file": (
                            "Placement Policy (1).pdf",
                            make_pdf(
                                "If a student fails to get selected in their first 15 companies, "
                                "they must attend placement counseling and training to unlock more opportunities."
                            ),
                            "application/pdf",
                        )
                    },
                )
                self.assertEqual(res_b.status_code, 202)
                doc_b = res_b.json()["doc_id"]

                archive_res = _IsolatedApp.api.patch(
                    f"/api/admin/documents/{doc_a}/status",
                    headers=admin_headers,
                    json={"status": "archived"},
                )
                self.assertEqual(archive_res.status_code, 200)
                self.assertEqual(archive_res.json()["status"], "archived")

                question = (
                    "What happens if a student fails to get selected in their first 15 companies? "
                    "How can they unlock more opportunities?"
                )
                with patch.object(rag, "ChatGroq") as groq:
                    groq.return_value.bind.return_value.invoke.return_value.content = json.dumps({
                        "claims": [{
                            "answer": "They must attend placement counseling and training to unlock more opportunities.",
                            "evidence": [1],
                        }]
                    })
                    query_res = _IsolatedApp.api.post(
                        "/api/student/query",
                        headers=student_headers,
                        json={"question": question},
                    )
                self.assertEqual(query_res.status_code, 200)
                events = [
                    json.loads(block.removeprefix("data: "))
                    for block in query_res.text.strip().split("\n\n")
                ]
                self.assertGreaterEqual(events[1]["sources_found"], 1)
                final = events[-1]
                self.assertEqual(final["step"], "final")
                self.assertIn("placement counseling and training", final["answer"])
                self.assertEqual([s["doc_id"] for s in final["sources"]], [doc_b])
                self.assertEqual([s["filename"] for s in final["sources"]], ["Placement Policy (1).pdf"])
        finally:
            _IsolatedApp.doClassCleanups()


if __name__ == "__main__":
    unittest.main()
