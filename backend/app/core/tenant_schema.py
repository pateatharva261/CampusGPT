"""MongoDB constraints for CampusGPT's tenant collections and a password-free users view."""

from .academic_catalog import GENERAL
from .models import CODE_PATTERN

CODE = {"bsonType": "string", "pattern": CODE_PATTERN}
TEXT = {"bsonType": "string", "minLength": 1}
BOOLEAN = {"bsonType": "bool"}
ACCOUNT = {"college_id": CODE, "name": TEXT, "email": TEXT, "password_hash": TEXT}
CATALOG = {"college_id": CODE, "key": TEXT, "name": TEXT, "active": BOOLEAN}
FIELDS = {
    "departments": {**CATALOG, "name": {**TEXT, "maxLength": 120}},
    "academic_years": {**CATALOG, "name": {**TEXT, "maxLength": 40}},
    "colleges": {
        "college_id": CODE, "name": TEXT, "official_domain": TEXT, "official_website": TEXT,
        "is_verified": BOOLEAN,
        "allowed_email_domains": {
            "bsonType": "array", "minItems": 1, "uniqueItems": True,
            "items": {**TEXT, "pattern": r"^[^@A-Z\s*]+\.[^@A-Z\s*]+$"},
        },
    },
    "students": {**ACCOUNT, "department": {**TEXT, "maxLength": 120, "pattern": r"\S"}},
    "college_admins": {
        **ACCOUNT, "admin_id": TEXT, "is_verified": BOOLEAN,
        "status": {"enum": ["pending", "approved", "rejected"]},
    },
    "documents": {
        "college_id": CODE, "uploaded_by": TEXT, "filename": TEXT,
        "academic_year": TEXT, "department": TEXT, "status": {"enum": ["active", "archived"]},
        "stage": {"enum": ["extracting", "chunking", "embedding", "indexed", "failed"]},
    },
}

LEGACY_ADMIN = FIELDS["college_admins"]
FIELDS["college_admins"] = {
    **LEGACY_ADMIN, "request_id": TEXT, "role": {"enum": ["college_admin"]},
    "verification_status": {"enum": ["PENDING", "VERIFIED", "REJECTED"]},
    "designation": TEXT, "employee_id": TEXT, "college_name": TEXT, "created_at": {"bsonType": "date"},
    "is_sample": BOOLEAN,
}

# Keep one authoritative password hash in each existing role collection.
PROJECTION = {"_id": 1, "name": 1, "email": 1, "college_id": 1, "created_at": 1}
LEGACY_USERS = [
    {"$project": {**PROJECTION, "role": {"$literal": "student"}}},
    {"$unionWith": {"coll": "college_admins", "pipeline": [
        {"$project": {**PROJECTION, "role": {"$literal": "college_admin"}, "is_verified": 1, "status": 1}}
    ]}},
]


ADMIN_PROFILE = {**PROJECTION, "role": 1, "is_verified": 1, "status": 1, "verification_status": 1,
                 "designation": 1, "employee_id": 1, "admin_id": 1, "request_id": 1, "is_sample": 1}
PRE_DEPARTMENT_USERS = [LEGACY_USERS[0], {"$unionWith": {"coll": "college_admins", "pipeline": [{"$project": ADMIN_PROFILE}]}}]
USERS = [{"$project": {**LEGACY_USERS[0]["$project"], "department": 1}}, PRE_DEPARTMENT_USERS[1]]
# Each application and its decision live on one document. A view exposes a transactionally
# consistent queue even on standalone MongoDB, with no second write or password field.
REQUESTS = [{"$project": {**ADMIN_PROFILE, "_id": 0, "college_name": 1, "reviewed_at": 1,
                          "reviewed_by": 1, "rejection_reason": 1}}]


async def ensure_requests(db):
    cursor = await db.list_collections(filter={"name": "admin_requests"})
    existing = await cursor.to_list(length=1)
    if not existing:
        from pymongo.errors import OperationFailure
        try:
            await db.command("create", "admin_requests", viewOn="college_admins", pipeline=REQUESTS)
            return
        except OperationFailure as exc:
            if exc.code != 48:
                raise
            cursor = await db.list_collections(filter={"name": "admin_requests"})
            existing = await cursor.to_list(length=1)
    if not existing or existing[0]["type"] != "view" or any(
        existing[0]["options"].get(k) != value for k, value in
        (("viewOn", "college_admins"), ("pipeline", REQUESTS))
    ):
        raise RuntimeError("Existing admin_requests must be migrated before startup.")


def schema(properties):
    return {"$jsonSchema": {"bsonType": "object", "required": list(properties), "properties": properties}}


async def install(db):
    collections = {row["name"]: row async for row in await db.list_collections()}
    existing = collections.get("users")
    if existing and (existing["type"] != "view" or existing["options"].get("viewOn") != "students"
                     or existing["options"].get("pipeline") not in (USERS, LEGACY_USERS, PRE_DEPARTMENT_USERS)):
        raise RuntimeError("The database already contains a different users collection or view.")
    # Legacy students start with access to college-wide notices only.
    codes = await db.colleges.distinct("college_id")
    await db.students.update_many(
        {"college_id": {"$in": codes}, "department": {"$in": [None, ""]}},
        {"$set": {"department": GENERAL}},
    )
    changes = {}
    for name, properties in FIELDS.items():
        validator = schema(properties)
        if name == "college_admins":
            validator = {"$and": [validator, {"$expr": {"$eq": ["$request_id", "$admin_id"]}}, {"$or": [
                {"verification_status": "PENDING", "is_verified": False, "status": "pending"},
                {"verification_status": "VERIFIED", "is_verified": True, "status": "approved"},
                {"verification_status": "REJECTED", "is_verified": False, "status": "rejected"},
            ]}]}
        current = collections[name]["options"].get("validator")
        if current == validator:
            continue
        previous = {"college_admins": schema(LEGACY_ADMIN), "students": schema(ACCOUNT)}
        if current and current != previous.get(name):
            raise RuntimeError(f"Refusing to replace pre-existing {name} validation.")
        if await db[name].find_one({"$nor": [validator]}, {"_id": 1}):
            raise RuntimeError(f"Migrate existing {name} records before applying the tenant schema.")
        changes[name] = validator
    for name, validator in changes.items():
        await db.command("collMod", name, validator=validator, validationLevel="strict", validationAction="error")
    if not existing:
        await db.command("create", "users", viewOn="students", pipeline=USERS)
    elif existing["options"]["pipeline"] != USERS:
        await db.command("collMod", "users", viewOn="students", pipeline=USERS)
    await ensure_requests(db)
