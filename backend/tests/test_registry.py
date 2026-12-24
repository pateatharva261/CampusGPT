"""Tenant registry integration tests. Only the disposable local database is used."""

import io
import os
import secrets
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from uuid import uuid4

import jwt
from fastapi.testclient import TestClient
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, WriteError

from app.main import app
from seed_colleges import registry, seed
from app.core.tenant_schema import ACCOUNT, PRE_DEPARTMENT_USERS, install, schema


class RegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        name = "campusgpt_registry_test_" + uuid4().hex
        url = "mongodb://127.0.0.1:27017/" + name
        client = MongoClient(url, serverSelectionTimeoutMS=3000)
        cls.addClassCleanup(client.close)
        cls.addClassCleanup(client.drop_database, name)
        cls.db = client[name]
        cls.enterClassContext(patch.dict(os.environ, MONGO_URI=url, JWT_SECRET_KEY=secrets.token_hex(32)))
        cls.api = cls.enterClassContext(TestClient(app))
        cls.password = secrets.token_urlsafe(18)
        cls.records = registry()
        with patch("seed_colleges.scrape_logo", return_value="https://example.edu/logo.png"), redirect_stdout(io.StringIO()):
            assert cls.api.portal.call(seed, app.state.db, cls.records) == 17
            assert cls.db.colleges.count_documents({}) == 0
            assert cls.api.portal.call(seed, app.state.db, cls.records, True) == 17
            assert cls.api.portal.call(seed, app.state.db, cls.records, True) == 0

    def signup(self, role, email, **extra):
        if role == "admin":
            extra = {"college_id": "06146", "designation": "Registrar", "employee_id": "E789", **extra}
        else:
            extra.setdefault("department", "AIML")
        return self.api.post("/auth/register/" + role, json={
            "name": "Test User", "email": email, "password": self.password, **extra,
        })

    def login(self, role, email, college_id):
        res = self.api.post("/auth/login", json={"email": email, "password": self.password, "role": role})
        self.assertEqual(res.status_code, 200)
        token = res.json()["access_token"]
        claims = jwt.decode(token, app.state.key, algorithms=["HS256"], issuer="campusgpt")
        self.assertEqual(claims["college_id"], college_id)
        return {"Authorization": "Bearer " + token}

    def test_migrate_existing_student(self):
        self.db.command("collMod", "students", validator=schema(ACCOUNT))
        self.db.command("collMod", "users", viewOn="students", pipeline=PRE_DEPARTMENT_USERS)
        record = {"name": "Existing", "college_id": "06146", "email": "legacy@mitaoe.ac.in",
                  "password_hash": "fixture"}
        self.db.students.insert_one(record)
        self.api.portal.call(install, app.state.db)
        self.assertEqual(self.db.users.find_one({"_id": record["_id"]})["department"], "General")
        with self.assertRaises(WriteError):
            self.db.students.update_one({"_id": record["_id"]}, {"$unset": {"department": ""}})
        self.db.students.update_one({"_id": record["_id"]}, {"$set": {"department": "Data Science"}})
        self.api.portal.call(install, app.state.db)
        self.assertEqual(self.db.users.find_one({"_id": record["_id"]})["department"], "Data Science")

    def test_schema_and_unique_aliases(self):
        self.assertEqual(self.db.colleges.count_documents({}), 17)
        for name in ("students", "college_admins", "documents", "colleges"):
            with self.assertRaises(WriteError) as error:
                self.db[name].insert_one({"college_id": 6146})
            self.assertEqual(error.exception.code, 121)
        row = dict(self.records[0], college_id="09001", official_domain="new.edu",
                   allowed_email_domains=["new.edu", "mitaoe.edu.in"])
        with self.assertRaises(DuplicateKeyError):
            self.db.colleges.insert_one(row)

    def test_domain_routing_and_revocation(self):
        for email, expected in [("a@MITAOE.edu.in", "06146"), ("b@pccoepune.org", "06175"),
                                ("c@pccoepune.com", "06175"), ("d@mitaoe.ac.in", "06146")]:
            res = self.signup("student", email)
            self.assertEqual(res.status_code, 201)
            self.assertEqual(set(res.json()), {"student_id", "name", "email"})
            auth = self.login("student", email, expected)
            profile = self.api.get("/auth/me", headers=auth).json()
            self.assertNotIn("department", profile)
            self.assertNotIn("college_id", profile["college"])
            college = self.db.colleges.find_one({"college_id": expected})
            self.assertEqual(profile["college"]["name"], college["name"])
        self.assertEqual(self.signup("student", "bad@sub.mitaoe.ac.in").status_code, 400)
        self.assertEqual(self.signup("student", "bad@mitaoe.ac.in", department="General").status_code, 400)
        self.assertEqual(self.signup("admin", "bad@unknown.edu").status_code, 400)
        self.assertEqual(self.signup("admin", "bad@pccoepune.org", college_id="06146").status_code, 400)
        self.db.colleges.update_one({"college_id": "06146"}, {"$set": {"is_verified": False}})
        try:
            self.assertEqual(self.api.get("/student/sessions", headers=auth).status_code, 401)
            self.assertEqual(self.signup("student", "e@mitaoe.ac.in").status_code, 400)
        finally:
            self.db.colleges.update_one({"college_id": "06146"}, {"$set": {"is_verified": True}})

    def test_registration_department_catalog(self):
        from app.core.academic_catalog import catalog_entry

        self.db.departments.insert_many([
            catalog_entry("06146", "Robotics"),
            catalog_entry("06146", "All Departments"),
            {**catalog_entry("06146", "Physics"), "active": False},
            catalog_entry("06175", "Maritime Engineering"),
        ])
        colleges = self.api.get("/api/auth/colleges", params={"domain": "MITAOE.EDU.IN"}).json()
        self.assertEqual([row["college_id"] for row in colleges], ["06146"])
        url = "/api/colleges/06146/departments"
        self.assertIn("General", self.api.get(url).json())
        names = self.api.get(url, params={"exclude_general": True}).json()
        self.assertIn("Robotics", names)
        self.assertFalse({"Physics", "Maritime Engineering", "General", "All Departments"}.intersection(names))
        self.assertEqual(self.api.get("/api/colleges/99999/departments").status_code, 404)
        signup = "/api/auth/student/register"
        body = {"name": "Test", "email": "regs@mitaoe.edu.in", "password": self.password}
        self.assertEqual(self.api.post(signup, json=body).status_code, 400)
        for value in [None, "", "   ", "GenERal", "  ALL   Departments ", "Physics", "Maritime Engineering"]:
            response = self.api.post(signup, json={**body, "department": value})
            self.assertEqual(response.status_code, 400, value)
        self.assertIsNone(self.db.students.find_one({"email": body["email"]}))
        self.assertEqual(self.api.post(signup, json={**body, "department": " robotics "}).status_code, 201)
        row = self.db.users.find_one({"email": body["email"]})
        self.assertEqual((row["college_id"], row["department"]), ("06146", "Robotics"))
        token = self.login("student", body["email"], "06146")["Authorization"].split()[1]
        self.assertEqual(jwt.decode(token, app.state.key, algorithms=["HS256"])["department"], "Robotics")

    def test_institutional_roster_and_revocation(self):
        email = "admin@mitaoe.edu.in"
        pending = self.signup("admin", email)
        self.assertEqual(pending.status_code, 201)
        self.assertEqual(pending.json()["college_id"], "06146")
        self.db.college_admins.update_one({"college_id": "06146", "admin_id": pending.json()["admin_id"]},
                                          {"$set": {"is_verified": True, "status": "approved", "verification_status": "VERIFIED"}})
        admin = self.login("college_admin", email, "06146")
        self.assertEqual(self.signup("admin", "other@mitaoe.ac.in").status_code, 409)
        for path in ("/admin/student-approvals", "/api/admin/student-approvals", "/api/college-admin/student-approvals"):
            self.assertEqual(self.api.post(path, headers=admin, json={"email": "outside@example.edu"}).status_code, 404)
        self.assertEqual(self.signup("student", "outside@example.edu").status_code, 400)
        for extra in ({"approval_code": "old-link"}, {"is_external": True}, {"is_verified": True}):
            self.assertEqual(self.signup("student", "fake@mitaoe.ac.in", **extra).status_code, 422)

        path = "/api/college-admin/students"
        self.assertEqual(self.api.get(path).status_code, 401)
        enrolled = "enrolled@mitaoe.ac.in"
        self.assertEqual(self.signup("student", enrolled).status_code, 201)
        student = self.login("student", enrolled, "06146")
        self.assertEqual(self.api.get(path, headers=student).status_code, 403)
        scope = {"email": enrolled, "college_id": "06146"}
        # Use an old-style account with a real password and a pre-existing JWT.
        self.db.students.update_one(scope, {"$set": {"approved_by": "former-admin"}})
        record = {"college_id": "06146", "name": "Fixture", "department": "AIML",
                  "password_hash": "fixture"}
        inserts = self.db.students.insert_many([
            {**record, "email": "verified@MITAOE.EDU.IN"},
            {**record, "email": "outside@example.edu", "approved_by": "former-admin"},
            {**record, "email": "fake@sub.mitaoe.ac.in"},
            {**record, "email": "lookalike@mitaoeXacXin"},
            {**record, "email": "bad@mitaoe.ac.in.example.edu"},
            {**record, "email": "elsewhere@mitaoe.edu.in", "college_id": "06175"},
        ])
        for url in (path, "/api/admin/students"):
            visible = self.api.get(url, headers=admin).json()
            emails = {row["email"] for row in visible}
            self.assertTrue({enrolled, "verified@MITAOE.EDU.IN"}.issubset(emails))
            self.assertTrue(all(e.lower().split("@")[1] in ("mitaoe.ac.in", "mitaoe.edu.in") for e in emails))
            self.assertNotIn("elsewhere@mitaoe.edu.in", emails)
            self.assertNotIn("password_hash", visible[0])
            paged = self.api.get(url, headers=admin, params={"offset": 1, "limit": 1}).json()
            self.assertEqual(paged, visible[1:2])
        outside = inserts.inserted_ids[1]
        self.assertEqual(self.api.patch(f"/api/admin/students/{outside}/department", headers=admin,
                                        json={"department": "IT"}).status_code, 404)
        college = {"college_id": "06146"}
        domains = self.db.colleges.find_one(college)["allowed_email_domains"]
        self.db.colleges.update_one(college, {"$pull": {"allowed_email_domains": "mitaoe.ac.in"}})
        try:
            self.assertEqual(self.api.get("/api/student/sessions", headers=student).status_code, 401)
            self.assertEqual(self.api.post("/api/auth/login", json={
                "email": enrolled, "role": "student", "password": self.password,
            }).status_code, 401)
            remaining = self.api.get(path, headers=admin).json()
            self.assertTrue(remaining)
            self.assertTrue(all(r["email"].lower().endswith("@mitaoe.edu.in") for r in remaining))
        finally:
            self.db.colleges.update_one(college, {"$set": {"allowed_email_domains": domains}})
        rows = list(self.db.users.find({"college_id": "06146"}))
        self.assertEqual({row["role"] for row in rows}, {"student", "college_admin"})
        self.assertTrue(all("password_hash" not in row for row in rows))
