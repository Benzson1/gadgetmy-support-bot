"""Admin login with scrypt password hashes and server-side sessions in an HttpOnly cookie."""
import hashlib
import logging
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.chat_api import client_ip
from app.db import get_db, utcnow
from app.models import AdminSession, AdminUser
from app.security import hash_password, mask_email, verify_password

log = logging.getLogger("gadgetmy")
router = APIRouter(prefix="/api/admin", tags=["admin"])

COOKIE_NAME = "gmy_admin"
SESSION_HOURS = 8
# Verified when the email is unknown, so both failure paths take the same time.
_DUMMY_HASH = hash_password(secrets.token_hex(16))


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def require_admin(request: Request, db: Session = Depends(get_db)) -> AdminUser:
    token = request.cookies.get(COOKIE_NAME)
    if token:
        session = db.scalar(select(AdminSession).where(
            AdminSession.token_hash == _token_hash(token), AdminSession.expires_at > utcnow()))
        if session:
            user = db.get(AdminUser, session.user_id)
            if user:
                return user
    raise HTTPException(401, "Login required")


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    if not request.app.state.login_limiter.allow(ip):
        log.warning("admin login rate limited ip=%s", ip)
        raise HTTPException(429, "Too many login attempts. Try again in a minute.")

    email = body.email.strip().lower()
    user = db.scalar(select(AdminUser).where(AdminUser.email == email))
    ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if not (user and ok):
        log.warning("failed admin login email=%s ip=%s", mask_email(email), ip)
        raise HTTPException(401, "Invalid email or password")

    token = secrets.token_urlsafe(32)
    db.execute(delete(AdminSession).where(AdminSession.expires_at <= utcnow()))
    db.add(AdminSession(token_hash=_token_hash(token), user_id=user.id,
                        expires_at=utcnow() + timedelta(hours=SESSION_HOURS)))
    db.commit()
    response.set_cookie(COOKIE_NAME, token, max_age=SESSION_HOURS * 3600, httponly=True, samesite="strict",
                        secure=request.app.state.settings.cookie_secure, path="/")
    log.info("admin login email=%s", mask_email(email))
    return {"email": user.email}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(COOKIE_NAME)
    if token:
        db.execute(delete(AdminSession).where(AdminSession.token_hash == _token_hash(token)))
        db.commit()
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="strict")


@router.get("/me")
def me(user: AdminUser = Depends(require_admin)):
    return {"email": user.email}
