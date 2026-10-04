"""
Upload endpoint: accepts a file, saves it, extracts/OCRs/chunks/embeds it,
and returns attachment metadata the frontend can render as a chat chip and
later reference by ID in a /api/chat request.
"""
import logging
import mimetypes
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.deps import get_current_user
from app.models import Attachment, Conversation, User
from app.schemas.upload import AttachmentOut
from app.services import file_processing
from app.services.rag_service import process_document_in_background

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/uploads", tags=["uploads"])

UPLOAD_DIR = Path(settings.UPLOAD_DIR)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


@router.post("", response_model=AttachmentOut)
async def upload_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    conversation_id: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if conversation_id:
        convo = (
            db.query(Conversation)
            .filter(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
            .first()
        )
        if not convo:
            raise HTTPException(status_code=404, detail="Conversation not found.")

    try:
        file_type = file_processing.detect_file_type(file.filename or "upload")
    except file_processing.UnsupportedFileError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    mime_type = file.content_type or mimetypes.guess_type(file.filename or "")[0]
    ext = Path(file.filename or "").suffix.lower()
    stored_name = f"{uuid.uuid4()}{ext}"
    storage_path = UPLOAD_DIR / stored_name

    # Stream to disk in 1 MB pieces instead of loading the whole file into
    # memory, and stop as soon as the size limit is exceeded.
    max_bytes = int(settings.MAX_UPLOAD_MB * 1024 * 1024)
    total = 0
    try:
        with open(storage_path, "wb") as out:
            while True:
                piece = await file.read(1024 * 1024)
                if not piece:
                    break
                total += len(piece)
                if total > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File is too large (over {settings.MAX_UPLOAD_MB:.0f} MB limit).",
                    )
                out.write(piece)
    except HTTPException:
        storage_path.unlink(missing_ok=True)
        raise
    if total == 0:
        storage_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="That file is empty.")
    size_mb = total / (1024 * 1024)

    attachment = Attachment(
        user_id=current_user.id,
        conversation_id=conversation_id,
        filename=file.filename or stored_name,
        file_type=file_type,
        mime_type=mime_type,
        storage_path=str(storage_path),
        size_bytes=total,
        status="processing",
    )
    db.add(attachment)
    db.commit()
    db.refresh(attachment)

    logger.info("Uploaded %s (%s, %.2f MB) -> attachment %s", attachment.filename, file_type, size_mb, attachment.id)

    if file_type == "image":
        # Images are a single quick OCR pass: finish before responding.
        try:
            await run_in_threadpool(_process_image_sync, attachment, db)
        except Exception:
            logger.error("Unhandled error while processing attachment %s", attachment.id, exc_info=True)
            attachment.status = "error"
            attachment.error_message = "Something went wrong while processing this file."
            db.commit()
    else:
        # Documents (especially big or scanned PDFs: OCR, chunking, embedding)
        # can take a long time. Respond immediately with status "processing"
        # and let the frontend poll GET /api/uploads/{id} until it's ready.
        background_tasks.add_task(process_document_in_background, attachment.id)

    db.refresh(attachment)
    return attachment


def _process_image_sync(attachment: Attachment, db: Session) -> None:
    """Images just get OCR'd synchronously (fast); the raw bytes are read
    again at send-time for the vision payload, so we don't need to persist
    the base64 here."""
    try:
        result = file_processing.extract_image(Path(attachment.storage_path), attachment.mime_type)
        attachment.extracted_text = result.full_text
        attachment.status = "ready"
    except file_processing.ExtractionError as exc:
        attachment.status = "error"
        attachment.error_message = str(exc)
    except Exception:
        logger.error("Unexpected error OCR'ing image attachment %s", attachment.id, exc_info=True)
        attachment.status = "error"
        attachment.error_message = "Something went wrong while reading this image."
    db.commit()


@router.get("/{attachment_id}", response_model=AttachmentOut)
async def get_attachment(
    attachment_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Lets the frontend poll status for a large file still processing."""
    attachment = (
        db.query(Attachment)
        .filter(Attachment.id == attachment_id, Attachment.user_id == current_user.id)
        .first()
    )
    if not attachment:
        raise HTTPException(status_code=404, detail="Attachment not found.")
    return attachment


@router.get("/{attachment_id}/file")
async def get_attachment_file(
    attachment_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Serves the raw file back for preview/download in the chat UI."""
    attachment = (
        db.query(Attachment)
        .filter(Attachment.id == attachment_id, Attachment.user_id == current_user.id)
        .first()
    )
    if not attachment:
        raise HTTPException(status_code=404, detail="Attachment not found.")

    path = Path(attachment.storage_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="The stored file is missing.")

    return FileResponse(
        path=str(path),
        media_type=attachment.mime_type or "application/octet-stream",
        filename=attachment.filename,
    )
