from sqlalchemy import func, select

from app.config import normalize_db_url
from app.models import AdminUser, KBArticle, Order
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "llm_mode": "mock"}


def test_seed_kb(db):
    count = db.scalar(select(func.count()).select_from(KBArticle).where(KBArticle.published.is_(True)))
    assert count >= 8


def test_seed_orders(db):
    assert db.scalar(select(Order).where(Order.order_number == "GMY-10001")) is not None


def test_seed_is_idempotent(make_client):
    counts = []
    for _ in range(2):
        with make_client() as c, c.app.state.SessionLocal() as db:
            counts.append(db.scalar(select(func.count()).select_from(KBArticle)))
    assert counts[0] == counts[1]


def test_admin_seeded_with_scrypt_hash(db):
    admins = db.scalars(select(AdminUser)).all()
    assert len(admins) == 1
    assert admins[0].email == ADMIN_EMAIL
    assert admins[0].password_hash.startswith("scrypt$")
    assert ADMIN_PASSWORD not in admins[0].password_hash


def test_no_admin_without_password(make_client):
    with make_client(admin_password="") as c, c.app.state.SessionLocal() as db:
        assert c.get("/health").status_code == 200
        assert db.scalar(select(func.count()).select_from(AdminUser)) == 0


def test_postgres_url_normalized():
    assert normalize_db_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert normalize_db_url("postgresql://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert normalize_db_url("sqlite:///x.db") == "sqlite:///x.db"
