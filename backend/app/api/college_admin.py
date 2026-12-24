"""College-scoped document ingestion, visibility controls and admin reports."""

import asyncio
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, BinaryIO, Literal

from anyio import from_thread
from bson import ObjectId
from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Query, Request, UploadFile
from fastapi.routing import APIRoute
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from starlette.concurrency import run_in_threadpool

from ..core.academic_catalog import ALL_YEARS, GENERAL, catalog_entry, normalize
from ..core.config import storage_path
from ..core.database import get_db
from ..core.models import (
    CatalogCreate, CatalogItem, CatalogStatus, DepartmentAssignment,
    DocumentOut, DocumentStatusChange, StudentOut, UnansweredQueryOut,
)
from ..core.security import bearer, current_user, get_verified_college_admin
from ..rag import ingestion as rag

router = APIRouter(prefix="/admin", tags=["College admin"])
roster = APIRouter(prefix="/college-admin", tags=["College admin"])
Admin = Annotated[dict, Depends(get_verified_college_admin)]
UPLOAD_ROOT = storage_path("UPLOAD_DIR", "./uploads")
MAX_PDF_BYTES = 25 * 1024 * 1024
logger = logging.getLogger(__name__)


Catalog = Literal["departments", "academic-years"]


def collection_name(catalog: Catalog) -> str:
    return "departments" if catalog == "departments" else "academic_years"


async def active_name(db, code: str, catalog: Catalog, value: str) -> str:
    item = await db[collection_name(catalog)].find_one(
        {"college_id": code, "key": normalize(value).casefold(), "active": True}, {"name": 1}
    )
    if not item:
        label = "department" if catalog == "departments" else "academic year"
        raise HTTPException(422, f"Select an active {label} from your college.")
    return normalize(item["name"])


def public_item(row):
    return {**row, "id": str(row["_id"])}


async def _institutional_student_scope(db, college_id: str) -> dict:
    """Apply the same live eligibility checks to listing and department changes."""
    college = await db.colleges.find_one(
        {"college_id": college_id, "is_verified": True}, {"allowed_email_domains": 1}
    )
    domains = college.get("allowed_email_domains", []) if college else []
    if not domains:
        raise HTTPException(403, "College has no verified email domains.")
    allowed = "|".join(re.escape(domain) for domain in domains)
    return {
        "college_id": college_id,
        "email": {"$regex": rf"\A[^@\s]+@(?:{allowed})\z", "$options": "i"},
    }


@router.patch("/students/{student_id}/department", response_model=StudentOut)
async def assign_department(student_id: str, data: DepartmentAssignment, admin: Admin, db=Depends(get_db)):
    code = admin["college_id"]
    if not ObjectId.is_valid(student_id):
        raise HTTPException(404, "Student not found.")
    department = await active_name(db, code, "departments", data.department)
    student = await db.students.find_one_and_update(
        {**await _institutional_student_scope(db, code), "_id": ObjectId(student_id)},
        {"$set": {"department": department}},
        projection={"name": 1, "college_id": 1, "email": 1, "department": 1},
        return_document=ReturnDocument.AFTER,
    )
    if not student:
        raise HTTPException(404, "Student not found.")
    return {**student, "student_id": student_id}


@router.get("/academics/{catalog}", response_model=list[CatalogItem])
async def get_catalog(catalog: Catalog, admin: Admin, offset: int = Query(0, ge=0),
                      limit: int = Query(100, ge=1, le=100), db=Depends(get_db)):
    cursor = db[collection_name(catalog)].find({"college_id": admin["college_id"]})
    rows = await cursor.sort("_id", 1).skip(offset).limit(limit).to_list(length=limit)
    return [public_item(row) for row in rows]


@router.post("/academics/{catalog}", response_model=CatalogItem, status_code=201)
async def create_item(catalog: Catalog, data: CatalogCreate, admin: Admin, db=Depends(get_db)):
    row = catalog_entry(admin["college_id"], data.name)
    limit = 120 if catalog == "departments" else 40
    if not row["name"] or len(row["name"]) > limit or not row["name"].isprintable():
        raise HTTPException(422, f"Use a name between 1 and {limit} printable characters.")
    if row["key"] in (GENERAL.casefold(), ALL_YEARS.casefold()):
        raise HTTPException(409, "That name is reserved.")
    try:
        await db[collection_name(catalog)].insert_one(row)
    except DuplicateKeyError:
        raise HTTPException(409, "This name already exists. Restore it if it is archived.") from None
    return public_item(row)


@router.patch("/academics/{catalog}/{item_id}", response_model=CatalogItem)
async def set_active(catalog: Catalog, item_id: str, data: CatalogStatus, admin: Admin, db=Depends(get_db)):
    if not ObjectId.is_valid(item_id):
        raise HTTPException(404, "Entry not found.")
    scope = {"_id": ObjectId(item_id), "college_id": admin["college_id"]}
    if catalog == "departments" and not data.active:
        scope["key"] = {"$ne": GENERAL.casefold()}
    row = await db[collection_name(catalog)].find_one_and_update(
        scope, {"$set": {"active": data.active}}, return_document=ReturnDocument.AFTER,
    )
    if not row:
        raise HTTPException(404, "Entry not found or protected.")
    return public_item(row)


def upload_directory(college_id: str) -> Path:
    """Resolve the same college directory for both uploads and authorized reads."""
    if (not re.fullmatch(r"[\w-][\w .-]{0,79}", college_id)
            or college_id.endswith((".", " "))
            or re.match(r"(?i)^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", college_id)):
        raise HTTPException(422, "College ID cannot be used as an upload directory.")
    directory = (UPLOAD_ROOT / college_id).resolve()
    if directory != UPLOAD_ROOT.resolve() / college_id:
        raise HTTPException(422, "Invalid upload directory.")
    return directory


def _save_pdf(stream: BinaryIO, college_id: str, doc_id: str) -> Path:
    # Neither the supplied filename nor a path supplied by the caller is used on disk.
    directory = upload_directory(college_id)
    if stream.read(5) != b"%PDF-":
        raise HTTPException(415, "Expected a PDF file.")
    stream.seek(0)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{doc_id}.pdf"
    size = 0
    with path.open("xb") as target:
        try:
            while block := stream.read(1024 * 1024):
                size += len(block)
                if size > MAX_PDF_BYTES:
                    raise HTTPException(413, "PDF exceeds the 25 MiB limit.")
                target.write(block)
        except Exception:
            target.close()
            path.unlink(missing_ok=True)
            raise
    return path


def _scope(doc_id: str, college_id: str) -> dict:
    if not ObjectId.is_valid(doc_id):
        raise HTTPException(404, "Document not found.")
    return {"_id": ObjectId(doc_id), "college_id": college_id}


async def _document(db, scope: dict) -> dict:
    document = await db.documents.find_one(scope)
    if not document:
        raise HTTPException(404, "Document not found.")
    return {**document, "doc_id": str(document["_id"])}


async def _ingest(db, lock: asyncio.Lock, document: dict, path: Path) -> None:
    college_id, doc_id = document["college_id"], str(document["_id"])
    scope = _scope(doc_id, college_id)
    stage = "extracting"

    async def progress(value: str, **fields):
        nonlocal stage
        stage = value
        result = await db.documents.update_one(scope, {"$set": {
            "stage": value, "updated_at": datetime.now(timezone.utc), **fields,
        }})
        if not result.matched_count:
            raise RuntimeError("Upload record no longer exists.")

    async with lock:
        try:
            # Run PyMuPDF and embeddings off the event loop. Motor updates must
            # run back on the API's loop so that polling sees each actual stage.
            count = await run_in_threadpool(
                rag.ingest_pdf, path, college_id, document["department"], document["academic_year"],
                doc_id=doc_id, filename=document["filename"],
                on_stage=lambda value: from_thread.run(progress, value),
            )
            await progress("indexed", chunk_count=count)
        except Exception:
            logger.exception("Ingestion failed for %s during %s", doc_id, stage)
            if stage in ("embedding", "indexed"):
                try:
                    await run_in_threadpool(rag.discard_document, college_id, doc_id)
                except Exception:
                    logger.exception("Could not clean up Chroma chunks for %s", doc_id)
            message = ("Cannot extract text. Check for a damaged, encrypted or scanned PDF."
                       if stage == "extracting" else "Indexing failed. Check the backend logs.")
            await progress("failed", error=message, status="archived")


class UploadRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def guarded(request: Request):
            # Check before Starlette reads or spools any multipart file. The regular
            # dependency also rechecks the live binding after the transfer.
            user = await current_user(request, await bearer(request), get_db(request))
            await get_verified_college_admin(user)
            return await handler(request)

        return guarded


uploads = APIRouter(route_class=UploadRoute, tags=["College admin"])


@uploads.post("/documents/upload", status_code=202, response_model=DocumentOut)
@uploads.post("/admin/upload", status_code=202, response_model=DocumentOut, include_in_schema=False)
async def upload(
    request: Request, background_tasks: BackgroundTasks, admin: Admin, file: UploadFile,
    department: Annotated[str, Form(min_length=1, max_length=120)],
    academic_year: Annotated[str, Form(min_length=1, max_length=40)],
    db=Depends(get_db),
):
    filename = (file.filename or "").replace("\\", "/").split("/")[-1].strip()
    if not filename.lower().endswith(".pdf") or len(filename) > 255 or not filename.isprintable():
        raise HTTPException(415, "Provide a valid PDF filename.")
    department = await active_name(db, admin["college_id"], "departments", department)
    academic_year = await active_name(db, admin["college_id"], "academic-years", academic_year)
    if file.size is not None and file.size > MAX_PDF_BYTES:
        raise HTTPException(413, "PDF exceeds the 25 MiB limit.")
    college_id, oid = admin["college_id"], ObjectId()
    path = await run_in_threadpool(_save_pdf, file.file, college_id, str(oid))
    now = datetime.now(timezone.utc)
    document = {
        "_id": oid, "college_id": college_id, "filename": filename,
        "department": normalize(department), "academic_year": normalize(academic_year),
        "uploaded_by": admin["admin_id"], "stage": "extracting", "status": "active",
        "chunk_count": 0, "created_at": now, "updated_at": now,
    }
    try:
        await db.documents.insert_one(document)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    background_tasks.add_task(_ingest, db, request.app.state.ingestion_lock, document, path)
    return {**document, "doc_id": str(oid)}


@router.get("/documents", response_model=list[DocumentOut])
async def documents(
    admin: Admin, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
    db=Depends(get_db),
):
    cursor = db.documents.find({"college_id": admin["college_id"]})
    rows = await cursor.sort("_id", -1).skip(offset).limit(limit).to_list(length=limit)
    return [{**row, "doc_id": str(row["_id"])} for row in rows]


@router.get("/status/{doc_id}", response_model=DocumentOut)
async def get_status(doc_id: str, admin: Admin, db=Depends(get_db)):
    return await _document(db, _scope(doc_id, admin["college_id"]))


@router.patch("/documents/{doc_id}/status", response_model=DocumentOut)
async def change_status(
    request: Request, doc_id: str, data: DocumentStatusChange, admin: Admin, db=Depends(get_db),
):
    college_id = admin["college_id"]
    scope = _scope(doc_id, college_id)
    async with request.app.state.status_lock:
        document = await _document(db, scope)
        if document["stage"] != "indexed":
            raise HTTPException(409, "Only indexed documents can change visibility.")

        async def update_vectors(status: str):
            await run_in_threadpool(
                rag.set_document_status, college_id, str(document["_id"]), status, document["chunk_count"]
            )

        try:
            await update_vectors(data.status)
            result = await db.documents.update_one(
                scope, {"$set": {"status": data.status, "updated_at": datetime.now(timezone.utc)}}
            )
            if not result.matched_count:
                raise RuntimeError("Document disappeared during the update.")
            logger.info(
                "Updated document visibility: college_id=%s doc_id=%s department=%s status=%s chunks=%d",
                college_id, str(document["_id"]), document["department"], data.status, document["chunk_count"],
            )
        except Exception:
            logger.exception("Visibility update failed for %s", doc_id)
            try:
                await update_vectors(document["status"])
            except Exception:
                logger.exception("Could not restore Chroma metadata for %s", doc_id)
            raise HTTPException(503, "Could not synchronize document visibility.") from None
        return await _document(db, scope)


@roster.get("/students", response_model=list[StudentOut])
@router.get("/students", response_model=list[StudentOut], include_in_schema=False)
async def students(
    admin: Admin, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
    db=Depends(get_db),
):
    cursor = db.students.find(
        await _institutional_student_scope(db, admin["college_id"]),
        {"name": 1, "email": 1, "college_id": 1, "department": 1},
    )
    rows = await cursor.sort("_id", -1).skip(offset).limit(limit).to_list(length=limit)
    return [{**row, "student_id": str(row["_id"])} for row in rows]


@router.get("/unanswered-queries", response_model=list[UnansweredQueryOut])
async def unanswered_queries(
    admin: Admin, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
    db=Depends(get_db),
):
    cursor = db.unanswered_queries.find(
        {"college_id": admin["college_id"]}, {"question": 1, "department": 1, "created_at": 1}
    )
    rows = await cursor.sort("_id", -1).skip(offset).limit(limit).to_list(length=limit)
    return [{**row, "query_id": str(row["_id"])} for row in rows]
