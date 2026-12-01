
from datetime import datetime, timezone
from bson import ObjectId


def create_chat_session_record(user):
    now = datetime.now(timezone.utc)

    return {
        "_id": ObjectId(),
        "user_id": user["_id"],
        "university_id": user["university_id"],
        "college_id": user["college_id"],
        "department_id": user["department_id"],
        "title": "New Conversation",
        "created_at": now,
        "updated_at": now,
        "session_status": "active"
    }


def create_chat_message_record(
    session_id,
    user,
    role,
    content,
    sources=None
):
    if role not in ["user", "assistant"]:
        raise ValueError("Invalid message role.")

    return {
        "_id": ObjectId(),
        "session_id": ObjectId(session_id),
        "user_id": user["_id"],
        "role": role,
        "content": content,
        "sources": sources or [],
        "created_at": datetime.now(timezone.utc)
    }
