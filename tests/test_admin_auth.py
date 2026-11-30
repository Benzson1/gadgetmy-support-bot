from datetime import timedelta

from sqlalchemy import update

from app.db import utcnow
from app.models import AdminSession
from app.security import hash_password, verify_password
from tests.conftest import ADMIN_EMAIL, login


def test_login_ok_sets_secure_cookie(client):
    r = login(client)
    assert r.status_code == 200
    cookie = r.headers["set-cookie"]
    assert "gmy_admin=" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie or "SameSite=Strict" in cookie
    assert client.get("/api/admin/me").json() == {"email": ADMIN_EMAIL}


def test_secure_flag_when_enabled(make_client):
    with make_client(cookie_secure=True) as c:
        assert "Secure" in login(c).headers["set-cookie"]


def test_wrong_password_same_as_unknown_email(client):
    a = login(client, password="wrong-password-123")
    b = login(client, email="nobody@example.com")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_no_cookie(client):
    assert client.get("/api/admin/me").status_code == 401


def test_forged_cookie(client):
    client.cookies.set("gmy_admin", "forged-token")
    assert client.get("/api/admin/me").status_code == 401


def test_expired_session(admin, db):
    db.execute(update(AdminSession).values(expires_at=utcnow() - timedelta(minutes=1)))
    db.commit()
    assert admin.get("/api/admin/me").status_code == 401


def test_logout(admin):
    assert admin.post("/api/admin/logout").status_code == 204
    assert admin.get("/api/admin/me").status_code == 401


def test_session_token_not_stored_in_plaintext(admin, db):
    from sqlalchemy import select
    token = admin.cookies.get("gmy_admin")
    stored = db.scalars(select(AdminSession.token_hash)).all()
    assert token not in stored and len(stored[0]) == 64


def test_login_rate_limit(make_client):
    with make_client(login_rate_limit=10) as c:
        codes = [login(c, password="bad-password-xx").status_code for _ in range(11)]
    assert codes[:10] == [401] * 10 and codes[10] == 429


def test_failed_login_logged_masked(client, caplog):
    with caplog.at_level("WARNING", logger="gadgetmy"):
        login(client, email="attacker@example.com", password="x")
    assert "failed admin login" in caplog.text
    assert "a***@example.com" in caplog.text and "attacker@" not in caplog.text


def test_hash_format():
    h = hash_password("s3cret-password!")
    assert h.startswith("scrypt$")
    assert verify_password("s3cret-password!", h)
    assert not verify_password("wrong", h)
    assert not verify_password("x", "garbage")
