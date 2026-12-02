
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes.document_routes import router as document_router
from app.routes.auth_routes import router as auth_router
from app.routes.chat_routes import router as chat_router
from app.routes.admin_routes import router as admin_router

app = FastAPI(
    title="CampusGPT API",
    description="University Knowledge Assistant using RAG",
    version="1.0.0"
)

# Allow React frontend to communicate with FastAPI
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(document_router)
app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(admin_router)


@app.get("/")
def home():
    return {"message": "Welcome to CampusGPT API!", "status": "Running"}


@app.get("/health")
def health_check():
    return {"status": "healthy"}
