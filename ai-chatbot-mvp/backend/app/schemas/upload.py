from datetime import datetime

from pydantic import BaseModel


class AttachmentOut(BaseModel):
    id: str
    filename: str
    file_type: str
    mime_type: str | None = None
    size_bytes: int
    status: str  # processing | ready | error
    error_message: str | None = None
    page_count: int | None = None
    created_at: datetime

    class Config:
        from_attributes = True
