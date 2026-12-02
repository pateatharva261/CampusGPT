"""Provision one CampusGPT admin account using secure terminal prompts.

Run from the backend directory with its configured .env file. This script does
not create a default password, change an existing user, or alter registration.
"""

import getpass
import sys
from pathlib import Path

from dotenv import load_dotenv
from pydantic import EmailStr, TypeAdapter, ValidationError
from pymongo.errors import DuplicateKeyError

load_dotenv(Path(__file__).resolve().parent / ".env")

from app.auth.security import hash_password  # noqa: E402
from app.database import mongodb  # noqa: E402
from app.models.user_model import create_user_record  # noqa: E402


MIN_ADMIN_PASSWORD_LENGTH = 14
EMAIL_VALIDATOR = TypeAdapter(EmailStr)


def prompt_required(label: str) -> str:
    while True:
        value = input(f"{label}: ").strip()
        if value:
            return value
        print(f"{label} is required.")


def collect_admin_details() -> dict:
    full_name = prompt_required("Admin full name")

    while True:
        try:
            email = str(EMAIL_VALIDATOR.validate_python(input("Admin email: ").strip())).lower()
            break
        except ValidationError:
            print("Enter a valid email address.")

    while True:
        password = getpass.getpass("Admin password (input hidden): ")
        if len(password) < MIN_ADMIN_PASSWORD_LENGTH:
            print(
                f"Use a password with at least {MIN_ADMIN_PASSWORD_LENGTH} characters."
            )
            continue

        confirmation = getpass.getpass("Confirm admin password: ")
        if password != confirmation:
            print("The passwords did not match. Try again.")
            continue
        break

    return {
        "full_name": full_name,
        "email": email,
        "password": password,
        "university_id": prompt_required("University ID"),
        "college_id": prompt_required("College ID"),
        "department_id": prompt_required("Department ID"),
    }


def provision_admin(details: dict) -> str:
    db = mongodb.get_database()
    users = db.users

    # Match the unique email index used by normal student registration.
    users.create_index("email", unique=True)

    if users.find_one({"email": details["email"]}, {"_id": 1}):
        raise ValueError("An account with this email already exists; no changes were made.")

    password_hash = hash_password(details["password"])
    user_record = create_user_record(
        full_name=details["full_name"],
        email=details["email"],
        hashed_password=password_hash,
        role="admin",
        university_id=details["university_id"],
        college_id=details["college_id"],
        department_id=details["department_id"],
    )

    try:
        result = users.insert_one(user_record)
    except DuplicateKeyError as error:
        raise ValueError(
            "An account with this email already exists; no changes were made."
        ) from error

    return str(result.inserted_id)


def main() -> int:
    try:
        details = collect_admin_details()
        print("\nAdmin organization scope:")
        print(f"  University: {details['university_id']}")
        print(f"  College:    {details['college_id']}")
        print(f"  Department: {details['department_id']}")
        print("Confirm these IDs exactly match the organization this admin should manage.")

        if input("Create this admin account? [y/N]: ").strip().lower() != "y":
            print("Cancelled. No account was created.")
            return 1

        user_id = provision_admin(details)
        print(f"Admin account created for {details['email']} (user ID: {user_id}).")
        print("The password was never displayed or stored in plaintext by this script.")
        return 0
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nCancelled. No account was created.", file=sys.stderr)
        return 130
    except Exception as error:
        # Do not print driver exception text because it may contain connection details.
        print(
            "Admin provisioning failed "
            f"({type(error).__name__}). Check the backend .env and MongoDB connection.",
            file=sys.stderr,
        )
        return 1
    finally:
        if mongodb.client is not None:
            mongodb.client.close()


if __name__ == "__main__":
    raise SystemExit(main())
