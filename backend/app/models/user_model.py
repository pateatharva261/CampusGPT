
from datetime import datetime, timezone
from bson import ObjectId


def create_user_record(
    full_name,
    email,
    hashed_password,
    role,
    university_id,
    college_id,
    department_id
):
    if role not in ["admin", "student"]:
        raise ValueError("Invalid user role.")

    return {
        "_id": ObjectId(),
        "full_name": full_name.strip(),
        "email": email.strip().lower(),
        "hashed_password": hashed_password,
        "role": role,
        "university_id": university_id,
        "college_id": college_id,
        "department_id": department_id,
        "account_status": "active",
        "created_at": datetime.now(timezone.utc)
    }
