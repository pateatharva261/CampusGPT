
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, EmailStr

from app.services.user_service import create_user, authenticate_user
from app.auth.dependencies import get_current_user

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class RegisterRequest(BaseModel):
    full_name: str
    email: EmailStr
    password: str
    university_id: str
    college_id: str
    department_id: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


# Student Registration
@router.post("/register")
def register_user(data: RegisterRequest):
    if len(data.password) < 8:
        raise HTTPException(
            status_code=400,
            detail="Password must contain at least 8 characters."
        )

    try:
        user_id = create_user(
            full_name=data.full_name,
            email=data.email,
            password=data.password,
            university_id=data.university_id,
            college_id=data.college_id,
            department_id=data.department_id
        )

        return {
            "message": "Student registered successfully.",
            "user_id": user_id
        }

    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error))


# Student Login
@router.post("/login")
def login_user(data: LoginRequest):
    result = authenticate_user(data.email, data.password)

    if not result:
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password, or account is inactive."
        )

    return result


# Get Logged-in Student Details (Protected Route)
@router.get("/me")
def get_logged_in_user(
    current_user: dict = Depends(get_current_user)
):
    return {
        "user_id": str(current_user["_id"]),
        "full_name": current_user["full_name"],
        "email": current_user["email"],
        "role": current_user["role"],
        "university_id": current_user["university_id"],
        "college_id": current_user["college_id"],
        "department_id": current_user["department_id"]
    }
