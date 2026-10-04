from typing import Literal
from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str


class ChatRequest(BaseModel):
    # Full message history from the frontend. The frontend is responsible for
    # sending prior turns so the model has context (Phase 7: context management).
    messages: list[ChatMessage] = Field(..., min_length=1)
    model: str | None = None  # optional override of the default model
    stream: bool = True
    # If set, the new user/assistant turn is persisted onto this conversation.
    conversation_id: str | None = None
    # IDs of attachments (already uploaded via /api/uploads) the user attached
    # to this specific turn. Images get sent to the model as vision input;
    # PDFs/docx/etc go through the RAG pipeline.
    attachment_ids: list[str] = Field(default_factory=list)
    # If true, this call is "regenerate response" for an existing turn: the
    # trailing user message in `messages` is NOT re-persisted (it's already
    # in the DB from the original send), and the previous assistant reply
    # for that turn is replaced rather than appended as a new message.
    regenerate: bool = False


class ChatResponseChunk(BaseModel):
    content: str
    done: bool = False
