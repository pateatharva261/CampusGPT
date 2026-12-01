from pymongo.errors import DuplicateKeyError

from app.database.mongodb import get_database
from app.models.user_model import create_user_record
from app.auth.security import hash_password, verify_password, create_access_token


def create_user(full_name, email, password, university_id, college_id, department_id):
    db = get_database()

    # Create a unique email index
    db.users.create_index("email", unique=True)

    hashed_password = hash_password(password)

    user = create_user_record(
        full_name=full_name,
        email=email,
        hashed_password=hashed_password,
        role="student",
        university_id=university_id,
        college_id=college_id,
        department_id=department_id
    )

    try:
        result = db.users.insert_one(user)
        return str(result.inserted_id)
    except DuplicateKeyError:
        raise ValueError("An account with this email already exists.")


def get_user_by_email(email):
    db = get_database()
    return db.users.find_one({"email": email.strip().lower()})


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