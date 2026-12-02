
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user
from app.services.chat_service import (
    create_chat_session,
    save_chat_message,
    get_user_chat_sessions,
    get_chat_messages,
    update_chat_title
)

from app.rag.embeddings import get_embedding_model
from app.rag.retriever import create_retriever
from app.rag.llm import get_llm
from app.rag.rag_chain import generate_answer


router = APIRouter(
    prefix="/api/chat",
    tags=["Student Chat"]
)


def require_student(current_user: dict = Depends(get_current_user)):
    """Keep the chat and personal history APIs student-only."""
    if current_user.get("role") != "student":
        raise HTTPException(
            status_code=403,
            detail="Only student accounts can access chat.",
        )
    return current_user


# Cache models so they are not reloaded for every question
@lru_cache(maxsize=1)
def get_cached_embedding_model():
    return get_embedding_model()


@lru_cache(maxsize=1)
def get_cached_llm():
    return get_llm()


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    session_id: str | None = None


class RenameChatRequest(BaseModel):
    title: str = Field(min_length=1, max_length=100)


# ==========================================
# 1. ASK A QUESTION
# ==========================================

@router.post("/ask")
def ask_question(
    data: ChatRequest,
    current_user: dict = Depends(require_student)
):
    question = data.question.strip()

    if not question:
        raise HTTPException(
            status_code=400,
            detail="Question cannot be empty."
        )

    try:
        # Create or validate chat session
        if data.session_id:
            session_id = data.session_id
        else:
            session_id = create_chat_session(current_user)

        # Retrieve only the authenticated user's organization data
        embedding_model = get_cached_embedding_model()

        retriever = create_retriever(
            embedding_model=embedding_model,
            k=4,
            university_id=current_user["university_id"],
            college_id=current_user["college_id"],
            department_id=current_user["department_id"]
        )

        llm = get_cached_llm()

        # Save student question
        save_chat_message(
            session_id=session_id,
            user=current_user,
            role="user",
            content=question
        )

        # Generate grounded answer
        result = generate_answer(
            question=question,
            retriever=retriever,
            llm=llm
        )

        answer = result["answer"]
        sources = result["sources"]

        # Save assistant response and citations
        save_chat_message(
            session_id=session_id,
            user=current_user,
            role="assistant",
            content=answer,
            sources=sources
        )

        return {
            "session_id": session_id,
            "question": question,
            "answer": answer,
            "sources": sources
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to generate answer: {str(error)}"
        )


# ==========================================
# 2. GET ALL CHAT SESSIONS
# ==========================================

@router.get("/sessions")
def list_chat_sessions(
    current_user: dict = Depends(require_student)
):
    try:
        sessions = get_user_chat_sessions(current_user)

        return {
            "total_sessions": len(sessions),
            "sessions": [
                {
                    "session_id": str(session["_id"]),
                    "title": session.get("title"),
                    "created_at": session["created_at"].isoformat(),
                    "updated_at": session["updated_at"].isoformat()
                }
                for session in sessions
            ]
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )


# ==========================================
# 3. GET MESSAGES OF A CHAT SESSION
# ==========================================

@router.get("/sessions/{session_id}/messages")
def list_chat_messages(
    session_id: str,
    current_user: dict = Depends(require_student)
):
    try:
        messages = get_chat_messages(
            session_id=session_id,
            user=current_user
        )

        return {
            "session_id": session_id,
            "total_messages": len(messages),
            "messages": [
                {
                    "message_id": str(message["_id"]),
                    "role": message["role"],
                    "content": message["content"],
                    "sources": message.get("sources", []),
                    "created_at": message["created_at"].isoformat()
                }
                for message in messages
            ]
        }

    except ValueError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )


# ==========================================
# 4. RENAME CHAT SESSION
# ==========================================

@router.patch("/sessions/{session_id}")
def rename_chat_session(
    session_id: str,
    data: RenameChatRequest,
    current_user: dict = Depends(require_student)
):
    try:
        update_chat_title(
            session_id=session_id,
            user=current_user,
            title=data.title
        )

        return {
            "message": "Chat title updated successfully.",
            "session_id": session_id,
            "title": data.title.strip()[:100]
        }

    except ValueError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )
