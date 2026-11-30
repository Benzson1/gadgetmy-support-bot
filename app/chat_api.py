"""Public chat API used by the widget."""
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.lang import detect_language
from app.models import Conversation, Message
from app.retrieval import search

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
