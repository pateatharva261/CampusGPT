
from fastapi import FastAPI

from app.routes.document_routes import router as document_router
from app.routes.auth_routes import router as auth_router
from app.routes.chat_routes import router as chat_router

app = FastAPI(
    title="CampusGPT API",
    description="University Knowledge Assistant using RAG",
    version="1.0.0"
)

# Register document routes
app.include_router(document_router)

# Register authentication routes
app.include_router(auth_router)

# Register student chat routes
app.include_router(chat_router)


@app.get("/")
def home():
    return {
        "message": "Welcome to CampusGPT API!",
        "status": "Running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }
