
from pymongo.errors import DuplicateKeyError
from bson import ObjectId

from app.database.mongodb import get_database
from app.models.user_model import create_user_record
from app.auth.security import (
    hash_password,
    verify_password,
    create_access_token
)


# Register a new student
def create_user(
    full_name,
    email,
    password,
    university_name,
    college_name,
    department_name
):
    db = get_database()

    db.users.create_index("email", unique=True)

    hashed_password = hash_password(password)

    user = create_user_record(
        full_name=full_name,
        email=email,
        hashed_password=hashed_password,
        role="student",
        university_name=university_name,
        college_name=college_name,
        department_name=department_name
    )

    try:
        result = db.users.insert_one(user)
        return str(result.inserted_id)

    except DuplicateKeyError:
        raise ValueError("An account with this email already exists.")


# Get user by email
def get_user_by_email(email):
    db = get_database()

    return db.users.find_one({
        "email": email.strip().lower()
    })


# Authenticate user login
def authenticate_user(email, password):
    user = get_user_by_email(email)

    if not user:
        return None

    if user.get("account_status") != "active":
        return None

    if not verify_password(password, user["hashed_password"]):
        return None

    token = create_access_token({
        "sub": str(user["_id"]),
        "role": user["role"]
    })

    return {
        "access_token": token,
        "token_type": "bearer"
    }


# Get students belonging to the administrator's organization
def get_organization_students(admin):
    db = get_database()

    query = {
        "role": "student",
        "university_name": admin["university_name"],
        "college_name": admin["college_name"],
        "department_name": admin["department_name"]
    }

    projection = {
        "full_name": 1,
        "email": 1,
        "role": 1,
        "account_status": 1,
        "created_at": 1,
        "university_name": 1,
        "college_name": 1,
        "department_name": 1
    }

    return list(
        db.users.find(query, projection).sort("created_at", -1)
    )


# Activate or deactivate a student
def set_organization_student_status(admin, user_id, active):

    if not ObjectId.is_valid(user_id):
        raise ValueError("Invalid user ID.")

    db = get_database()

    query = {
        "_id": ObjectId(user_id),
        "role": "student",
        "university_name": admin["university_name"],
        "college_name": admin["college_name"],
        "department_name": admin["department_name"]
    }

    result = db.users.update_one(
        query,
        {
            "$set": {
                "account_status": "active" if active else "inactive"
            }
        }
    )

    if result.matched_count != 1:
        raise ValueError("Student not found in your organization.")

    return "active" if active else "inactive"
