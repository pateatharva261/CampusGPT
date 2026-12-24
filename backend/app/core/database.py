"""Motor connection shared by the API and local setup commands."""

import asyncio
from contextlib import asynccontextmanager

from fastapi import Request
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo.errors import PyMongoError

from .config import setting
from .tenant_schema import ensure_requests

UNIQUE_FIELDS = {
    "super_admins": ("email",),
    "colleges": ("college_id", "official_domain", "allowed_email_domains"),
    "college_admins": ("college_id", "email", "admin_id"),
    "students": ("email",),
}
COLLEGE_LISTS = ("documents", "students", "unanswered_queries")
SESSION_INDEX = [("college_id", 1), ("student_id", 1), ("updated_at", -1)]


async def ensure_indexes(db: AsyncIOMotorDatabase) -> None:
    # Creating an index also creates a missing collection. Separate indexes
    # enforce uniqueness of each field independently, even during races.
    for collection, fields in UNIQUE_FIELDS.items():
        for field in fields:
            options = {"partialFilterExpression": {field: {"$type": "array"}}} if field == "allowed_email_domains" else {}
            await db[collection].create_index(field, unique=True, **options)
    for collection in COLLEGE_LISTS:
        await db[collection].create_index([("college_id", 1), ("_id", -1)])
    await db.college_admins.create_index([("verification_status", 1), ("created_at", 1), ("admin_id", 1)])
    await ensure_requests(db)
    for collection in ("departments", "academic_years"):
        await db[collection].create_index([("college_id", 1), ("key", 1)], unique=True)
    await db.documents.create_index([("college_id", 1), ("department", 1), ("status", 1), ("stage", 1)])
    await db.chat_sessions.create_index(SESSION_INDEX)
    await db.chat_sessions.create_index([("college_id", 1), ("student_id", 1), ("department", 1), ("updated_at", -1)])
    await db.documents.create_index([("college_id", 1), ("filename", 1), ("status", 1)])


@asynccontextmanager
async def connect(*, initialize_indexes=True):
    client = None
    try:
        try:
            client = AsyncIOMotorClient(
                setting("MONGO_URI"), serverSelectionTimeoutMS=8000, connectTimeoutMS=6000,
                tz_aware=True,
            )
            db = client.get_default_database("CampusGpt")
            if initialize_indexes:
                await ensure_indexes(db)
        except PyMongoError as exc:
            code = getattr(exc, "code", None)
            if code in (18, 8000) and "auth" in str(exc).lower():
                raise RuntimeError("MongoDB authentication failed. Check MONGO_URI credentials.") from None
            raise RuntimeError(f"MongoDB initialization failed ({type(exc).__name__}, code {code}).") from None
        yield db
    finally:
        if client is not None:
            client.close()


def get_db(request: Request) -> AsyncIOMotorDatabase:
    return request.app.state.db


async def initialize():
    async with connect() as db:
        for name, fields in UNIQUE_FIELDS.items():
            indexes = await db[name].index_information()
            for field in fields:
                if not any(x["key"] == [(field, 1)] and x.get("unique") for x in indexes.values()):
                    raise RuntimeError(f"Missing unique index for {name}.{field}")
            print(f"{name}: verified unique indexes on {', '.join(fields)}")
        for name in COLLEGE_LISTS:
            indexes = await db[name].index_information()
            if not any(i["key"] == [("college_id", 1), ("_id", -1)] for i in indexes.values()):
                raise RuntimeError(f"Missing college lookup index for {name}")
            print(f"{name}: verified college lookup index")
        indexes = await db.chat_sessions.index_information()
        if not any(i["key"] == SESSION_INDEX for i in indexes.values()):
            raise RuntimeError("Missing chat session index")
        print("chat_sessions: verified student history index")


if __name__ == "__main__":
    asyncio.run(initialize())
