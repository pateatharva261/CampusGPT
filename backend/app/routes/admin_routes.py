
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.auth.dependencies import get_current_user
from app.services.user_service import (
    get_organization_students,
    set_organization_student_status,
)

router = APIRouter(prefix="/api/admin", tags=["Administration"])


def require_admin(current_user: dict = Depends(get_current_user)):
    if current_user.get("role") != "admin":
        raise HTTPException(
            status_code=403,
            detail="Only administrators can manage users."
        )
    return current_user


class StudentStatusRequest(BaseModel):
    active: bool


def format_datetime(value):
    return value.isoformat() if hasattr(value, "isoformat") else None


@router.get("/users")
def list_organization_users(admin: dict = Depends(require_admin)):
    users = get_organization_students(admin)

    return {
        "total_users": len(users),
        "users": [
            {
                "user_id": str(user["_id"]),
                "full_name": user.get("full_name"),
                "email": user.get("email"),
                "role": user.get("role"),
                "account_status": user.get("account_status", "active"),
                "university_name": user.get("university_name"),
                "college_name": user.get("college_name"),
                "department_name": user.get("department_name"),
                "created_at": format_datetime(user.get("created_at")),
            }
            for user in users
        ],
    }


@router.patch("/users/{user_id}/status")
def update_organization_user_status(
    user_id: str,
    data: StudentStatusRequest,
    admin: dict = Depends(require_admin),
):
    try:
        status = set_organization_student_status(
            admin,
            user_id,
            data.active
        )

        return {
            "message": "Student account status updated.",
            "user_id": user_id,
            "account_status": status,
        }

    except ValueError as error:
        status_code = 400 if str(error) == "Invalid user ID." else 404
        raise HTTPException(
            status_code=status_code,
            detail=str(error)
        )
