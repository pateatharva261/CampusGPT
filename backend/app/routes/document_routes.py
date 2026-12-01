
from pathlib import Path
from uuid import uuid4

from fastapi import (
    APIRouter,
    UploadFile,
    File,
    Form,
    HTTPException,
    Depends
)

from app.auth.dependencies import get_current_user

from app.services.file_service import save_pdf
from app.services.ingestion_service import ingest_document
from app.services.document_service import (
    get_all_documents,
    get_document_by_id
)
from app.services.deletion_service import delete_document_completely
from app.services.version_service import update_document_version


router = APIRouter(
    prefix="/api/documents",
    tags=["Documents"]
)


# ==========================================
# AUTHORIZATION HELPERS
# ==========================================

def require_admin(user):
    if user.get("role") != "admin":
        raise HTTPException(
            status_code=403,
            detail="Only administrators can perform this operation."
        )


def check_document_access(document, user):
    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    if (
        document.get("university_id") != user.get("university_id")
        or document.get("college_id") != user.get("college_id")
        or document.get("department_id") != user.get("department_id")
    ):
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )


def format_datetime(value):
    if value is None:
        return None

    return value.isoformat() if hasattr(value, "isoformat") else str(value)


# ==========================================
# 1. UPLOAD NEW DOCUMENT - ADMIN ONLY
# ==========================================

@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(...),
    category: str = Form(...),
    academic_year: str = Form(...),
    current_user: dict = Depends(get_current_user)
):
    require_admin(current_user)

    try:
        if not file.filename or not file.filename.lower().endswith(".pdf"):
            raise HTTPException(
                status_code=400,
                detail="Only PDF files are allowed."
            )

        university_id = current_user["university_id"]
        college_id = current_user["college_id"]
        department_id = current_user["department_id"]

        file_path = await save_pdf(
            uploaded_file=file,
            university_id=university_id,
            college_id=college_id,
            department_id=department_id
        )

        document_id = ingest_document(
            file_path=file_path,
            title=title,
            university_id=university_id,
            college_id=college_id,
            department_id=department_id,
            category=category,
            academic_year=academic_year,
            uploaded_by=current_user["email"]
        )

        return {
            "message": "Document uploaded successfully!",
            "document_id": document_id,
            "file_path": file_path
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Document upload failed: {str(error)}"
        )


# ==========================================
# 2. GET ACTIVE DOCUMENTS - USER'S DEPARTMENT
# ==========================================

@router.get("/")
def list_documents(
    current_user: dict = Depends(get_current_user)
):
    try:
        documents = get_all_documents()

        results = []

        for document in documents:

            if (
                document.get("university_id") == current_user.get("university_id")
                and document.get("college_id") == current_user.get("college_id")
                and document.get("department_id") == current_user.get("department_id")
            ):
                results.append({
                    "document_id": str(document["_id"]),
                    "title": document.get("title"),
                    "university_id": document.get("university_id"),
                    "college_id": document.get("college_id"),
                    "department_id": document.get("department_id"),
                    "category": document.get("category"),
                    "academic_year": document.get("academic_year"),
                    "active_version": document.get("active_version"),
                    "status": document.get("document_status")
                })

        return {
            "total_documents": len(results),
            "documents": results
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )


# ==========================================
# 3. GET DOCUMENT DETAILS
# ==========================================

@router.get("/{document_id}")
def get_document_details(
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    try:
        document = get_document_by_id(document_id)

        check_document_access(document, current_user)

        return {
            "document_id": str(document["_id"]),
            "title": document.get("title"),
            "university_id": document.get("university_id"),
            "college_id": document.get("college_id"),
            "department_id": document.get("department_id"),
            "category": document.get("category"),
            "academic_year": document.get("academic_year"),
            "active_version": document.get("active_version"),
            "document_status": document.get("document_status"),
            "created_at": format_datetime(document.get("created_at")),
            "updated_at": format_datetime(document.get("updated_at"))
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )


# ==========================================
# 4. GET DOCUMENT VERSION HISTORY
# ==========================================

@router.get("/{document_id}/versions")
def get_document_versions(
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    try:
        document = get_document_by_id(document_id)

        check_document_access(document, current_user)

        versions = []

        for version in document.get("versions", []):
            versions.append({
                "version": version.get("version"),
                "status": version.get("status"),
                "uploaded_at": format_datetime(
                    version.get("uploaded_at")
                ),
                "uploaded_by": version.get("uploaded_by"),
                "is_active": (
                    version.get("version")
                    == document.get("active_version")
                )
            })

        return {
            "document_id": str(document["_id"]),
            "title": document.get("title"),
            "active_version": document.get("active_version"),
            "total_versions": len(versions),
            "versions": versions
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )


# ==========================================
# 5. DELETE DOCUMENT - ADMIN ONLY
# ==========================================

@router.delete("/{document_id}")
def delete_document(
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    require_admin(current_user)

    try:
        document = get_document_by_id(document_id)

        check_document_access(document, current_user)

        return delete_document_completely(document_id)

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Document deletion failed: {str(error)}"
        )


# ==========================================
# 6. UPLOAD NEW VERSION - ADMIN ONLY
# ==========================================

@router.post("/{document_id}/versions")
async def upload_new_version(
    document_id: str,
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):
    require_admin(current_user)

    file_path = None

    try:
        document = get_document_by_id(document_id)

        check_document_access(document, current_user)

        if not file.filename or not file.filename.lower().endswith(".pdf"):
            raise HTTPException(
                status_code=400,
                detail="Only PDF files are allowed."
            )

        staging_folder = Path("staging")
        staging_folder.mkdir(parents=True, exist_ok=True)

        safe_filename = f"{uuid4().hex}_{Path(file.filename).name}"
        file_path = staging_folder / safe_filename

        with file_path.open("wb") as destination:
            while content := await file.read(1024 * 1024):
                destination.write(content)

        await file.close()

        return update_document_version(
            document_id=document_id,
            new_file_path=str(file_path),
            uploaded_by=current_user["email"]
        )

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Version update failed: {str(error)}"
        )
