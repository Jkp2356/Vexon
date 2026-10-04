from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import Base, engine
from app.logging_config import setup_logging
from app.routers import auth, chat, conversations, uploads
from app.services.ollama_service import check_ollama_health

setup_logging()

# Auth + chat history tables (SQLite file, created on first run).
Base.metadata.create_all(bind=engine)

Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)


def _fail_interrupted_uploads() -> None:
    """Files left in "processing" by a server restart will never finish (their
    background task died with the process); mark them failed so the UI doesn't
    wait on them forever."""
    from app.database import SessionLocal
    from app.models import Attachment

    db = SessionLocal()
    try:
        stale = db.query(Attachment).filter(Attachment.status == "processing").all()
        for att in stale:
            att.status = "error"
            att.error_message = "Processing was interrupted by a server restart. Please upload the file again."
        if stale:
            db.commit()
    finally:
        db.close()


_fail_interrupted_uploads()

app = FastAPI(
    title="AI Chatbot Backend",
    description="FastAPI + Ollama streaming chat, with accounts, persistent history, "
    "and image/document understanding via Gemma 3.",
    version="0.3.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(conversations.router)
app.include_router(chat.router)
app.include_router(uploads.router)


@app.get("/health")
async def health():
    ollama_ok = await check_ollama_health()
    return {
        "status": "ok",
        "ollama_connected": ollama_ok,
        "model": settings.OLLAMA_MODEL,
    }


@app.get("/")
async def root():
    return {"message": "AI Chatbot backend is running. See /docs for API docs."}
