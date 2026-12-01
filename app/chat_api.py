"""Public chat API used by the widget."""
import logging
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.lang import detect_language
from app.models import Conversation, Message, Ticket
from app.orders import EMAIL_RE
from app.retrieval import search
from app.security import mask_email

log = logging.getLogger("gadgetmy")
router = APIRouter(prefix="/api/chat", tags=["chat"])

MAX_MESSAGE_CHARS = 1000
HISTORY_MESSAGES = 10
CONVERSATION_ID = r"^[0-9a-f]{32}$"


class ChatIn(BaseModel):
    message: str = Field(max_length=MAX_MESSAGE_CHARS)
    conversation_id: str | None = Field(default=None, pattern=CONVERSATION_ID)


class ChatOut(BaseModel):
    conversation_id: str
    message_id: int
    reply: str
    language: str
    sources: list[str]
    handoff_suggested: bool


def client_ip(request: Request) -> str:
    """Client IP for rate limiting.

    Behind N trusted proxies that *append* to X-Forwarded-For, the real client is the N-th entry
    from the right. Entries further left are client-controlled and could be spoofed, so never use them.
    """
    hops = request.app.state.settings.trusted_proxy_hops
    forwarded = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    if hops > 0 and len(forwarded) >= hops:
        return forwarded[-hops]
    return request.client.host if request.client else "unknown"


def chat_rate_limit(request: Request) -> None:
    if not request.app.state.chat_limiter.allow(client_ip(request)):
        raise HTTPException(429, "Too many messages. Please wait a minute.")


def get_conversation(db: Session, conversation_id: str) -> Conversation:
    conv = db.get(Conversation, conversation_id)
    if conv is None:
        raise HTTPException(404, "Conversation not found")
    return conv


@router.post("", response_model=ChatOut, dependencies=[Depends(chat_rate_limit)])
def chat(body: ChatIn, request: Request, db: Session = Depends(get_db)):
    text = body.message.strip()
    if not text:
        raise HTTPException(400, "Message must not be empty")

    if body.conversation_id:
        conv = get_conversation(db, body.conversation_id)
    else:
        conv = Conversation(id=uuid.uuid4().hex)
        db.add(conv)

    history = [
        {"role": m.role, "content": m.content}
        for m in db.scalars(
            select(Message).where(Message.conversation_id == conv.id).order_by(Message.id.desc()).limit(HISTORY_MESSAGES)
        )
    ][::-1]
    lang = detect_language(text)
    conv.language = lang
    hits = search(db, text)

    responder = request.app.state.responder
    bot = responder.respond(db, hits, history, text, lang)

    db.add(Message(conversation_id=conv.id, role="user", content=text))
    answer = Message(conversation_id=conv.id, role="assistant", content=bot.text,
                     kb_article_id=bot.kb_article_id, handoff_suggested=bot.handoff_suggested)
    db.add(answer)
    db.commit()

    log.info("chat conv=%s lang=%s chars=%d kb=%s handoff=%s mode=%s",
             conv.id[:8], lang, len(text), bot.kb_article_id, bot.handoff_suggested, responder.mode)
    return ChatOut(conversation_id=conv.id, message_id=answer.id, reply=bot.text, language=lang,
                   sources=bot.sources, handoff_suggested=bot.handoff_suggested)


class HandoffIn(BaseModel):
    email: str = Field(max_length=254)
    note: str = Field(default="", max_length=1000)

    @field_validator("email")
    @classmethod
    def valid_email(cls, v: str) -> str:
        v = v.strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("Invalid email address")
        return v


class FeedbackIn(BaseModel):
    value: Literal["up", "down"]


@router.post("/{conversation_id}/handoff", status_code=201, dependencies=[Depends(chat_rate_limit)])
def handoff(conversation_id: str, body: HandoffIn, db: Session = Depends(get_db)):
    conv = get_conversation(db, conversation_id)
    open_ticket = db.scalar(select(Ticket).where(Ticket.conversation_id == conv.id, Ticket.status == "open"))
    if open_ticket:
        raise HTTPException(409, "A human agent already has this conversation")
    ticket = Ticket(conversation_id=conv.id, email=body.email, note=body.note.strip())
    db.add(ticket)
    db.commit()
    log.info("handoff ticket=%s conv=%s email=%s", ticket.id, conv.id[:8], mask_email(body.email))
    return {"ticket_id": ticket.id, "status": ticket.status}


@router.post("/{conversation_id}/messages/{message_id}/feedback", dependencies=[Depends(chat_rate_limit)])
def feedback(conversation_id: str, message_id: int, body: FeedbackIn, db: Session = Depends(get_db)):
    msg = db.scalar(select(Message).where(
        Message.id == message_id, Message.conversation_id == conversation_id, Message.role == "assistant"))
    if msg is None:
        raise HTTPException(404, "Message not found")
    msg.feedback = body.value
    db.commit()
    return {"message_id": msg.id, "feedback": msg.feedback}
