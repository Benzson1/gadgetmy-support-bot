"""Admin API: KB articles, conversations, tickets, dashboard. Every route requires login."""
import logging
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.admin_auth import require_admin
from app.db import get_db, utcnow
from app.models import Conversation, KBArticle, Message, Ticket

log = logging.getLogger("gadgetmy")
router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])

MYT = timezone(timedelta(hours=8))


# ---------- KB articles ----------

class ArticleIn(BaseModel):
    title: str = Field(max_length=200)
    content: str = Field(max_length=10000)
    keywords: str = Field(default="", max_length=1000)
    published: bool = True

    @field_validator("title", "content")
    @classmethod
    def not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be empty")
        return v


def article_out(a: KBArticle) -> dict:
    return {"id": a.id, "title": a.title, "content": a.content, "keywords": a.keywords,
            "published": a.published, "updated_at": a.updated_at.isoformat()}


def _get_article(db: Session, article_id: int) -> KBArticle:
    article = db.get(KBArticle, article_id)
    if article is None:
        raise HTTPException(404, "Article not found")
    return article


def _check_title_free(db: Session, title: str, exclude_id: int | None = None) -> None:
    q = select(KBArticle.id).where(func.lower(KBArticle.title) == title.lower())
    if exclude_id is not None:
        q = q.where(KBArticle.id != exclude_id)
    if db.scalar(q) is not None:
        raise HTTPException(409, "An article with this title already exists")


@router.get("/articles")
def list_articles(db: Session = Depends(get_db)):
    return [article_out(a) for a in db.scalars(select(KBArticle).order_by(KBArticle.title))]


@router.post("/articles", status_code=201)
def create_article(body: ArticleIn, db: Session = Depends(get_db)):
    _check_title_free(db, body.title)
    article = KBArticle(**body.model_dump())
    db.add(article)
    db.commit()
    log.info("kb article created id=%s", article.id)
    return article_out(article)


@router.put("/articles/{article_id}")
def update_article(article_id: int, body: ArticleIn, db: Session = Depends(get_db)):
    article = _get_article(db, article_id)
    _check_title_free(db, body.title, exclude_id=article_id)
    for key, value in body.model_dump().items():
        setattr(article, key, value)
    db.commit()
    log.info("kb article updated id=%s", article.id)
    return article_out(article)


@router.delete("/articles/{article_id}", status_code=204)
def delete_article(article_id: int, db: Session = Depends(get_db)):
    db.delete(_get_article(db, article_id))
    db.commit()
    log.info("kb article deleted id=%s", article_id)
    return Response(status_code=204)


# ---------- Conversations ----------

@router.get("/conversations")
def list_conversations(limit: int = 50, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 200))
    convs = db.scalars(
        select(Conversation).options(selectinload(Conversation.messages))
        .order_by(Conversation.created_at.desc()).limit(limit)
    )
    return [{
        "id": c.id,
        "language": c.language,
        "created_at": c.created_at.isoformat(),
        "message_count": len(c.messages),
        "first_message": c.messages[0].content[:120] if c.messages else "",
        "handoff_suggested": any(m.handoff_suggested for m in c.messages),
    } for c in convs]


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: str, db: Session = Depends(get_db)):
    conv = db.get(Conversation, conversation_id)
    if conv is None:
        raise HTTPException(404, "Conversation not found")
    tickets = db.scalars(select(Ticket).where(Ticket.conversation_id == conv.id).order_by(Ticket.id))
    return {
        "id": conv.id,
        "language": conv.language,
        "created_at": conv.created_at.isoformat(),
        "messages": [{
            "id": m.id, "role": m.role, "content": m.content, "created_at": m.created_at.isoformat(),
            "feedback": m.feedback, "handoff_suggested": m.handoff_suggested, "kb_article_id": m.kb_article_id,
        } for m in conv.messages],
        "tickets": [ticket_out(t) for t in tickets],
    }


# ---------- Tickets ----------

def ticket_out(t: Ticket) -> dict:
    return {"id": t.id, "conversation_id": t.conversation_id, "email": t.email, "note": t.note,
            "status": t.status, "created_at": t.created_at.isoformat(),
            "closed_at": t.closed_at.isoformat() if t.closed_at else None}


@router.get("/tickets")
def list_tickets(status: Literal["open", "closed", "all"] = "open", db: Session = Depends(get_db)):
    q = select(Ticket).order_by(Ticket.created_at.desc())
    if status != "all":
        q = q.where(Ticket.status == status)
    return [ticket_out(t) for t in db.scalars(q)]


@router.post("/tickets/{ticket_id}/close")
def close_ticket(ticket_id: int, db: Session = Depends(get_db)):
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(404, "Ticket not found")
    if ticket.status == "closed":
        raise HTTPException(409, "Ticket is already closed")
    ticket.status, ticket.closed_at = "closed", utcnow()
    db.commit()
    log.info("ticket closed id=%s", ticket.id)
    return ticket_out(ticket)


# ---------- Dashboard ----------

def start_of_today_utc() -> datetime:
    """Midnight in Malaysia time, as naive UTC (how timestamps are stored)."""
    midnight_myt = datetime.now(MYT).replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight_myt.astimezone(timezone.utc).replace(tzinfo=None)


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    today = start_of_today_utc()
    week = utcnow() - timedelta(days=7)

    conversations_today = db.scalar(select(func.count()).select_from(Conversation)
                                    .where(Conversation.created_at >= today))
    handoffs_today = db.scalar(select(func.count()).select_from(Ticket).where(Ticket.created_at >= today))
    top = db.execute(
        select(KBArticle.title, func.count(Message.id).label("n"))
        .join(KBArticle, KBArticle.id == Message.kb_article_id)
        .where(Message.role == "assistant", Message.created_at >= week)
        .group_by(KBArticle.title).order_by(func.count(Message.id).desc(), KBArticle.title).limit(5)
    ).all()
    unanswered = db.scalar(select(func.count()).select_from(Message).where(
        Message.role == "assistant", Message.created_at >= week,
        Message.kb_article_id.is_(None), Message.handoff_suggested.is_(True)))
    feedback = dict(db.execute(
        select(Message.feedback, func.count()).where(Message.feedback.is_not(None), Message.created_at >= week)
        .group_by(Message.feedback)
    ).all())
    open_tickets = db.scalar(select(func.count()).select_from(Ticket).where(Ticket.status == "open"))

    return {
        "conversations_today": conversations_today,
        "handoffs_today": handoffs_today,
        "handoff_rate": round(handoffs_today / conversations_today, 2) if conversations_today else 0.0,
        "open_tickets": open_tickets,
        "top_questions": [{"title": title, "count": n} for title, n in top],
        "unanswered_7d": unanswered,
        "feedback_7d": {"up": feedback.get("up", 0), "down": feedback.get("down", 0)},
    }
