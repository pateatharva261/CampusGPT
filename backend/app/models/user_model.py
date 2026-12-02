
from datetime import datetime, timezone
from bson import ObjectId


def create_user_record(
    full_name,
    email,
    hashed_password,
    role,
    university_name,
    college_name,
    department_name
):
    if role not in ["admin", "student"]:
        raise ValueError("Invalid user role.")

    return {
        "_id": ObjectId(),
        "full_name": full_name.strip(),
        "email": email.strip().lower(),
        "hashed_password": hashed_password,
        "role": role,
        "university_name": university_name.strip(),
        "college_name": college_name.strip(),
        "department_name": department_name.strip(),
        "account_status": "active",
        "created_at": datetime.now(timezone.utc)
    }
