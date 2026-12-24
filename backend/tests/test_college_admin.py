"""Local integration tests. Run with MiniLM cached or Hugging Face accessible."""

import os
import secrets
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from threading import Event
from unittest.mock import patch
from uuid import uuid4

from bson import ObjectId
from fastapi.testclient import TestClient
from pymongo import MongoClient

from app.api import college_admin
from app.rag import ingestion, retriever as rag
from app.core.academic_catalog import seed_catalogs
from app.main import app
from seed_colleges import registry
from app.core.security import issue_token


def pdf(text):
    with rag.fitz.open() as document:
        document.new_page()
        document.new_page().insert_text((40, 50), text)
        return document.tobytes()


class LocalCollegeApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        name = "campusgpt_test_" + uuid4().hex
        url = "mongodb://127.0.0.1:27017/" + name
        client = MongoClient(url, serverSelectionTimeoutMS=3000)
        cls.addClassCleanup(client.close)
        cls.db = client[name]
        cls.addClassCleanup(client.drop_database, name)
        cls.enterClassContext(patch.dict(os.environ, MONGO_URI=url, JWT_SECRET_KEY=secrets.token_hex(32),
                                        GROQ_API_KEY="local-test-only", ANONYMIZED_TELEMETRY="False"))
        cls.root = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.enterClassContext(patch.object(college_admin, "UPLOAD_ROOT", cls.root / "uploads"))
        cls.enterClassContext(patch.object(ingestion, "DB_PATH", cls.root / "chroma"))
        ingestion._client.cache_clear()
        ingestion._store.cache_clear()
        cls.addClassCleanup(cls.close_index)
        cls.api = cls.enterClassContext(TestClient(app))
        colleges = [c for c in registry() if c["college_id"] in {"06146", "06175", "06271"}]
        cls.db.colleges.insert_many(colleges)
        cls.domains = {c["college_id"]: c["allowed_email_domains"][0] for c in colleges}
        cls.api.portal.call(seed_catalogs, app.state.db, cls.domains)
        cls.admins = {}
        for college in ("06146", "06175", "pending"):
            code = "06271" if college == "pending" else college
            verified = college != "pending"
            admin = {"college_id": code, "admin_id": str(ObjectId()), "email": "admin@" + cls.domains[code],
                     "role": "college_admin", "is_sample": False, "is_verified": verified, "status": "approved" if verified else "pending",
                     "verification_status": "VERIFIED" if verified else "PENDING"}
            cls.db.college_admins.insert_one(admin)
            cls.admins[college] = cls.token(admin, "college_admin")

    @staticmethod
    def close_index():
        ingestion._store.cache_clear()
        if ingestion._client.cache_info().currsize:
            ingestion._client().close()
        ingestion._client.cache_clear()

    @staticmethod
    def token(record, role):
        token = issue_token(record, role, app.state.key).access_token
        return {"Authorization": "Bearer " + token}

    def upload(self, content, college="06146"):
        return self.api.post("/admin/upload", headers=self.admins[college],
                             data={"department": "AIML", "academic_year": "FE", "college_id": "06175"},
                             files={"file": ("guide.pdf", content, "application/pdf")})

    def status(self, doc_id, college="06146"):
        return self.api.get(f"/admin/status/{doc_id}", headers=self.admins[college])

    def update(self, doc_id, status, college="06146"):
        return self.api.patch(f"/admin/documents/{doc_id}/status", headers=self.admins[college],
                              json={"status": status})


class CollegeAdminTests(LocalCollegeApp):
    def test_permissions_and_college_reports(self):
        self.assertEqual(self.api.get("/admin/students").status_code, 401)
        self.assertEqual(self.upload(b"no", "pending").status_code, 403)
        for college in ("06146", "06175"):
            student = {"college_id": college, "name": college, "department": "AIML", "email": f"user@{self.domains[college]}",
                       "password_hash": "private"}
            self.db.students.insert_one(student)
            self.db.unanswered_queries.insert_one({"college_id": college, "question": f"Question {college}",
                                                   "created_at": datetime.now(timezone.utc)})
        for role, collection in (("student", self.db.students), ("super_admin", self.db.super_admins)):
            user = collection.find_one() or {"_id": collection.insert_one({"email": "owner@site.edu"}).inserted_id}
            self.assertEqual(self.api.get("/admin/students", headers=self.token(user, role)).status_code, 403)
        students = self.api.get("/admin/students", headers=self.admins["06146"])
        self.assertEqual([s["name"] for s in students.json()], ["06146"])
        self.assertNotIn("password", students.text)
        questions = self.api.get("/admin/unanswered-queries", headers=self.admins["06175"])
        self.assertEqual([q["question"] for q in questions.json()], ["Question 06175"])

    def test_upload_validation_and_failure(self):
        self.assertEqual(self.upload(b"not a PDF").status_code, 415)
        with patch.object(college_admin, "MAX_PDF_BYTES", 3):
            self.assertEqual(self.upload(b"%PDF-").status_code, 413)
        with self.assertLogs("app.api.college_admin", level="ERROR"):
            result = self.upload(pdf(""))
        doc_id = result.json()["doc_id"]
        status = self.status(doc_id).json()
        self.assertEqual(status["stage"], "failed")
        self.assertTrue(status["error"])
        self.assertEqual(self.update(doc_id, "active").status_code, 409)

    def test_live_ingestion_and_visibility(self):
        stages, paused, resume = [], Event(), Event()
        ingest = ingestion.ingest_pdf
        text = "Course registration closes on March 12."
        content = pdf(text)

        def observe(*args, on_stage, doc_id, **kwargs):
            def progress(stage):
                on_stage(stage)
                stages.append(self.db.documents.find_one({"_id": ObjectId(doc_id)})["stage"])
                if stage == "chunking":
                    paused.set()
                    resume.wait(20)
            return ingest(*args, doc_id=doc_id, on_stage=progress, **kwargs)

        with patch.object(ingestion, "ingest_pdf", observe), ThreadPoolExecutor(1) as pool:
            upload = pool.submit(self.upload, content)
            try:
                self.assertTrue(paused.wait(10))
                row = self.db.documents.find_one({"stage": "chunking"})
                doc_id = str(row["_id"])
                self.assertEqual(self.status(doc_id).json()["stage"], "chunking")
                self.assertEqual(self.update(doc_id, "archived").status_code, 409)
            finally:
                resume.set()
            result = upload.result()
        self.assertEqual(result.status_code, 202)
        self.assertEqual(result.json()["doc_id"], doc_id)
        self.assertEqual(stages, ["extracting", "chunking", "embedding"])
        self.assertEqual(self.status(doc_id).json()["stage"], "indexed")
        self.assertEqual((self.root / "uploads" / "06146" / f"{doc_id}.pdf").read_bytes(), content)
        self.assertEqual(self.status(doc_id, "06175").status_code, 404)
        self.assertEqual(self.update(doc_id, "archived", "06175").status_code, 404)
        self.assertEqual(self.update(doc_id, "unknown").status_code, 422)
        with patch.object(rag, "ChatGroq") as groq:
            invoke = groq.return_value.bind.return_value.invoke
            invoke.return_value.content = '{"claims":[{"answer":"March 12.","evidence":[1]}]}'
            self.assertEqual(rag.query_rag(text, "06146", "AIML"), "March 12. [guide.pdf, p. 2]")
            self.assertEqual(self.update(doc_id, "archived").json()["status"], "archived")
            self.assertEqual(self.status(doc_id).json()["status"], "archived")
            self.assertEqual(rag.query_rag(text, "06146", "AIML"), rag.NO_ANSWER)
            invoke.assert_called_once()
            self.assertEqual(self.update(doc_id, "active").json()["status"], "active")
            self.assertIn("[guide.pdf, p. 2]", rag.query_rag(text, "06146", "AIML"))
        other = self.upload(content).json()["doc_id"]
        self.assertNotEqual(other, doc_id)
        self.assertEqual(self.update(doc_id, "archived").status_code, 200)
        metadata = ingestion._store().get(where={"doc_id": other})["metadatas"]
        self.assertEqual([m["status"] for m in metadata], ["active"])
        with self.assertLogs("app.api.college_admin", level="ERROR"), patch.object(
            ingestion, "set_document_status", side_effect=RuntimeError("unavailable")
        ):
            self.assertEqual(self.update(other, "archived").status_code, 503)
        self.assertEqual(self.status(other).json()["status"], "active")


if __name__ == "__main__":
    unittest.main()
