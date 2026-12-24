"""Account registration and role-specific login."""

from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from ..core.academic_catalog import GENERAL, normalize
from ..core.database import get_db
from ..core.models import AdminOut, AdminRegister, CollegeID, Login, Registration, StudentRegistered, StudentRegister, Token
from ..core.security import (
    COLLECTIONS, admin_login_enabled, check_password, current_user,
    email_domain, hash_password, issue_token, resolve_college, unauthorized,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])
colleges = APIRouter(prefix="/colleges", tags=["Student registration"])
NON_ACADEMIC = {GENERAL.casefold(), "all departments", "all years"}


@router.get("/me")
async def profile(user=Depends(current_user), db=Depends(get_db)):
    college = None
    if user.get("college_id"):
        fields = {"_id": 0, "name": 1, "logo_url": 1}
        if user["role"] == "college_admin":
            fields["college_id"] = 1
        college = await db.colleges.find_one({"college_id": user["college_id"]}, fields)
    result = {"role": user["role"], "email": user["email"], "name": user.get("name"), "college": college}
    if user["role"] == "college_admin":
        for field in ("verification_status", "rejection_reason", "designation", "created_at"):
            result[field] = user.get(field)
    return result


@router.get("/colleges")
async def registration_colleges(offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=100),
                                domain: str | None = Query(None, min_length=1, max_length=253), db=Depends(get_db)):
    scope = {"is_verified": True}
    if domain is not None:
        scope["allowed_email_domains"] = domain.strip().lower()
    cursor = db.colleges.find(scope, {"_id": 0, "name": 1, "college_id": 1, "short_name": 1})
    return await cursor.sort("name", 1).skip(offset).limit(limit).to_list(length=limit)


def academic_department(name: str) -> bool:
    key = normalize(name).casefold()
    return bool(key) and key not in NON_ACADEMIC


@colleges.get("/{college_id}/departments", response_model=list[str])
async def registration_departments(college_id: CollegeID, exclude_general: bool = False, db=Depends(get_db)):
    if not await db.colleges.find_one({"college_id": college_id, "is_verified": True}, {"_id": 1}):
        raise HTTPException(404, "College not found.")
    rows = db.departments.find({"college_id": college_id, "active": True}, {"_id": 0, "name": 1}).sort("key", 1)
    return [row["name"] async for row in rows if not exclude_general or academic_department(row["name"])]


async def account(data: Registration, college_id: str) -> dict:
    return {
        "name": data.name,
        "email": data.email,
        "password_hash": await hash_password(data.password),
        "college_id": college_id,
        "created_at": datetime.now(timezone.utc),
    }


async def admin_application(data: AdminRegister, college_name: str, *, sample=False) -> dict:
    application = await account(data, data.college_id)
    identifier = str(ObjectId())
    application.update(admin_id=identifier, request_id=identifier, role="college_admin",
                       verification_status="PENDING", status="pending", is_verified=False,
                       designation=data.designation, employee_id=data.employee_id,
                       college_name=college_name, is_sample=sample)
    return application


@router.post("/college-admin/register", response_model=AdminOut, status_code=201)
@router.post("/register/admin", response_model=AdminOut, status_code=201, include_in_schema=False)
async def register_admin(data: AdminRegister, db=Depends(get_db)):
    college = await db.colleges.find_one(
        {"college_id": data.college_id, "allowed_email_domains": email_domain(data.email), "is_verified": True},
        {"name": 1},
    )
    if not college:
        raise HTTPException(400, "Use an institutional email matching the selected college.")
    application = await admin_application(data, college["name"])
    try:
        # Protect login-enabled accounts from replacement by a public signup.
        return await db.college_admins.find_one_and_replace(
            {"college_id": data.college_id, "$or": [
                {"verification_status": "REJECTED"},
                {"is_sample": True, "sample_login_enabled": {"$ne": True}},
            ]},
            application, upsert=True, return_document=ReturnDocument.AFTER,
        )
    except DuplicateKeyError:
        raise HTTPException(409, "College or email already has an admin application.") from None


@router.post("/student/register", response_model=StudentRegistered, status_code=201)
@router.post("/register/student", response_model=StudentRegistered, status_code=201, include_in_schema=False)
async def register_student(data: StudentRegister, db=Depends(get_db)):
    college_id = await resolve_college(db, data.email)
    if not college_id:
        raise HTTPException(400, "Use an institutional email from a verified college.")
    if not academic_department(data.department):
        raise HTTPException(400, "Select an academic department.")
    # Recheck the live catalog under the server-resolved college.
    department = await db.departments.find_one(
        {"college_id": college_id, "active": True, "key": normalize(data.department).casefold()},
        {"_id": 0, "name": 1},
    )
    if not department or not academic_department(department["name"]):
        raise HTTPException(400, "Select an active department at your college.")
    student = await account(data, college_id)
    student.update(role="student", department=normalize(department["name"]))
    try:
        result = await db.students.insert_one(student)
    except DuplicateKeyError:
        raise HTTPException(409, "Student email already registered.") from None
    return StudentRegistered(student_id=str(result.inserted_id), name=data.name, email=data.email)


@router.post("/login", response_model=Token)
async def login(data: Login, request: Request, db=Depends(get_db)):
    scope = {"email": data.email}
    if data.role != "super_admin":
        college_id = await resolve_college(db, data.email)
        if not college_id:
            await check_password(data.password, None)
            raise unauthorized()
        scope["college_id"] = college_id
    user = await db[COLLECTIONS[data.role]].find_one(scope)
    if not await check_password(data.password, user and user.get("password_hash")):
        raise unauthorized()
    if data.role == "college_admin" and not admin_login_enabled(user):
        raise unauthorized()
    return issue_token(user, data.role, request.app.state.key)
