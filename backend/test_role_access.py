"""Offline role and ownership checks for student/admin APIs."""

from types import SimpleNamespace
import unittest
from unittest.mock import patch

from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.dependencies import get_current_user
from app.routes import admin_routes, chat_routes
from app.services import chat_service, user_service


STUDENT_ID = ObjectId("65a000000000000000000001")
SESSION_ID = "65a000000000000000000002"
BASE_USER = {
    "_id": STUDENT_ID,
    "full_name": "Test User",
    "email": "test@example.edu",
    "university_id": "UNI-TEST",
    "college_id": "COL-TEST",
    "department_id": "DEPT-TEST",
    "role": "student",
    "account_status": "active",
}


class RoleAccessTests(unittest.TestCase):
    def setUp(self):
        self.user = dict(BASE_USER)
        app = FastAPI()
        app.include_router(chat_routes.router)
        app.include_router(admin_routes.router)
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_admin_cannot_use_chat_or_chat_history_endpoints(self):
        self.user["role"] = "admin"
        requests = [
            ("post", "/api/chat/ask", {"question": "test"}),
            ("get", "/api/chat/sessions", None),
            ("get", f"/api/chat/sessions/{SESSION_ID}/messages", None),
            ("patch", f"/api/chat/sessions/{SESSION_ID}", {"title": "Changed"}),
        ]
        for method, path, body in requests:
            with self.subTest(method=method, path=path):
                response = getattr(self.client, method)(path, json=body) if body else getattr(self.client, method)(path)
                self.assertEqual(response.status_code, 403)

    def test_student_can_reach_personal_chat_sessions(self):
        with patch.object(chat_routes, "get_user_chat_sessions", return_value=[]):
            response = self.client.get("/api/chat/sessions")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"total_sessions": 0, "sessions": []})

    def test_student_cannot_use_admin_user_management(self):
        response = self.client.get("/api/admin/users")
        self.assertEqual(response.status_code, 403)
        response = self.client.patch(
            f"/api/admin/users/{STUDENT_ID}/status",
            json={"active": False},
        )
        self.assertEqual(response.status_code, 403)

    def test_admin_user_list_is_scoped_and_excludes_sensitive_fields(self):
        self.user["role"] = "admin"
        records = [{
            "_id": STUDENT_ID,
            "full_name": "Student Name",
            "email": "student@example.edu",
            "role": "student",
            "account_status": "active",
            "hashed_password": "must-not-escape",
        }]
        with patch.object(admin_routes, "get_organization_students", return_value=records):
            response = self.client.get("/api/admin/users")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["total_users"], 1)
        self.assertEqual(payload["users"][0]["role"], "student")
        self.assertNotIn("hashed_password", payload["users"][0])

    def test_admin_status_action_uses_student_only_service(self):
        self.user["role"] = "admin"
        with patch.object(
            admin_routes,
            "set_organization_student_status",
            return_value="inactive",
        ) as update_status:
            response = self.client.patch(
                f"/api/admin/users/{STUDENT_ID}/status",
                json={"active": False},
            )
        self.assertEqual(response.status_code, 200)
        update_status.assert_called_once_with(self.user, str(STUDENT_ID), False)


class ChatOwnershipTests(unittest.TestCase):
    def test_session_list_is_filtered_to_authenticated_user(self):
        captured = {}

        class Cursor:
            def sort(self, field, direction):
                captured["sort"] = (field, direction)
                return self

            def __iter__(self):
                return iter([])

        class Sessions:
            def find(self, query):
                captured["query"] = query
                return Cursor()

        database = SimpleNamespace(chat_sessions=Sessions())
        with patch.object(chat_service, "get_database", return_value=database):
            self.assertEqual(chat_service.get_user_chat_sessions(BASE_USER), [])

        self.assertEqual(captured["query"]["user_id"], STUDENT_ID)
        self.assertEqual(captured["query"]["session_status"], "active")
        self.assertEqual(captured["sort"], ("updated_at", -1))

    def test_message_lookup_requires_owning_user_id(self):
        captured = {}

        class Sessions:
            def find_one(self, query):
                captured["session_query"] = query
                return None

        database = SimpleNamespace(chat_sessions=Sessions())
        with patch.object(chat_service, "get_database", return_value=database):
            with self.assertRaisesRegex(ValueError, "Chat session not found"):
                chat_service.get_chat_messages(SESSION_ID, BASE_USER)

        self.assertEqual(captured["session_query"]["user_id"], STUDENT_ID)
        self.assertEqual(captured["session_query"]["_id"], ObjectId(SESSION_ID))


class OrganizationUserServiceTests(unittest.TestCase):
    def test_user_list_query_is_limited_to_students_in_admin_scope(self):
        captured = {}

        class Cursor:
            def sort(self, field, direction):
                captured["sort"] = (field, direction)
                return self

            def __iter__(self):
                return iter([])

        class Users:
            def find(self, query, projection):
                captured["query"] = query
                captured["projection"] = projection
                return Cursor()

        database = SimpleNamespace(users=Users())
        admin = {
            "university_id": "UNI-TEST",
            "college_id": "COL-TEST",
            "department_id": "DEPT-TEST",
        }
        with patch.object(user_service, "get_database", return_value=database):
            self.assertEqual(user_service.get_organization_students(admin), [])

        self.assertEqual(captured["query"]["role"], "student")
        self.assertEqual(captured["query"]["university_id"], admin["university_id"])
        self.assertEqual(captured["query"]["college_id"], admin["college_id"])
        self.assertEqual(captured["query"]["department_id"], admin["department_id"])
        self.assertNotIn("hashed_password", captured["projection"])
        self.assertEqual(captured["sort"], ("created_at", -1))

    def test_student_status_update_is_restricted_to_role_and_org(self):
        captured = {}

        class Users:
            def update_one(self, query, update):
                captured["query"] = query
                captured["update"] = update
                return SimpleNamespace(matched_count=1)

        database = SimpleNamespace(users=Users())
        admin = {
            "university_id": "UNI-TEST",
            "college_id": "COL-TEST",
            "department_id": "DEPT-TEST",
        }
        with patch.object(user_service, "get_database", return_value=database):
            status = user_service.set_organization_student_status(
                admin, str(STUDENT_ID), False
            )

        self.assertEqual(status, "inactive")
        self.assertEqual(captured["query"]["role"], "student")
        self.assertEqual(captured["query"]["university_id"], admin["university_id"])
        self.assertEqual(captured["query"]["college_id"], admin["college_id"])
        self.assertEqual(captured["query"]["department_id"], admin["department_id"])
        self.assertEqual(captured["update"]["$set"]["account_status"], "inactive")


if __name__ == "__main__":
    unittest.main()
