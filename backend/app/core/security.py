"""Password hashing, JWT issuance and role checks."""

import asyncio
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from bson import ObjectId
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import SecretStr

from .config import setting
from .database import get_db
from .models import Role, Token

COLLECTIONS = {"super_admin": "super_admins", "college_admin": "college_admins", "student": "students"}
LIFETIME = 3600
ISSUER = "campusgpt"
hasher = PasswordHasher()
bearer = HTTPBearer(auto_error=False)


def jwt_secret() -> str:
    secret = setting("JWT_SECRET_KEY")
    if len(secret.encode()) < 32:
        raise RuntimeError("JWT_SECRET_KEY must contain at least 32 random bytes.")
    return secret


async def hash_password(password: SecretStr) -> str:
    return await asyncio.to_thread(hasher.hash, password.get_secret_value())


async def check_password(password: SecretStr, stored: str | None) -> bool:
    if not stored:
        # Keep an unknown account on the same expensive path as a bad password.
        await hash_password(password)
        return False
    try:
        return await asyncio.to_thread(hasher.verify, stored, password.get_secret_value())
    except (VerificationError, InvalidHashError):
        return False


def issue_token(user: dict, role: Role, key: str) -> Token:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(user["_id"]), "role": role, "iss": ISSUER,
        "iat": now, "exp": now + timedelta(seconds=LIFETIME),
    }
    if role != "super_admin":
        claims["college_id"] = user["college_id"]
    if role == "student":
        department = user.get("department")
        if not isinstance(department, str) or not department.strip():
            raise unauthorized()
        claims["department"] = department
    if role == "college_admin":
        # A reapplication may reuse a MongoDB _id. Never reuse its authorization.
        claims["admin_id"] = user["admin_id"]
    return Token(access_token=jwt.encode(claims, key, algorithm="HS256"), expires_in=LIFETIME)


def unauthorized() -> HTTPException:
    return HTTPException(401, "Invalid or missing credentials.", headers={"WWW-Authenticate": "Bearer"})


def email_domain(email: str) -> str:
    return email.rsplit("@", 1)[1].lower()


async def resolve_college(db, email: str) -> str | None:
    """Resolve the tenant from a unique domain before a user session exists."""
    college = await db.colleges.find_one(
        {"allowed_email_domains": email_domain(email), "is_verified": True}, {"college_id": 1}
    )
    return college["college_id"] if college else None


def admin_login_enabled(user: dict) -> bool:
    return user.get("role") == "college_admin" and (
        user.get("is_sample") is False or
        (user.get("is_sample") is True and user.get("sample_login_enabled") is True)
    )


async def current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db=Depends(get_db),
) -> dict:
    if not credentials:
        raise unauthorized()
    try:
        claims = jwt.decode(
            credentials.credentials, request.app.state.key,
            algorithms=["HS256"], issuer=ISSUER,
            options={"require": ["sub", "role", "iss", "iat", "exp"]},
        )
    except jwt.InvalidTokenError:
        raise unauthorized() from None
    role = claims["role"]
    if not isinstance(role, str) or role not in COLLECTIONS or not ObjectId.is_valid(claims["sub"]):
        raise unauthorized()
    scope = {"_id": ObjectId(claims["sub"])}
    if role != "super_admin":
        if not isinstance(claims.get("college_id"), str) or not claims["college_id"]:
            raise unauthorized()
        scope["college_id"] = claims["college_id"]
    if role == "college_admin":
        if not isinstance(claims.get("admin_id"), str):
            raise unauthorized()
        scope.update(admin_id=claims["admin_id"], role="college_admin")
    # The signed department records the assignment at login. Always enforce
    # the current database assignment, including changes made mid-session.
    user = await db[COLLECTIONS[role]].find_one(scope, {"password_hash": 0})
    if not user or claims.get("college_id") != user.get("college_id"):
        raise unauthorized()
    if role == "college_admin" and not admin_login_enabled(user):
        raise unauthorized()
    if role != "super_admin":
        tenant = {"college_id": user["college_id"], "is_verified": True}
        tenant["allowed_email_domains"] = email_domain(user["email"])
        if not await db.colleges.find_one(tenant, {"_id": 1}):
            raise unauthorized()
    return {**user, "role": role}


async def require_super_admin(user=Depends(current_user)) -> dict:
    if user["role"] != "super_admin":
        raise HTTPException(403, "Super admin access required.")
    return user


async def get_verified_college_admin(user=Depends(current_user)) -> dict:
    if user["role"] != "college_admin":
        raise HTTPException(403, "College admin access required.")
    if (user.get("verification_status") != "VERIFIED" or user.get("is_verified") is not True
            or user.get("status") != "approved"):
        raise HTTPException(403, "Your account is awaiting Super Admin verification. "
                            "Document uploads will unlock once approved.")
    return user


async def get_current_student(user=Depends(current_user)) -> dict:
    if user["role"] != "student" or not user.get("college_id"):
        raise HTTPException(403, "Student access required.")
    department = user.get("department")
    if not isinstance(department, str) or not department.strip():
        raise HTTPException(403, "Ask your college admin to complete your profile.")
    return user
