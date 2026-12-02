
from datetime import datetime, timezone
from bson import ObjectId

from app.database.mongodb import get_database
from app.models.chat_model import (
    create_chat_session_record,
    create_chat_message_record
)


def _title_from_first_message(content):
    title = " ".join(str(content or "").split())
    if len(title) > 100:
        return f"{title[:97].rstrip()}..."
    return title or "New Conversation"


def create_chat_session(user):
    db = get_database()

    session = create_chat_session_record(user)

    result = db.chat_sessions.insert_one(session)

    return str(result.inserted_id)


def save_chat_message(
    session_id,
    user,
    role,
    content,
    sources=None
):
    db = get_database()

    if not ObjectId.is_valid(session_id):
        raise ValueError("Invalid chat session ID.")

    session = db.chat_sessions.find_one({
        "_id": ObjectId(session_id),
        "user_id": user["_id"],
        "session_status": "active"
    })

    if not session:
        raise ValueError("Chat session not found.")

    message = create_chat_message_record(
        session_id=session_id,
        user=user,
        role=role,
        content=content,
        sources=sources
    )

    db.chat_messages.insert_one(message)

    db.chat_sessions.update_one(
        {"_id": ObjectId(session_id)},
        {"$set": {"updated_at": datetime.now(timezone.utc)}}
    )

    if role == "user" and session.get("title") == "New Conversation":
        db.chat_sessions.update_one(
            {
                "_id": ObjectId(session_id),
                "user_id": user["_id"],
                "title": "New Conversation",
            },
            {"$set": {"title": _title_from_first_message(content)}},
        )

    return str(message["_id"])


def get_user_chat_sessions(user):
    db = get_database()

    sessions = db.chat_sessions.find({
        "user_id": user["_id"],
        "session_status": "active"
    }).sort("updated_at", -1)

    sessions = list(sessions)

    # Give older sessions a useful sidebar title from their first user message.
    # Only inspect messages belonging to the authenticated user.
    for session in sessions:
        if session.get("title") != "New Conversation":
            continue

        first_message = db.chat_messages.find_one(
            {
                "session_id": session["_id"],
                "user_id": user["_id"],
                "role": "user",
            },
            sort=[("created_at", 1)],
        )
        if not first_message or not first_message.get("content"):
            continue

        title = _title_from_first_message(first_message["content"])
        db.chat_sessions.update_one(
            {
                "_id": session["_id"],
                "user_id": user["_id"],
                "title": "New Conversation",
            },
            {"$set": {"title": title}},
        )
        session["title"] = title

    return sessions


def get_chat_messages(session_id, user):
    db = get_database()

    if not ObjectId.is_valid(session_id):
        raise ValueError("Invalid chat session ID.")

    session = db.chat_sessions.find_one({
        "_id": ObjectId(session_id),
        "user_id": user["_id"],
        "session_status": "active"
    })

    if not session:
        raise ValueError("Chat session not found.")

    messages = db.chat_messages.find({
        "session_id": ObjectId(session_id),
        "user_id": user["_id"]
    }).sort("created_at", 1)

    return list(messages)


def update_chat_title(session_id, user, title):
    db = get_database()

    if not ObjectId.is_valid(session_id):
        raise ValueError("Invalid chat session ID.")

    result = db.chat_sessions.update_one(
        {
            "_id": ObjectId(session_id),
            "user_id": user["_id"],
            "session_status": "active"
        },
        {
            "$set": {
                "title": title.strip()[:100],
                "updated_at": datetime.now(timezone.utc)
            }
        }
    )

    if result.matched_count == 0:
        raise ValueError("Chat session not found.")

    return True
