"""Isolated endpoint checks that do not connect to MongoDB or Chroma."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.dependencies import get_current_user
from app.routes import document_routes
from app.services import deletion_service
from app.services import version_service


USER = {
    "_id": "test-user",
    "email": "student@example.edu",
    "role": "student",
    "university_id": "UNI001",
    "college_id": "COL001",
    "department_id": "DEPT001",
}
DOCUMENT_ID = "65a000000000000000000001"
PDF_BYTES = b"%PDF-1.4\nCampusGPT route test\n"


class DocumentPdfEndpointTests(unittest.TestCase):
    def setUp(self):
        self.user = dict(USER)
        self.app = FastAPI()
        self.app.include_router(document_routes.router)
        self.app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)

        upload_root = Path(__file__).resolve().parent / "uploads"
        upload_root.mkdir(exist_ok=True)
        self.temp_dir = TemporaryDirectory(prefix="pdf-endpoint-test-", dir=upload_root)
        self.addCleanup(self.temp_dir.cleanup)
        self.pdf_path = Path(self.temp_dir.name) / "0123456789abcdef0123456789abcdef_test.pdf"
        self.pdf_path.write_bytes(PDF_BYTES)
        self.old_pdf_path = Path(self.temp_dir.name) / "old-version.pdf"
        self.old_pdf_path.write_bytes(b"%PDF-1.3\nOld version\n")

    def make_document(self, path, **overrides):
        document = {
            "_id": DOCUMENT_ID,
            "title": "Test policy",
            "university_id": USER["university_id"],
            "college_id": USER["college_id"],
            "department_id": USER["department_id"],
            "document_status": "active",
            "active_version": 2,
            "versions": [
                {"version": 1, "status": "archived", "file_path": str(path)},
                {"version": 2, "status": "active", "file_path": str(path)},
            ],
        }
        document.update(overrides)
        return document

    def test_view_and_download_return_active_pdf_with_correct_disposition(self):
        document = self.make_document(self.pdf_path)
        document["versions"][0]["file_path"] = str(self.old_pdf_path)
        with patch.object(document_routes, "get_document_by_id", return_value=document):
            view = self.client.get(f"/api/documents/{DOCUMENT_ID}/pdf")
            download = self.client.get(f"/api/documents/{DOCUMENT_ID}/download")

        self.assertEqual(view.status_code, 200)
        self.assertEqual(view.headers["content-type"], "application/pdf")
        self.assertTrue(view.headers["content-disposition"].startswith("inline;"))
        self.assertTrue(view.content.startswith(b"%PDF-"))
        self.assertIn(b"CampusGPT route test", view.content)
        self.assertNotIn(b"Old version", view.content)
        self.assertNotIn(str(self.pdf_path), view.text)
        self.assertEqual(download.status_code, 200)
        self.assertTrue(download.headers["content-disposition"].startswith("attachment;"))
        self.assertIn("test.pdf", download.headers["content-disposition"])

    def test_invalid_and_missing_document_ids_return_404(self):
        with patch.object(document_routes, "get_document_by_id", return_value=None):
            for document_id in ("invalid", "65a000000000000000000099"):
                with self.subTest(document_id=document_id):
                    response = self.client.get(f"/api/documents/{document_id}/pdf")
                    self.assertEqual(response.status_code, 404)

    def test_pdf_endpoints_require_authentication(self):
        self.app.dependency_overrides.clear()
        response = self.client.get(f"/api/documents/{DOCUMENT_ID}/pdf")
        self.assertIn(response.status_code, (401, 403))

    def test_cross_organization_and_inactive_documents_are_not_served(self):
        foreign = self.make_document(self.pdf_path, department_id="OTHER-DEPT")
        with patch.object(document_routes, "get_document_by_id", return_value=foreign):
            response = self.client.get(f"/api/documents/{DOCUMENT_ID}/pdf")
        self.assertEqual(response.status_code, 404)

        inactive = self.make_document(self.pdf_path, document_status="deleting")
        with patch.object(document_routes, "get_document_by_id", return_value=inactive):
            response = self.client.get(f"/api/documents/{DOCUMENT_ID}/download")
        self.assertEqual(response.status_code, 404)

    def test_missing_and_outside_storage_files_are_not_served(self):
        missing = self.make_document(self.pdf_path.with_name("missing.pdf"))
        with patch.object(document_routes, "get_document_by_id", return_value=missing):
            response = self.client.get(f"/api/documents/{DOCUMENT_ID}/pdf")
        self.assertEqual(response.status_code, 404)

        outside = self.make_document(Path(__file__).resolve())
        with patch.object(document_routes, "get_document_by_id", return_value=outside):
            response = self.client.get(f"/api/documents/{DOCUMENT_ID}/pdf")
        self.assertEqual(response.status_code, 404)

    def test_version_history_is_organization_scoped(self):
        foreign = self.make_document(self.pdf_path, department_id="OTHER-DEPT")
        with patch.object(document_routes, "get_document_by_id", return_value=foreign):
            response = self.client.get(f"/api/documents/{DOCUMENT_ID}/versions")
        self.assertEqual(response.status_code, 404)

    def test_upload_requires_admin_and_does_not_return_storage_path(self):
        payload = {"title": "Test", "category": "Policy", "academic_year": "2026-2027"}
        files = {"file": ("test.pdf", PDF_BYTES, "application/pdf")}
        denied = self.client.post("/api/documents/upload", data=payload, files=files)
        self.assertEqual(denied.status_code, 403)

        self.user["role"] = "admin"
        with patch.object(document_routes, "save_pdf", new=AsyncMock(return_value="uploads/test.pdf")), patch.object(
            document_routes, "ingest_document", return_value=DOCUMENT_ID
        ):
            uploaded = self.client.post("/api/documents/upload", data=payload, files=files)

        self.assertEqual(uploaded.status_code, 200)
        self.assertEqual(
            uploaded.json(),
            {"message": "Document uploaded successfully!", "document_id": DOCUMENT_ID},
        )
        self.assertNotIn("file_path", uploaded.json())

    def test_upload_rejects_a_non_pdf_payload(self):
        self.user["role"] = "admin"
        response = self.client.post(
            "/api/documents/upload",
            data={"title": "Bad file", "category": "Policy", "academic_year": "2026-2027"},
            files={"file": ("fake.pdf", b"not a PDF", "application/pdf")},
        )
        self.assertEqual(response.status_code, 400)

    def test_delete_route_is_admin_only_and_organization_scoped(self):
        document = self.make_document(self.pdf_path)
        with patch.object(document_routes, "get_document_by_id", return_value=document), patch.object(
            document_routes, "delete_document_completely", return_value={"deleted_vectors": 2}
        ) as delete:
            denied = self.client.delete(f"/api/documents/{DOCUMENT_ID}")
            self.assertEqual(denied.status_code, 403)
            delete.assert_not_called()

            self.user["role"] = "admin"
            document["department_id"] = "OTHER-DEPT"
            foreign = self.client.delete(f"/api/documents/{DOCUMENT_ID}")
            self.assertEqual(foreign.status_code, 404)
            delete.assert_not_called()

            document["department_id"] = USER["department_id"]
            removed = self.client.delete(f"/api/documents/{DOCUMENT_ID}")
            self.assertEqual(removed.status_code, 200)
            delete.assert_called_once_with(DOCUMENT_ID)

    def test_version_upload_requires_admin_and_matching_organization(self):
        document = self.make_document(self.pdf_path)
        with patch.object(document_routes, "get_document_by_id", return_value=document):
            denied = self.client.post(
                f"/api/documents/{DOCUMENT_ID}/versions",
                files={"file": ("replacement.pdf", PDF_BYTES, "application/pdf")},
            )
            self.assertEqual(denied.status_code, 403)

        self.user["role"] = "admin"
        foreign = self.make_document(self.pdf_path, department_id="OTHER-DEPT")
        with patch.object(document_routes, "get_document_by_id", return_value=foreign):
            denied_foreign = self.client.post(
                f"/api/documents/{DOCUMENT_ID}/versions",
                files={"file": ("replacement.pdf", PDF_BYTES, "application/pdf")},
            )
        self.assertEqual(denied_foreign.status_code, 404)

    def test_version_upload_passes_selected_academic_year_to_service(self):
        self.user["role"] = "admin"
        document = self.make_document(self.pdf_path)
        real_path = Path
        with TemporaryDirectory(prefix="version-route-test-") as folder:
            staging_path = real_path(folder)

            def controlled_path(value):
                return staging_path if str(value) == "staging" else real_path(value)

            with patch.object(document_routes, "get_document_by_id", return_value=document), patch.object(
                document_routes, "Path", side_effect=controlled_path
            ), patch.object(
                document_routes, "uuid4", return_value=SimpleNamespace(hex="0123456789abcdef")
            ), patch.object(
                document_routes, "update_document_version", return_value={"active_version": 3}
            ) as update_version:
                response = self.client.post(
                    f"/api/documents/{DOCUMENT_ID}/versions",
                    data={"academic_year": "2028-2029"},
                    files={"file": ("replacement.pdf", PDF_BYTES, "application/pdf")},
                )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"active_version": 3})
        self.assertEqual(update_version.call_args.kwargs["academic_year"], "2028-2029")


class DocumentDeletionServiceTests(unittest.TestCase):
    def test_deletion_removes_vectors_and_version_files_before_record(self):
        upload_root = Path(__file__).resolve().parent / "uploads"
        upload_root.mkdir(exist_ok=True)
        with TemporaryDirectory(prefix="pdf-delete-test-", dir=upload_root) as folder:
            pdf_path = Path(folder) / "record.pdf"
            pdf_path.write_bytes(PDF_BYTES)

            class Documents:
                def __init__(self):
                    self.deleted = False
                    self.status_updates = []

                def find_one(self, _query):
                    return {"versions": [{"file_path": str(pdf_path)}]}

                def update_one(self, _query, update):
                    self.status_updates.append(update["$set"]["document_status"])

                def delete_one(self, _query):
                    self.deleted = True

            class Database:
                def __init__(self):
                    self.documents = Documents()

            database = Database()
            with patch.object(deletion_service, "get_database", return_value=database), patch.object(
                deletion_service, "get_embedding_model", return_value=object()
            ), patch.object(deletion_service, "delete_document_vectors", return_value=3) as delete_vectors:
                result = deletion_service.delete_document_completely(DOCUMENT_ID)

            self.assertEqual(result["deleted_vectors"], 3)
            self.assertFalse(pdf_path.exists())
            self.assertTrue(database.documents.deleted)
            self.assertEqual(database.documents.status_updates, ["deleting"])
            delete_vectors.assert_called_once()


class DocumentVersionServiceTests(unittest.TestCase):
    def test_successful_version_update_archives_previous_version(self):
        active_document = {
            "_id": DOCUMENT_ID,
            "document_status": "active",
            "active_version": 1,
            "university_id": USER["university_id"],
            "college_id": USER["college_id"],
            "department_id": USER["department_id"],
            "category": "Policy",
            "academic_year": "2026-2027",
            "versions": [
                {"version": 1, "status": "active", "file_path": "uploads/old.pdf"}
            ],
        }

        class Documents:
            def __init__(self):
                self.update = None

            def find_one(self, _query):
                return active_document

            def update_one(self, _query, update):
                self.update = update
                return SimpleNamespace(modified_count=1)

        database = SimpleNamespace(documents=Documents())
        vector_store = SimpleNamespace(
            get=lambda **_kwargs: {
                "ids": ["old-chunk"],
                "metadatas": [{"status": "active", "version": 1}],
            },
            _collection=SimpleNamespace(update=Mock()),
            delete=Mock(),
        )
        with patch.object(version_service, "get_database", return_value=database), patch.object(
            version_service, "get_embedding_model", return_value=object()
        ), patch.object(version_service, "load_vector_store", return_value=vector_store), patch.object(
            version_service, "load_single_pdf", return_value=[object()]
        ), patch.object(version_service, "split_documents", return_value=[object()]), patch.object(
            version_service, "create_vector_store"
        ) as create_vectors:
            result = version_service.update_document_version(
                DOCUMENT_ID,
                "staging/new-version.pdf",
                "admin@example.edu",
                academic_year="2027-2028",
            )

        self.assertEqual(result["active_version"], 2)
        self.assertEqual(result["archived_chunks"], 1)
        updated_versions = database.documents.update["$set"]["versions"]
        self.assertEqual([item["status"] for item in updated_versions], ["archived", "active"])
        self.assertEqual(updated_versions[1]["version"], 2)
        self.assertEqual(updated_versions[1]["uploaded_by"], "admin@example.edu")
        self.assertEqual(database.documents.update["$set"]["academic_year"], "2027-2028")
        self.assertEqual(create_vectors.call_args.kwargs["academic_year"], "2027-2028")
        vector_store._collection.update.assert_called_once()


if __name__ == "__main__":
    unittest.main()
