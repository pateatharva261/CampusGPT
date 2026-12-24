"""Integration tests using a disposable database on local MongoDB."""

import asyncio
import os
import secrets
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

import jwt
from fastapi.testclient import TestClient
from pymongo import MongoClient

from app.api import super_admin
from app.core.database import COLLEGE_LISTS, UNIQUE_FIELDS
from app.main import app


class BackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        name = "campusgpt_test_" + uuid4().hex
        url = "mongodb://127.0.0.1:27017/" + name
        client = MongoClient(url, serverSelectionTimeoutMS=3000)
        cls.addClassCleanup(client.close)
        cls.db = client[name]
        cls.addClassCleanup(client.drop_database, name)
        env = patch.dict(os.environ, MONGO_URI=url, JWT_SECRET_KEY=secrets.token_hex(32))
        env.start()
        cls.addClassCleanup(env.stop)
        cls.password = secrets.token_urlsafe(20)
        asyncio.run(super_admin.create_super_admin("owner@campus.edu", cls.password))
        cls.api = cls.enterClassContext(TestClient(app))
        cls.logo = cls.enterClassContext(patch("app.api.super_admin.scrape_logo", return_value="https://college.edu/logo.png"))
        token = cls.api.post("/auth/login", json={
            "email": "owner@campus.edu", "password": cls.password, "role": "super_admin",
        }).json()["access_token"]
        cls.headers = {"Authorization": "Bearer " + token}
        cls.college = {
            "college_id": "06146", "name": "Example College",
            "official_domain": "@MITAOE.AC.IN", "website_url": "https://college.edu",
        }
        response = cls.api.post("/super-admin/colleges", headers=cls.headers, json=cls.college)
        assert response.status_code == 201, response.text
        assert response.json()["official_domain"] == "mitaoe.ac.in"
        assert response.json()["logo_url"] == cls.logo.return_value

    def test_indexes_and_college_conflicts(self):
        profile = self.api.get("/auth/me", headers=self.headers).json()
        self.assertEqual(profile["role"], "super_admin")
        self.assertNotIn("password_hash", profile)
        self.assertEqual(self.api.get("/super-admin/colleges").status_code, 401)
        registry = self.api.get("/super-admin/colleges", headers=self.headers)
        self.assertEqual(registry.json()[0]["college_id"], "06146")
        self.assertNotIn("password_hash", registry.text)
        expected = set(UNIQUE_FIELDS).union(COLLEGE_LISTS, {"chat_sessions", "admin_requests", "departments", "academic_years"})
        self.assertEqual(set(self.db.list_collection_names()) - {"system.views"}, expected)
        for name, fields in UNIQUE_FIELDS.items():
            indexes = self.db[name].index_information().values()
            for field in fields:
                self.assertTrue(any(i["key"] == [(field, 1)] and i.get("unique") for i in indexes))
        for change in ({"college_id": "06175"}, {"official_domain": "other.edu"}):
            response = self.api.post("/super-admin/colleges", headers=self.headers, json=self.college | change)
            self.assertEqual(response.status_code, 409)

    def test_role_checks_and_students(self):
        self.assertEqual(self.api.post("/super-admin/colleges", json=self.college).status_code, 401)
        student = {"name": "Sara", "email": "SARA@MiTaoe.ac.in", "password": self.password, "department": "aiml"}
        for change, code in [
            ({"email": "test@sub.mitaoe.ac.in"}, 400), ({"email": "test@notmitaoe.ac.in"}, 400),
            ({"college_id": "06175"}, 422), ({"email": "invalid"}, 422),
        ]:
            res = self.api.post("/auth/register/student", json=student | change)
            self.assertEqual(res.status_code, code)
            self.assertNotIn(self.password, res.text)
        res = self.api.post("/auth/register/student", json=student)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(set(res.json()), {"student_id", "name", "email"})
        self.assertNotIn("password", res.text)
        stored = self.db.students.find_one({"email": "sara@mitaoe.ac.in"})
        self.assertNotIn("password", stored)
        self.assertTrue(stored["password_hash"].startswith("$argon2id$"))
        self.assertEqual(self.api.post("/auth/register/student", json=student).status_code, 409)
        login = {"role": "student", "email": student["email"], "password": self.password}
        self.assertEqual(self.api.post("/auth/login", json=login | {"password": "incorrect"}).status_code, 401)
        token = self.api.post("/auth/login", json=login).json()["access_token"]
        headers = {"Authorization": "Bearer " + token}
        self.assertEqual(self.api.post("/super-admin/colleges", json=self.college, headers=headers).status_code, 403)
        self.assertEqual(self.api.patch("/super-admin/verify-admin/abc", json={"is_verified": True}, headers=headers).status_code, 403)
        claims = jwt.decode(token, app.state.key, algorithms=["HS256"])
        self.assertEqual(claims["college_id"], "06146")
        self.assertEqual(claims["department"], "AIML")
        self.assertEqual(stored["department"], claims["department"])
        for invalid in ("invalid", jwt.encode(claims | {"exp": 0}, app.state.key, algorithm="HS256")):
            res = self.api.get("/super-admin/pending-admins", headers={"Authorization": "Bearer " + invalid})
            self.assertEqual(res.status_code, 401)

    def test_admin_lifecycle(self):
        data = {"name": "Alex", "email": "alex@mitaoe.ac.in", "password": self.password,
                "college_id": "06146", "designation": "Registrar", "employee_id": "F-123"}
        register = "/auth/register/admin"
        self.assertEqual(self.api.post(register, json=data | {"college_id": "06175"}).status_code, 400)
        res = self.api.post(register, json=data)
        self.assertEqual(res.status_code, 201)
        self.assertFalse(res.json()["is_verified"])
        self.assertNotIn("password", res.text)
        admin_id = res.json()["admin_id"]
        pending = self.api.get("/super-admin/pending-admins", headers=self.headers)
        self.assertEqual([entry["admin_id"] for entry in pending.json()], [admin_id])
        login = {"role": "college_admin", "email": data["email"], "password": self.password}
        self.assertEqual(self.api.post("/auth/login", json=login).status_code, 200)
        self.assertEqual(self.api.post(register, json=data | {"email": "new@mitaoe.ac.in"}).status_code, 409)

        def decide(identifier, approved):
            return self.api.patch("/super-admin/verify-admin/" + identifier,
                                  json={"is_verified": approved}, headers=self.headers)

        self.assertEqual(decide(admin_id, False).json()["status"], "rejected")
        self.assertEqual(decide(admin_id, True).status_code, 409)
        self.assertEqual(self.api.post("/auth/login", json=login).status_code, 200)
        with ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(lambda _: self.api.post(register, json=data), range(2)))
        self.assertEqual(sorted(r.status_code for r in responses), [201, 409])
        new_id = next(r.json()["admin_id"] for r in responses if r.status_code == 201)
        self.assertNotEqual(admin_id, new_id)
        self.assertEqual(decide(admin_id, True).status_code, 404)
        self.assertTrue(decide(new_id, True).json()["is_verified"])
        self.assertEqual(self.api.post("/auth/login", json=login).status_code, 200)
        self.assertEqual(self.db.college_admins.count_documents({"college_id": "06146"}), 1)


class LogoTests(unittest.TestCase):
    def test_logo_selection_and_blocked_destinations(self):
        base = "https://college.edu/path/"
        html = b'<img src="photo.jpg"><header><img alt="College Logo" data-src="../seal.svg"></header>'
        self.assertEqual(super_admin.extract_logo(html, base), "https://college.edu/seal.svg")
        self.assertIsNone(super_admin.extract_logo(b'<img alt="Logo" src="javascript:bad">', base))
        self.assertIsNone(super_admin._web_url("http://127.0.0.1/"))
        with self.assertRaises(OSError):
            super_admin._public_socket((2, 1, 6, "", ("10.0.0.1", 443)))


if __name__ == "__main__":
    unittest.main()
