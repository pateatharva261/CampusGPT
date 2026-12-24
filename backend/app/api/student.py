"""Student-only document search, PDF delivery and private chat history."""

import json
import logging
from datetime import datetime, timezone
from typing import Annotated

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool

from ..core.academic_catalog import normalize
from ..rag import retriever as rag
from .college_admin import upload_directory
from ..core.database import get_db
from ..core.models import ChatTurn, SessionOut, StudentQuery
from ..core.security import get_current_student

router = APIRouter(prefix="/student", tags=["Student"])
Student = Annotated[dict, Depends(get_current_student)]
logger = logging.getLogger(__name__)


def _owner(student: dict) -> dict:
    return {"college_id": student["college_id"], "student_id": student["_id"],
            "department": normalize(student["department"])}


def _active_documents(student: dict) -> dict:
    return {"college_id": student["college_id"], "status": "active", "stage": "indexed",
            "department": normalize(student["department"])}


async def _sources(db, data: StudentQuery, student: dict):
    department = normalize(student["department"])
    allowed = await rag.fetch_active_documents(db, student["college_id"], department)
    active_doc_ids = list(allowed.keys())
    matches = await run_in_threadpool(
        rag.retrieve_sources,
        data.question,
        student["college_id"],
        department,
        active_doc_ids=active_doc_ids,
    )
    if not allowed or not matches:
        return []
    # MongoDB is the single source of truth for active documents; verify
    # tenant and document metadata before any text is sent to Groq.
    authorized = [
        doc for doc in matches
        if (row := allowed.get(str(doc.metadata.get("doc_id", ""))))
        and doc.metadata.get("college_id") == student["college_id"]
        and normalize(str(doc.metadata.get("department", ""))) == normalize(row["department"])
        and all(row[key] == doc.metadata.get(key) for key in ("filename", "academic_year"))
    ]
    return await run_in_threadpool(rag.restore_tables, authorized, upload_directory(student["college_id"]))


def _event(step: str, **fields) -> str:
    payload = json.dumps({"step": step, **fields}, ensure_ascii=False)
    return f"data: {payload}\n\n"


@router.post("/query", response_class=StreamingResponse,
             responses={200: {"content": {"text/event-stream": {}}}})
async def query(data: StudentQuery, current_student: Student, db=Depends(get_db)):
    owner = _owner(current_student)
    college_id = owner["college_id"]
    if data.session_id is None:
        session_id = ObjectId()
    else:
        if not ObjectId.is_valid(data.session_id):
            raise HTTPException(404, "Session not found.")
        session_id = ObjectId(data.session_id)
        if not await db.chat_sessions.find_one({**owner, "_id": session_id}, {"_id": 1}):
            raise HTTPException(404, "Session not found.")

    async def events():
        try:
            yield _event("embedding")
            sources = await _sources(db, data, current_student)
            yield _event("retrieving", sources_found=len(sources))
            yield _event("generating")
            if sources:
                answer, citations = await run_in_threadpool(rag.generate_answer, data.question, sources)
            else:
                answer, citations = rag.NO_ANSWER, []
            if answer == rag.NO_ANSWER:
                await db.unanswered_queries.insert_one({
                    "college_id": college_id, "question": data.question,
                    "department": owner["department"], "academic_year": None,
                    "created_at": datetime.now(timezone.utc),
                })

            now = datetime.now(timezone.utc)
            turn = ChatTurn(question=data.question, answer=answer, sources=citations,
                            sources_found=len(sources), created_at=now)
            if data.session_id is None:
                await db.chat_sessions.insert_one({
                    **owner, "_id": session_id, "messages": [turn.model_dump()], "updated_at": now,
                })
            else:
                result = await db.chat_sessions.update_one(
                    {**owner, "_id": session_id},
                    {"$push": {"messages": turn.model_dump()}, "$set": {"updated_at": now}},
                )
                if not result.matched_count:
                    raise RuntimeError("Session no longer available.")
            yield _event("final", answer=answer, sources=citations, session_id=str(session_id))
        except rag.ModelUnavailable:
            yield _event("error", message="The answer service has no available model. Please contact your college admin.")
        except Exception as exc:
            # HTTP headers have already been sent. Do not expose prompts or service errors.
            logger.error("Student query failed (%s)", type(exc).__name__)
            yield _event("error", message="Unable to complete the query. Please try again.")

    return StreamingResponse(
        events(), media_type="text/event-stream",
        headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
    )


@router.get("/pdf/{filename}", response_class=FileResponse,
            responses={200: {"content": {"application/pdf": {}}}})
async def pdf(filename: str, current_student: Student, doc_id: str | None = None, db=Depends(get_db)):
    missing = HTTPException(404, "PDF not found.")
    if not filename.lower().endswith(".pdf") or "/" in filename or "\\" in filename or not filename.isprintable():
        raise missing
    college_id = current_student["college_id"]
    scope = {**_active_documents(current_student), "filename": filename}
    if doc_id is not None:
        if not ObjectId.is_valid(doc_id):
            raise missing
        scope["_id"] = ObjectId(doc_id)
    matches = await db.documents.find(scope, {"_id": 1}).limit(2).to_list(length=2)
    if not matches:
        raise missing
    if len(matches) > 1:
        raise HTTPException(409, "Multiple PDFs share this name. Supply the citation's doc_id.")

    # Resolve a server-generated storage ID, never a user-supplied path.
    directory = upload_directory(college_id)
    oid = matches[0]["_id"]
    if not isinstance(oid, ObjectId):
        raise missing
    path = directory / f"{oid}.pdf"
    if path.resolve() != path or not path.is_file():
        raise missing
    return FileResponse(
        path, media_type="application/pdf", filename=filename, content_disposition_type="inline",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/sessions", response_model=list[SessionOut])
async def sessions(
    current_student: Student, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
    db=Depends(get_db),
):
    cursor = db.chat_sessions.find(_owner(current_student), {"messages": 1, "updated_at": 1})
    rows = await cursor.sort("updated_at", -1).skip(offset).limit(limit).to_list(length=limit)
    return [{**row, "session_id": str(row["_id"])} for row in rows]
