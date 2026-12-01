import pytest
from sqlalchemy import select

from app.lang import detect_language
from app.models import KBArticle
from app.retrieval import search, tokenize


@pytest.mark.parametrize("query,title", [
    ("How long does shipping take?", "Shipping times and fees"),
    ("Berapa lama penghantaran?", "Shipping times and fees"),
    ("保修多久？", "Warranty policy"),
    ("Berapa lama waranti?", "Warranty policy"),
    ("How long is the warranty?", "Warranty policy"),
    ("What is your return policy?", "Returns and refunds"),
    ("退货政策是什么？", "Returns and refunds"),
])
def test_top_article(db, query, title):
    hits = search(db, query)
    assert hits and hits[0].article.title == title


def test_no_match(db):
    assert search(db, "What's the weather on Mars?") == []


def test_unpublished_hidden(db):
    article = db.scalar(select(KBArticle).where(KBArticle.title == "Warranty policy"))
    article.published = False
    db.commit()
    assert all(h.article.title != "Warranty policy" for h in search(db, "warranty claim"))


def test_chinese_bigrams():
    assert {"保修", "修期"} <= tokenize("保修期")


@pytest.mark.parametrize("text,lang", [
    ("我的订单在哪里", "zh"),
    ("Saya nak pulangkan barang", "ms"),
    ("Berapa lama penghantaran?", "ms"),
    ("Where is my order", "en"),
    ("", "en"),
])
def test_detect_language(text, lang):
    assert detect_language(text) == lang
