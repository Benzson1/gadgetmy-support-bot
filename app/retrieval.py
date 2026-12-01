"""Simple, explainable keyword retrieval over KB articles stored in the DB.

score(article) = sum over unique query terms of
    3 if the term is in the article keywords
  + 2 if the term is in the title
  + 1 if the term is in the content
Latin text is split into words; Chinese text into character bigrams.
Articles below MIN_SCORE are dropped so the bot never answers from a weak match.
"""
import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import KBArticle

MIN_SCORE = 3
TOP_K = 3

_WORD = re.compile(r"[a-z0-9]+")
_CJK = re.compile(r"[一-鿿]+")

STOPWORDS = {
    # English
    "a", "an", "and", "are", "can", "do", "does", "for", "from", "how", "i", "in", "is", "it", "me", "my",
    "of", "on", "or", "please", "the", "to", "what", "when", "where", "which", "will", "with", "you", "your",
    "we", "our", "be", "if", "this", "that", "there", "have", "has", "get", "s", "much", "any", "about",
    "long",  # "how long" is not a topic (shipping vs warranty)
    # Malay
    "saya", "anda", "awak", "nak", "boleh", "berapa", "apa", "bila", "mana", "ke", "di", "dan", "yang",
    "untuk", "dengan", "ini", "itu", "ada", "tak", "tidak", "macam", "bagaimana", "kenapa", "tolong", "lama",
    # Chinese question bigrams that carry no topic
    "多久", "什么", "怎么", "如何", "可以", "我的", "你们", "请问", "是否", "是什", "哪里", "在哪",
}


def tokenize(text: str) -> set[str]:
    text = (text or "").lower()
    terms: set[str] = set()
    for word in _WORD.findall(text):
        terms.add(word)
        if len(word) > 3 and word.endswith("s"):  # tiny plural stemmer: returns -> return
            terms.add(word[:-1])
    for run in _CJK.findall(text):
        if len(run) == 1:
            terms.add(run)
        terms.update(run[i:i + 2] for i in range(len(run) - 1))
    return terms - STOPWORDS


@dataclass
class Hit:
    article: KBArticle
    score: int


def search(db: Session, query: str, top_k: int = TOP_K) -> list[Hit]:
    q_terms = tokenize(query)
    if not q_terms:
        return []
    hits = []
    for article in db.scalars(select(KBArticle).where(KBArticle.published.is_(True)).order_by(KBArticle.id)):
        kw, title, body = tokenize(article.keywords), tokenize(article.title), tokenize(article.content)
        score = sum(3 * (t in kw) + 2 * (t in title) + (t in body) for t in q_terms)
        if score >= MIN_SCORE:
            hits.append(Hit(article, score))
    hits.sort(key=lambda h: -h.score)  # stable: ties keep article id order
    return hits[:top_k]
