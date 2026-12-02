
from pathlib import Path
from uuid import uuid4
import re

from fastapi import (
    APIRouter,
    UploadFile,
    File,
    Form,
    HTTPException,
    Depends,
)
from fastapi.responses import FileResponse

from app.auth.dependencies import get_current_user

from app.services.file_service import save_pdf, validate_uploaded_pdf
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


def get_active_pdf_path(document_id, user):
    """Return a verified path for the active PDF, without exposing it."""
    document = get_document_by_id(document_id)
    check_document_access(document, user)

    if document.get("document_status") != "active":
        raise HTTPException(status_code=404, detail="Document not found.")

    active_version = document.get("active_version")
    version = next(
        (
            item for item in document.get("versions", [])
            if item.get("version") == active_version
            and item.get("status") == "active"
        ),
        None,
    )
    if not version or not version.get("file_path"):
        raise HTTPException(status_code=404, detail="PDF file not found.")

    project_root = Path(__file__).resolve().parents[3]
    backend_root = project_root / "backend"
    allowed_roots = (
        backend_root / "uploads",
        backend_root / "staging",
        project_root / "uploads",
        project_root / "staging",
    )

    try:
        pdf_path = Path(version["file_path"]).resolve(strict=True)
    except (OSError, RuntimeError, TypeError, ValueError):
        raise HTTPException(status_code=404, detail="PDF file not found.")

    if not pdf_path.is_file() or not any(
        pdf_path.is_relative_to(root.resolve()) for root in allowed_roots
    ):
        raise HTTPException(status_code=404, detail="PDF file not found.")

    if pdf_path.suffix.lower() != ".pdf":
        raise HTTPException(status_code=404, detail="PDF file not found.")

    try:
        with pdf_path.open("rb") as pdf_file:
            if pdf_file.read(5) != b"%PDF-":
                raise HTTPException(status_code=404, detail="PDF file not found.")
    except OSError:
        raise HTTPException(status_code=404, detail="PDF file not found.")

    # Uploads are stored with a random prefix; return a friendly, safe filename.
    filename = re.sub(r"^[0-9a-fA-F]{32}_", "", pdf_path.name)
    filename = Path(filename).name
    return pdf_path, filename


def pdf_response(document_id, current_user, disposition):
    pdf_path, filename = get_active_pdf_path(document_id, current_user)
    return FileResponse(
        path=pdf_path,
        media_type="application/pdf",
        filename=filename,
        content_disposition_type=disposition,
        headers={"X-Content-Type-Options": "nosniff"},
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
    file_path = None
    ingestion_succeeded = False

    try:
        await validate_uploaded_pdf(file)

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
        ingestion_succeeded = True

        return {
            "message": "Document uploaded successfully!",
            "document_id": document_id,
        }

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail="Document upload failed. Please check the PDF and try again."
        )
    finally:
        await file.close()
        if file_path and not ingestion_succeeded:
            Path(file_path).unlink(missing_ok=True)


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

@router.get("/{document_id}/pdf", response_class=FileResponse)
def view_document_pdf(
    document_id: str,
    current_user: dict = Depends(get_current_user),
):
    return pdf_response(document_id, current_user, "inline")


@router.get("/{document_id}/download", response_class=FileResponse)
def download_document_pdf(
    document_id: str,
    current_user: dict = Depends(get_current_user),
):
    return pdf_response(document_id, current_user, "attachment")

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

        if document.get("document_status") != "active":
            raise HTTPException(status_code=404, detail="Document not found.")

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
    academic_year: str | None = Form(default=None),
    current_user: dict = Depends(get_current_user)
):
    require_admin(current_user)

    file_path = None
    version_update_succeeded = False

    try:
        document = get_document_by_id(document_id)

        check_document_access(document, current_user)

        await validate_uploaded_pdf(file)

        staging_folder = Path("staging")
        staging_folder.mkdir(parents=True, exist_ok=True)

        safe_filename = f"{uuid4().hex}_{Path(file.filename).name}"
        file_path = staging_folder / safe_filename

        with file_path.open("wb") as destination:
            while content := await file.read(1024 * 1024):
                destination.write(content)

        result = update_document_version(
            document_id=document_id,
            new_file_path=str(file_path),
            uploaded_by=current_user["email"],
            academic_year=academic_year,
        )
        version_update_succeeded = True
        return result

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
            detail="Version update failed. Please check the PDF and try again."
        )
    finally:
        await file.close()
        if file_path and not version_update_succeeded:
            file_path.unlink(missing_ok=True)
