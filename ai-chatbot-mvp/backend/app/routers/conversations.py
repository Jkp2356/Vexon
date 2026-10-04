import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import Conversation, User
from app.schemas.conversation import (
    ConversationCreate,
    ConversationDetailOut,
    ConversationOut,
    ConversationRename,
    ShareOut,
)

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


def _get_owned_conversation(db: Session, conversation_id: str, user: User) -> Conversation:
    convo = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == user.id)
        .first()
    )
    if not convo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    return convo


@router.get("", response_model=list[ConversationOut])
async def list_conversations(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
        .all()
    )


@router.post("", response_model=ConversationDetailOut, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    convo = Conversation(user_id=current_user.id, title=(payload.title or "New chat"))
    db.add(convo)
    db.commit()
    db.refresh(convo)
    return convo


@router.get("/{conversation_id}", response_model=ConversationDetailOut)
async def get_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _get_owned_conversation(db, conversation_id, current_user)


@router.patch("/{conversation_id}", response_model=ConversationOut)
async def rename_conversation(
    conversation_id: str,
    payload: ConversationRename,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    convo = _get_owned_conversation(db, conversation_id, current_user)
    convo.title = payload.title.strip()
    db.commit()
    db.refresh(convo)
    return convo


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    convo = _get_owned_conversation(db, conversation_id, current_user)
    db.delete(convo)
    db.commit()
    return None


@router.post("/{conversation_id}/share", response_model=ShareOut)
async def share_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    convo = _get_owned_conversation(db, conversation_id, current_user)
    if not convo.share_token:
        convo.share_token = secrets.token_urlsafe(16)
    convo.is_shared = True
    db.commit()
    db.refresh(convo)
    return ShareOut(share_path=f"/share/{convo.share_token}")


@router.post("/{conversation_id}/unshare", response_model=ConversationOut)
async def unshare_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    convo = _get_owned_conversation(db, conversation_id, current_user)
    convo.is_shared = False
    db.commit()
    db.refresh(convo)
    return convo


@router.get("/shared/{share_token}", response_model=ConversationDetailOut)
async def get_shared_conversation(share_token: str, db: Session = Depends(get_db)):
    """Public, unauthenticated endpoint for read-only shared links."""
    convo = (
        db.query(Conversation)
        .filter(Conversation.share_token == share_token, Conversation.is_shared.is_(True))
        .first()
    )
    if not convo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This shared conversation doesn't exist or is no longer shared.",
        )
    return convo
