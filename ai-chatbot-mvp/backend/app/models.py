"""
ORM models backing auth + persistent chat history.
"""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


def gen_id() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=gen_id)
    email = Column(String, unique=True, index=True, nullable=False)
    display_name = Column(String, nullable=False)
    hashed_password = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    conversations = relationship(
        "Conversation", back_populates="user", cascade="all, delete-orphan"
    )


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String, primary_key=True, default=gen_id)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String, default="New chat", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Sharing: a null share_token means the conversation has never been shared.
    # is_shared can be toggled off without losing the token, so re-sharing
    # reuses the same public link.
    share_token = Column(String, unique=True, nullable=True, index=True)
    is_shared = Column(Boolean, default=False, nullable=False)

    user = relationship("User", back_populates="conversations")
    messages = relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.created_at",
    )


class Message(Base):
    __tablename__ = "messages"

    id = Column(String, primary_key=True, default=gen_id)
    conversation_id = Column(
        String, ForeignKey("conversations.id"), nullable=False, index=True
    )
    role = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    conversation = relationship("Conversation", back_populates="messages")


class Attachment(Base):
    """
    An uploaded file (image, PDF, docx, csv, xlsx, pptx, txt, zip listing...).

    Attachments can be created before a conversation exists yet (the user
    attaches a file to the composer before sending their first message), so
    conversation_id/message_id start out nullable and get linked in once the
    chat turn that references them is actually persisted.
    """

    __tablename__ = "attachments"

    id = Column(String, primary_key=True, default=gen_id)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    conversation_id = Column(String, ForeignKey("conversations.id"), nullable=True, index=True)
    message_id = Column(String, ForeignKey("messages.id"), nullable=True, index=True)

    filename = Column(String, nullable=False)
    file_type = Column(String, nullable=False)  # image | pdf | docx | txt | csv | xlsx | pptx | zip
    mime_type = Column(String, nullable=True)
    storage_path = Column(String, nullable=False)
    size_bytes = Column(Integer, default=0, nullable=False)

    # processing | ready | error
    status = Column(String, default="processing", nullable=False)
    error_message = Column(Text, nullable=True)

    # Populated for images (OCR) so text can be combined with the raw image
    # before it's sent to the model. For documents this holds the full
    # extracted text (used for the "explain/summarize the whole thing" path).
    extracted_text = Column(Text, nullable=True)
    page_count = Column(Integer, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)

    chunks = relationship(
        "DocumentChunk", back_populates="attachment", cascade="all, delete-orphan"
    )


class DocumentChunk(Base):
    """
    A chunk of extracted text from a document attachment, plus its embedding,
    used for semantic retrieval (RAG) on specific questions.
    """

    __tablename__ = "document_chunks"

    id = Column(String, primary_key=True, default=gen_id)
    attachment_id = Column(String, ForeignKey("attachments.id"), nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False)
    page_number = Column(Integer, nullable=True)
    text = Column(Text, nullable=False)
    # Stored as JSON-encoded list of floats (SQLite has no native vector type;
    # this is plenty fast for the chunk counts a single-user chatbot deals with).
    embedding_json = Column(Text, nullable=True)

    attachment = relationship("Attachment", back_populates="chunks")
