"""End-to-end authorization and migration checks on disposable local MongoDB."""

import asyncio
import io
import os
import secrets
import unittest
from contextlib import redirect_stdout
from uuid import uuid4
from unittest.mock import patch

from fastapi.testclient import TestClient
from pymongo import MongoClient

from app.main import app
from seed_colleges import SAMPLES, registry, seed, seed_samples
from app.api.super_admin import create_super_admin
from app.core.tenant_schema import LEGACY_USERS, LEGACY_ADMIN, schema


class OnboardingTests(unittest.TestCase):
    def setUp(self):
        name = "campusgpt_onboarding_test_" + uuid4().hex
        client = MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=3000)
        self.addCleanup(client.close)
        self.addCleanup(client.drop_database, name)
        self.db = client[name]
        self.enterContext(patch.dict(os.environ, MONGO_URI="mongodb://127.0.0.1:27017/" + name,
                                     JWT_SECRET_KEY=secrets.token_hex(32)))
        self.password = secrets.token_urlsafe(24)
        asyncio.run(create_super_admin("owner@example.edu", self.password))
        self.api = self.enterContext(TestClient(app))
        self.super = self.login("owner@example.edu", "super_admin")
        self.records = [row for row in registry() if row["college_id"] in SAMPLES]
        self.enterContext(patch("seed_colleges.scrape_logo", return_value="https://example.edu/logo.png"))

    def login(self, email, role="college_admin"):
        login = self.api.post("/api/auth/login", json={"role": role, "email": email, "password": self.password})
        self.assertEqual(login.status_code, 200)
        return {"Authorization": "Bearer " + login.json()["access_token"]}

    def seed(self):
        with redirect_stdout(io.StringIO()):
            self.api.portal.call(seed, app.state.db, self.records, True)
            return self.api.portal.call(seed_samples, app.state.db, self.records, True)

    def test_migrate_seed_and_route(self):
        self.db.command("collMod", "college_admins", validator=schema(LEGACY_ADMIN))
        self.db.command("create", "users", viewOn="students", pipeline=LEGACY_USERS)
        coep = next(c.copy() for c in self.records if c["college_id"] == "06006")
        coep["college_id"] = coep.pop("cet_code")
        self.db.colleges.insert_one(coep)
        self.assertEqual(self.seed(), 5)
        self.assertEqual(self.seed(), 0)
        self.assertEqual(self.db.colleges.count_documents({}), 5)
        self.assertEqual(self.db.users.count_documents({"verification_status": "PENDING"}), 5)
        self.assertEqual(self.db.admin_requests.count_documents({"is_sample": True}), 5)
        pending = self.api.get("/api/super-admin/requests", headers=self.super)
        self.assertEqual({a["college_id"] for a in pending.json()}, set(SAMPLES))
        self.assertNotIn("password", pending.text)
        for row in self.records:
            for domain in row["allowed_email_domains"]:
                user = {"name": "Test", "email": "student@" + domain, "password": self.password, "department": "Data Science"}
                result = self.api.post("/api/auth/student/register", json=user)
                self.assertEqual(result.status_code, 201)
                self.assertNotIn("college_id", result.json())
                self.assertNotIn("department", result.json())
                stored = self.db.users.find_one({"email": user["email"], "role": "student"})
                self.assertEqual(stored["college_id"], row["college_id"])
                self.assertEqual(stored["department"], "Data Science")
        for req in pending.json():
            res = self.api.patch("/api/super-admin/requests/" + req["request_id"],
                                 headers=self.super, json={"action": "approve"})
            self.assertEqual(res.json()["verification_status"], "VERIFIED")
        self.assertEqual(self.seed(), 0)
        self.assertEqual(self.api.get("/api/super-admin/requests", headers=self.super).json(), [])

    def test_sample_login_is_explicit_and_revocable(self):
        from app.core.security import hasher
        self.seed()
        email = "campusgpt-demo-06146@mitaoe.ac.in"
        scope = {"college_id": "06146", "email": email, "is_sample": True}
        accounts = self.db.college_admins
        accounts.update_one(scope, {"$set": {"password_hash": hasher.hash(self.password)}})
        login = {"email": email, "password": self.password, "role": "college_admin"}
        self.assertEqual(self.api.post("/api/auth/login", json=login).status_code, 401)
        accounts.update_one(scope, {"$set": {"sample_login_enabled": True}})
        headers = self.login(email)
        self.assertEqual(self.api.get("/api/admin/documents", headers=headers).status_code, 403)
        request_id = accounts.find_one(scope)["request_id"]
        self.api.patch("/api/super-admin/requests/" + request_id, headers=self.super,
                       json={"action": "APPROVE"}).raise_for_status()
        self.assertEqual(self.api.get("/api/admin/documents", headers=headers).status_code, 200)
        data = {"full_name": "Other", "college_id": "06146", "email": "other@mitaoe.ac.in",
                "employee_id": "F01", "designation": "Registrar", "password": self.password}
        self.assertEqual(self.api.post("/api/auth/college-admin/register", json=data).status_code, 409)
        accounts.update_one(scope, {"$set": {"sample_login_enabled": False}})
        self.assertEqual(self.api.get("/api/auth/me", headers=headers).status_code, 401)

    def test_role_and_verification_gate(self):
        self.seed()
        register = "/api/auth/college-admin/register"
        upload = "/api/documents/upload"
        queue = "/api/super-admin/requests"
        data = {"full_name": "Example Registrar", "college_id": "06271", "email": "staff@ms.pict.edu",
                "employee_id": "E01", "designation": "Registrar", "password": self.password}
        self.assertEqual(self.api.post(register, json=data | {"college_id": "06175"}).status_code, 400)
        self.assertEqual(self.api.post(register, json=data | {"employee_id": " "}).status_code, 422)
        res = self.api.post(register, json=data)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()["verification_status"], "PENDING")
        request = queue + "/" + res.json()["request_id"]
        auth = self.login(data["email"])
        self.assertEqual(self.api.get(queue, headers=auth).status_code, 403)
        self.assertEqual(self.api.patch(request, headers=auth, json={"action": "APPROVE"}).status_code, 403)
        self.assertEqual(self.api.get("/api/admin/students", headers=auth).status_code, 403)
        for path in (upload, "/admin/upload", "/api/admin/upload", "/documents/upload"):
            self.assertEqual(self.api.post(path, headers=auth).status_code, 403)
        self.assertEqual(self.api.post(upload, headers=self.super).status_code, 403)
        self.assertEqual(self.api.post(upload).status_code, 401)
        student = {"name": "User", "password": self.password, "email": "test@pict.edu", "department": "IT"}
        self.api.post("/api/auth/student/register", json=student).raise_for_status()
        student_auth = self.login(student["email"], "student")
        self.assertEqual(self.api.post(upload, headers=student_auth).status_code, 403)
        self.assertEqual(self.api.patch(request, headers=self.super, json={
            "action": "reject", "rejection_reason": "Check your ID."
        }).json()["verification_status"], "REJECTED")
        self.assertEqual(self.api.get("/api/auth/me", headers=auth).json()["rejection_reason"], "Check your ID.")
        self.assertEqual(self.api.post(upload, headers=auth).status_code, 403)
        self.assertEqual(self.api.patch(request, headers=self.super, json={"action": "APPROVE"}).status_code, 409)
        replacement = self.api.post(register, json=data)
        new_auth = self.login(data["email"])
        decision = self.api.patch(queue + "/" + replacement.json()["request_id"], headers=self.super,
                                  json={"action": "APPROVE"})
        self.assertEqual(decision.json()["verification_status"], "VERIFIED")
        self.assertEqual(self.api.post(upload, headers=auth).status_code, 401)
        self.assertEqual(self.api.get("/api/admin/students", headers=new_auth).status_code, 200)
        invalid_pdf = self.api.post(upload, headers=new_auth, data={"academic_year": "FE", "department": "AIML"},
                                    files={"file": ("example.pdf", b"invalid")})
        self.assertEqual(invalid_pdf.status_code, 415)
        self.assertEqual(self.api.post(register, json=data).status_code, 409)
        self.assertEqual(self.db.documents.count_documents({}), 0)
