import pytest

ADMIN_ENDPOINTS = [
    ("get", "/api/admin/articles"), ("post", "/api/admin/articles"), ("put", "/api/admin/articles/1"),
    ("delete", "/api/admin/articles/1"), ("get", "/api/admin/conversations"),
    ("get", "/api/admin/conversations/" + "a" * 32), ("get", "/api/admin/tickets"),
    ("post", "/api/admin/tickets/1/close"), ("get", "/api/admin/dashboard"), ("get", "/api/admin/me"),
]

ARTICLE = {"title": "Gift wrapping", "content": "Gift wrapping costs RM5 per item.", "keywords": "gift wrap wrapping"}


@pytest.mark.parametrize("method,path", ADMIN_ENDPOINTS)
def test_auth_required(client, method, path):
    kwargs = {"json": ARTICLE} if method in ("post", "put") else {}
    assert getattr(client, method)(path, **kwargs).status_code == 401


def test_create_article(admin):
    r = admin.post("/api/admin/articles", json=ARTICLE)
    assert r.status_code == 201
    assert r.json()["title"] == "Gift wrapping"


def test_duplicate_title(admin):
    admin.post("/api/admin/articles", json=ARTICLE)
    assert admin.post("/api/admin/articles", json={**ARTICLE, "title": "gift WRAPPING"}).status_code == 409


def test_empty_title(admin):
    assert admin.post("/api/admin/articles", json={**ARTICLE, "title": "   "}).status_code == 422


def test_update_missing(admin):
    assert admin.put("/api/admin/articles/9999", json=ARTICLE).status_code == 404


def test_update_title_conflict(admin):
    a = admin.post("/api/admin/articles", json=ARTICLE).json()
    assert admin.put(f"/api/admin/articles/{a['id']}", json={**ARTICLE, "title": "Warranty policy"}).status_code == 409
    assert admin.put(f"/api/admin/articles/{a['id']}", json={**ARTICLE, "content": "RM6 now."}).status_code == 200


def test_delete_article(admin):
    a = admin.post("/api/admin/articles", json=ARTICLE).json()
    assert admin.delete(f"/api/admin/articles/{a['id']}").status_code == 204
    assert admin.put(f"/api/admin/articles/{a['id']}", json=ARTICLE).status_code == 404


def test_new_article_used_by_bot(admin):
    admin.post("/api/admin/articles", json=ARTICLE)
    data = admin.post("/api/chat", json={"message": "Do you offer gift wrapping?"}).json()
    assert "RM5" in data["reply"] and data["sources"] == ["Gift wrapping"]


def test_unpublished_article_not_used(admin):
    admin.post("/api/admin/articles", json={**ARTICLE, "published": False})
    assert admin.post("/api/chat", json={"message": "gift wrapping?"}).json()["sources"] == []


def _ticket(client):
    cid = client.post("/api/chat", json={"message": "Do you sell cars?"}).json()["conversation_id"]
    client.post(f"/api/chat/{cid}/handoff", json={"email": "c@example.com"})
    return cid, client.get("/api/admin/tickets").json()[0]["id"]


def test_close_ticket(admin):
    _, tid = _ticket(admin)
    r = admin.post(f"/api/admin/tickets/{tid}/close")
    assert r.status_code == 200 and r.json()["status"] == "closed"
    assert admin.get("/api/admin/tickets").json() == []
    assert len(admin.get("/api/admin/tickets?status=closed").json()) == 1


def test_close_twice(admin):
    _, tid = _ticket(admin)
    admin.post(f"/api/admin/tickets/{tid}/close")
    assert admin.post(f"/api/admin/tickets/{tid}/close").status_code == 409


def test_close_missing(admin):
    assert admin.post("/api/admin/tickets/9999/close").status_code == 404


def test_dashboard(admin):
    a = admin.post("/api/chat", json={"message": "What is your return policy?"}).json()
    b = admin.post("/api/chat", json={"message": "Do you sell cars?"}).json()
    admin.post(f"/api/chat/{b['conversation_id']}/handoff", json={"email": "c@example.com"})
    admin.post(f"/api/chat/{a['conversation_id']}/messages/{a['message_id']}/feedback", json={"value": "up"})
    admin.post(f"/api/chat/{b['conversation_id']}/messages/{b['message_id']}/feedback", json={"value": "down"})
    d = admin.get("/api/admin/dashboard").json()
    assert d["conversations_today"] == 2
    assert d["handoff_rate"] == 0.5
    assert d["feedback_7d"] == {"up": 1, "down": 1}
    assert d["top_questions"] == [{"title": "Returns and refunds", "count": 1}]
    assert d["unanswered_7d"] == 1
    assert d["open_tickets"] == 1


def test_conversation_detail(admin):
    cid = admin.post("/api/chat", json={"message": "warranty?"}).json()["conversation_id"]
    admin.post("/api/chat", json={"message": "thanks", "conversation_id": cid})
    convs = admin.get("/api/admin/conversations").json()
    assert convs[0]["id"] == cid and convs[0]["message_count"] == 4
    detail = admin.get(f"/api/admin/conversations/{cid}").json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant", "user", "assistant"]
    assert detail["messages"][0]["content"] == "warranty?"


def test_conversation_missing(admin):
    assert admin.get("/api/admin/conversations/" + "b" * 32).status_code == 404
