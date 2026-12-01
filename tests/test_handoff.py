from sqlalchemy import select

from app.models import Message, Ticket


def start(client, text="Do you sell cars?"):
    return client.post("/api/chat", json={"message": text}).json()


def test_create_ticket(client, db):
    conv = start(client)
    r = client.post(f"/api/chat/{conv['conversation_id']}/handoff", json={"email": "Cust@Example.com", "note": "pls"})
    assert r.status_code == 201
    assert r.json()["status"] == "open"
    ticket = db.scalar(select(Ticket))
    assert ticket.conversation_id == conv["conversation_id"] and ticket.email == "cust@example.com"


def test_duplicate_ticket(client):
    cid = start(client)["conversation_id"]
    assert client.post(f"/api/chat/{cid}/handoff", json={"email": "a@example.com"}).status_code == 201
    assert client.post(f"/api/chat/{cid}/handoff", json={"email": "a@example.com"}).status_code == 409


def test_handoff_unknown_conversation(client):
    assert client.post(f"/api/chat/{'a' * 32}/handoff", json={"email": "a@example.com"}).status_code == 404


def test_handoff_bad_email(client):
    cid = start(client)["conversation_id"]
    assert client.post(f"/api/chat/{cid}/handoff", json={"email": "not-an-email"}).status_code == 422


def test_handoff_logged_masked(client, caplog):
    cid = start(client)["conversation_id"]
    with caplog.at_level("INFO", logger="gadgetmy"):
        client.post(f"/api/chat/{cid}/handoff", json={"email": "secretperson@example.com"})
    assert "s***@example.com" in caplog.text
    assert "secretperson" not in caplog.text


def test_feedback_up(client, db):
    conv = start(client, "warranty?")
    r = client.post(f"/api/chat/{conv['conversation_id']}/messages/{conv['message_id']}/feedback", json={"value": "up"})
    assert r.status_code == 200
    assert db.get(Message, conv["message_id"]).feedback == "up"


def test_feedback_invalid_value(client):
    conv = start(client)
    r = client.post(f"/api/chat/{conv['conversation_id']}/messages/{conv['message_id']}/feedback", json={"value": "meh"})
    assert r.status_code == 422


def test_feedback_on_user_message(client):
    conv = start(client)
    user_msg_id = conv["message_id"] - 1
    r = client.post(f"/api/chat/{conv['conversation_id']}/messages/{user_msg_id}/feedback", json={"value": "up"})
    assert r.status_code == 404


def test_feedback_other_conversation(client):
    a, b = start(client), start(client)
    r = client.post(f"/api/chat/{a['conversation_id']}/messages/{b['message_id']}/feedback", json={"value": "down"})
    assert r.status_code == 404
