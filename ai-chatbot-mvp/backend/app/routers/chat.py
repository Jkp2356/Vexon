import base64
import logging
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.deps import get_current_user
from app.models import Attachment, Conversation, Message, User
from app.schemas.chat import ChatMessage, ChatRequest
from app.services import file_processing
from app.services.ollama_service import OllamaError, stream_chat
from app.services.rag_service import (
    is_whole_document_question,
    semantic_retrieve,
    summarize_whole_document,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _title_from_message(text: str) -> str:
    text = " ".join(text.strip().split())
    if not text:
        return "New chat"
    return text[:57] + "…" if len(text) > 57 else text


def _load_attachments(db: Session, attachment_ids: list[str], user: User) -> list[Attachment]:
    if not attachment_ids:
        return []
    attachments = (
        db.query(Attachment)
        .filter(Attachment.id.in_(attachment_ids), Attachment.user_id == user.id)
        .all()
    )
    found_ids = {a.id for a in attachments}
    missing = set(attachment_ids) - found_ids
    if missing:
        logger.warning("Chat request referenced unknown attachment id(s): %s", missing)
    return attachments


def _load_conversation_documents(db: Session, conversation_id: str, user: User) -> list[Attachment]:
    """
    Documents (non-image) already attached earlier in this conversation. The
    frontend only sends attachment_ids on the turn where a file is attached,
    so without this a follow-up like "what does page 8 say?" would silently
    lose the PDF and be answered from general knowledge.
    """
    return (
        db.query(Attachment)
        .filter(
            Attachment.conversation_id == conversation_id,
            Attachment.user_id == user.id,
            Attachment.file_type != "image",
            Attachment.status == "ready",
        )
        .order_by(Attachment.created_at)
        .all()
    )


_DOC_RULES_STRICT = (
    "Answer the user's question using ONLY the attached file content above.\n"
    "- Cite the page or slide numbers the information comes from, like (p. 4) or (pp. 4-5), "
    "using the [Page N] / [Slide N] labels. Never invent page numbers.\n"
    "- If the attached content does not contain the answer, say clearly that the document "
    "doesn't cover it. Do not fill the gap from general knowledge.\n"
    "- If a note above says a file could not be read (or only partly read), explain that "
    "to the user and do not pretend to know the unreadable content.\n"
    "- Structure the answer in clean Markdown as usual, and keep it concise."
)

_DOC_RULES_CARRIED = (
    "A document uploaded earlier in this conversation is included above. If the user's "
    "question is about that document, answer ONLY from the content above, cite pages like "
    "(p. 4), and say clearly if the document doesn't cover it. If the question is clearly "
    "unrelated to the document, ignore the document and answer normally.\n"
    "Structure the answer in clean Markdown as usual, and keep it concise."
)


_DOC_RULES_WHOLE = (
    "The notes above cover the whole file, in order. Write the final answer as a clear, "
    "point-wise explanation in Markdown that covers EVERY slide/page/topic in the notes, in order:\n"
    "- Start with one or two sentences saying what the file is about.\n"
    "- Then one `##` section per slide, page or topic (group very small related ones), each "
    "with short bullet points. **Bold** the key terms. Use a table if the file compares things "
    "and a code block for code or formulas.\n"
    "- Cite pages/slides like (p. 4) or (Slide 4) exactly as they appear in the notes; never invent them.\n"
    "- Don't drop topics and don't add facts that aren't in the notes.\n"
    "- End with a short **In short:** section (2-3 lines)."
)

# Appended to plain (non-attachment) turns. Small local models forget the
# system prompt's formatting rules after a few turns; a one-line reminder next
# to the question keeps answers consistently structured. Not persisted.
_FORMAT_REMINDER = (
    "\n\n(Reply in clean Markdown: use ## headings, bullet points, numbered steps, **bold** key "
    "terms, tables for comparisons and code blocks for code when the answer has several parts. "
    "For a simple question, answer briefly with no headings.)"
)


def _wrap_with_document_rules(
    question: str, context: str, carried_over: bool, whole: bool = False
) -> str:
    q = question.strip() or "Please explain the attached document."
    rules = _DOC_RULES_WHOLE if whole else (_DOC_RULES_CARRIED if carried_over else _DOC_RULES_STRICT)
    return (
        f"--- Attached file content ---\n{context}\n--- End of attached file content ---\n\n"
        f"{rules}\n\nUser question: {q}"
    )


async def _build_context_and_images(
    db: Session, attachments: list[Attachment], user_question: str,
    retrieval_query: str | None = None,
) -> tuple[str, list[str]]:
    """
    Turns the attachments referenced by this turn into (a) a text context
    block to prepend to the user's message and (b) a list of base64 images
    to send as vision input. Never raises -- attachment problems degrade to
    a friendly note in the context instead of failing the whole turn.
    """
    context_parts: list[str] = []
    images: list[str] = []

    documents = [a for a in attachments if a.file_type != "image"]
    image_attachments = [a for a in attachments if a.file_type == "image"]

    for att in image_attachments:
        if att.status == "error":
            context_parts.append(f"[Could not read image '{att.filename}': {att.error_message}]")
            continue
        try:
            # Normalized (JPEG, downsized) so every image format works with vision.
            images.append(
                await run_in_threadpool(file_processing.image_for_vision_b64, Path(att.storage_path))
            )
            if att.extracted_text and att.extracted_text.strip():
                context_parts.append(
                    f"[OCR text extracted from image '{att.filename}']\n{att.extracted_text.strip()}"
                )
        except OSError:
            logger.error("Could not read stored image for attachment %s", att.id, exc_info=True)
            context_parts.append(f"[Could not read the stored file for image '{att.filename}']")

    ready_docs = [a for a in documents if a.status == "ready"]
    errored_docs = [a for a in documents if a.status == "error"]
    for att in errored_docs:
        context_parts.append(f"[Could not read '{att.filename}': {att.error_message}]")
    for att in ready_docs:
        # A "ready" document can still carry a caveat (e.g. some scanned pages
        # couldn't be OCR'd); surface it so the model can be honest about it.
        if att.error_message:
            context_parts.append(f"[Note about '{att.filename}': {att.error_message}]")

    if ready_docs:
        if not user_question.strip() or is_whole_document_question(user_question):
            for att in ready_docs:
                try:
                    summary = await summarize_whole_document(att)
                    context_parts.append(f"[Full explanation of '{att.filename}']\n{summary}")
                except OllamaError as exc:
                    logger.warning("Whole-document summarization failed for %s: %s", att.id, exc)
                    context_parts.append(f"[Could not summarize '{att.filename}': {exc}]")
        else:
            try:
                retrieved = await semantic_retrieve(
                    db, ready_docs, retrieval_query or user_question
                )
                if retrieved.strip():
                    names = ", ".join(a.filename for a in ready_docs)
                    context_parts.append(f"[Relevant excerpts from {names}]\n{retrieved}")
            except OllamaError as exc:
                logger.warning("Retrieval failed: %s", exc)
                context_parts.append(f"[Could not search the uploaded document(s): {exc}]")

    return "\n\n".join(context_parts), images


@router.post("")
async def chat(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Streams a chat completion back to the client as plain text chunks.

    The frontend reads this as a ReadableStream and appends chunks to the
    in-progress assistant message as they arrive. If conversation_id is
    provided, both the new user turn and the assistant's reply are persisted
    to that conversation. If attachment_ids is provided, the referenced
    files are woven into the prompt (vision images, OCR text, and/or
    document context via the RAG pipeline) before the model ever sees it.
    """
    convo = None
    if request.conversation_id:
        convo = (
            db.query(Conversation)
            .filter(Conversation.id == request.conversation_id, Conversation.user_id == current_user.id)
            .first()
        )
        if not convo:
            raise HTTPException(status_code=404, detail="Conversation not found.")

    latest_user_message = request.messages[-1] if request.messages else None
    attachments = _load_attachments(db, request.attachment_ids, current_user)

    if request.regenerate and convo is not None:
        # Regenerating: the user turn is already persisted from the original
        # send. Just drop the stale assistant reply for that turn (if it's
        # still the last message) so we don't end up with two assistant
        # replies stacked under one user message.
        last_message = convo.messages[-1] if convo.messages else None
        if last_message is not None and last_message.role == "assistant":
            db.delete(last_message)
            db.commit()
    elif convo is not None and latest_user_message is not None and latest_user_message.role == "user":
        if not convo.messages:
            convo.title = _title_from_message(latest_user_message.content)
        user_msg_row = Message(
            conversation_id=convo.id, role="user", content=latest_user_message.content
        )
        db.add(user_msg_row)
        convo.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(user_msg_row)

        # Link any attachments from this turn onto the conversation/message
        # now that both definitely exist (they may have been uploaded before
        # the conversation was created).
        for att in attachments:
            att.conversation_id = convo.id
            att.message_id = user_msg_row.id
        if attachments:
            db.commit()

    # Build augmented messages: everything the model receives is the same
    # transcript the frontend sent, except the final user turn gets any
    # document context/OCR text appended -- the DB keeps the user's original,
    # unmodified text.
    outgoing_messages = list(request.messages)
    images: list[str] = []

    # Follow-up turns carry no attachment_ids, so fall back to the documents
    # already uploaded in this conversation (this also makes regenerate work).
    carried_over = False
    context_attachments = attachments
    if convo is not None and not any(a.file_type != "image" for a in attachments):
        prior_docs = _load_conversation_documents(db, convo.id, current_user)
        if prior_docs:
            context_attachments = attachments + prior_docs
            carried_over = True

    if context_attachments and latest_user_message is not None:
        question = latest_user_message.content
        # Short follow-ups ("and the second one?") retrieve poorly on their
        # own, so lend the previous user question to the retrieval query.
        retrieval_query = question
        if len(question.split()) < 6:
            prior_user = [m.content for m in request.messages[:-1] if m.role == "user"]
            if prior_user:
                retrieval_query = f"{prior_user[-1]} {question}"
        try:
            context_text, images = await _build_context_and_images(
                db, context_attachments, question, retrieval_query=retrieval_query
            )
        except Exception:
            logger.error("Failed to build attachment context", exc_info=True)
            context_text = ""
        has_docs = any(a.file_type != "image" for a in context_attachments)
        has_images = bool(images)
        if context_text.strip() and has_docs:
            whole = is_whole_document_question(question) or not question.strip()
            content = _wrap_with_document_rules(question, context_text, carried_over, whole)
            if has_images:
                content += "\n(An image is also attached to this message; use it together with the file content.)"
        elif context_text.strip():
            content = f"{question}\n\n--- Attached file content ---\n{context_text}"
        else:
            content = question
        if has_images and not has_docs:
            # Vision turn. With no question (or only a generic one), tell the
            # model exactly what's wanted: recognize, read, and summarize.
            ask = question.strip() or (
                "Describe this image, read out any text in it, and summarize what it shows."
            )
            hint = (
                "An image is attached. Look at it carefully: identify what it shows, read any "
                "visible text, and answer the request. If it's a chart, table, diagram or "
                "screenshot, explain its content and key takeaways. Use clean Markdown."
            )
            ocr = f"\n\n--- OCR text found in the image ---\n{context_text}" if context_text.strip() else ""
            content = f"{hint}{ocr}\n\nRequest: {ask}"
        elif not content.strip():
            content = "Please summarize the attached file."
        outgoing_messages = outgoing_messages[:-1] + [ChatMessage(role="user", content=content)]

    # Plain turns (nothing was attached/augmented): nudge the model to keep
    # its answer structured.
    if (
        outgoing_messages
        and outgoing_messages[-1].role == "user"
        and latest_user_message is not None
        and outgoing_messages[-1].content == latest_user_message.content
        and latest_user_message.content.strip()
    ):
        outgoing_messages = outgoing_messages[:-1] + [
            ChatMessage(role="user", content=latest_user_message.content + _FORMAT_REMINDER)
        ]

    # Captured as a plain value (not the ORM object) so event_generator's
    # finally block never touches `convo` after this request's DB session
    # has been torn down -- see the fresh-session note below.
    conversation_id_for_persist = convo.id if convo is not None else None

    async def event_generator():
        assistant_text = ""
        try:
            async for chunk in stream_chat(outgoing_messages, model=request.model, images=images):
                assistant_text += chunk
                yield chunk
        except OllamaError as exc:
            logger.error("Ollama error during chat stream: %s", exc)
            # Surface a readable error into the stream itself rather than
            # failing silently mid-response.
            yield f"\n\n[Error: {exc}]"
        except Exception:
            logger.error("Unexpected error during chat stream", exc_info=True)
            yield "\n\n[Error: Something went wrong while generating a response.]"
        finally:
            if conversation_id_for_persist and assistant_text:
                # IMPORTANT: the `db` session injected via Depends(get_db) is
                # torn down by FastAPI once the route handler returns the
                # StreamingResponse -- it does NOT stay open for the
                # lifetime of the streamed body. Reusing it here raises
                # DetachedInstanceError and silently drops the assistant's
                # reply (it never gets persisted). Open a short-lived
                # session of our own instead, scoped just to this write.
                persist_db = SessionLocal()
                try:
                    persist_db.add(
                        Message(
                            conversation_id=conversation_id_for_persist,
                            role="assistant",
                            content=assistant_text,
                        )
                    )
                    persist_convo = (
                        persist_db.query(Conversation)
                        .filter(Conversation.id == conversation_id_for_persist)
                        .first()
                    )
                    if persist_convo is not None:
                        persist_convo.updated_at = datetime.utcnow()
                    persist_db.commit()
                except Exception:
                    logger.error(
                        "Failed to persist assistant reply for conversation %s",
                        conversation_id_for_persist,
                        exc_info=True,
                    )
                    persist_db.rollback()
                finally:
                    persist_db.close()

    return StreamingResponse(event_generator(), media_type="text/plain")


@router.post("/once")
async def chat_once(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Non-streaming variant: collects the full response and returns it as JSON.
    Useful for simple integrations/testing without dealing with streams.
    """
    try:
        full_text = ""
        async for chunk in stream_chat(request.messages, model=request.model):
            full_text += chunk
        return {"content": full_text}
    except OllamaError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
