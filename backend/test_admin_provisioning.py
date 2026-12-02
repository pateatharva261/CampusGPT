"""Offline checks for the one-time admin provisioning code."""

from types import SimpleNamespace
import unittest
from unittest.mock import patch

import provision_admin


class FakeUsers:
    def __init__(self, existing=None):
        self.existing = existing
        self.inserted = None
        self.index_args = None

    def create_index(self, *args, **kwargs):
        self.index_args = (args, kwargs)

    def find_one(self, _query, _projection):
        return self.existing

    def insert_one(self, user_record):
        self.inserted = user_record
        return SimpleNamespace(inserted_id="fake-object-id")


class AdminProvisioningTests(unittest.TestCase):
    def test_creates_active_admin_with_shared_password_hashing_and_org_scope(self):
        users = FakeUsers()
        details = {
            "full_name": "Test Administrator",
            "email": "admin@example.edu",
            "password": "synthetic-test-password-value",
            "university_id": "UNI-TEST",
            "college_id": "COL-TEST",
            "department_id": "DEPT-TEST",
        }
        with patch.object(
            provision_admin.mongodb, "get_database", return_value=SimpleNamespace(users=users)
        ), patch.object(provision_admin, "hash_password", return_value="test-hash") as hash_password:
            user_id = provision_admin.provision_admin(details)

        self.assertEqual(user_id, "fake-object-id")
        self.assertEqual(users.index_args, (("email",), {"unique": True}))
        self.assertEqual(users.inserted["role"], "admin")
        self.assertEqual(users.inserted["account_status"], "active")
        self.assertEqual(users.inserted["email"], details["email"])
        self.assertEqual(users.inserted["hashed_password"], "test-hash")
        self.assertNotEqual(users.inserted["hashed_password"], details["password"])
        self.assertEqual(users.inserted["university_id"], details["university_id"])
        self.assertEqual(users.inserted["college_id"], details["college_id"])
        self.assertEqual(users.inserted["department_id"], details["department_id"])
        hash_password.assert_called_once_with(details["password"])

    def test_refuses_to_modify_an_existing_email(self):
        users = FakeUsers(existing={"_id": "existing"})
        details = {"email": "admin@example.edu", "password": "unused"}
        with patch.object(
            provision_admin.mongodb, "get_database", return_value=SimpleNamespace(users=users)
        ), patch.object(provision_admin, "hash_password") as hash_password:
            with self.assertRaisesRegex(ValueError, "already exists"):
                provision_admin.provision_admin(details)

        self.assertIsNone(users.inserted)
        hash_password.assert_not_called()


if __name__ == "__main__":
    unittest.main()
