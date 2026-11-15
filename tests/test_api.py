import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import config
from app.api import app, limiter
from app.chat_log import mask, purge_old_logs


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "RATE_LIMIT", "1000/minute")
    limiter.reset()
    with TestClient(app) as c:
        yield c


def chat(client, message, session_id=None):
    body = {"message": message}
    if session_id:
        body["session_id"] = session_id
    return client.post("/chat", json=body)


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_question_gets_an_answer_and_a_session(client):
    r = chat(client, "what services do you offer")
    assert r.status_code == 200
    data = r.json()
    assert data["route"] == "faq"
    assert data["answer"]
    assert data["session_id"]
    assert data["state"] is None
    assert data["prefill"] is None


def test_unknown_message_falls_back(client):
    data = chat(client, "can you fix my car").json()
    assert data["route"] == "fallback"


def test_refund_is_escalated(client):
    data = chat(client, "i want a refund").json()
    assert data["route"] == "escalate"


def test_booking_returns_form_data_only_after_yes(client):
    first = chat(client, "i need a plumber tomorrow morning in baneshwor, my name is sita, 9800000000, "
                         "urgent, below 1 lakh").json()
    sid = first["session_id"]
    assert first["state"] == "confirming"
    assert first["prefill"] is None                       # nothing for the form yet

    second = chat(client, "yes", sid).json()
    assert second["session_id"] == sid                    # the same conversation
    assert second["state"] == "ready"
    assert second["prefill"]["service_id"]
    assert second["prefill"]["name"]


def test_session_id_is_kept_between_messages(client):
    sid = chat(client, "hello").json()["session_id"]
    assert chat(client, "what services do you offer", sid).json()["session_id"] == sid


def test_unknown_session_id_gets_a_new_session(client):
    data = chat(client, "hello", "does-not-exist").json()
    assert data["session_id"] != "does-not-exist"


def test_empty_message_is_rejected(client):
    assert chat(client, "").status_code == 422
    assert chat(client, "   ").status_code == 422


def test_too_long_message_is_rejected(client):
    assert chat(client, "a" * (config.MAX_MESSAGE_CHARS + 1)).status_code == 422


def test_missing_message_is_rejected(client):
    assert client.post("/chat", json={}).status_code == 422


def test_delete_session_clears_it(client):
    sid = chat(client, "i need a plumber tomorrow morning in baneshwor, my name is sita, 9800000000, "
                      "urgent, below 1 lakh").json()["session_id"]
    assert client.delete(f"/sessions/{sid}").status_code == 204
    assert chat(client, "yes", sid).json()["state"] != "ready"


def test_server_error_hides_details(client, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("secret internal detail")
    monkeypatch.setattr("app.api.handle", boom)
    r = chat(client, "hello")
    assert r.status_code == 500
    assert "secret" not in r.text


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT", "3/minute")
    limiter.reset()
    codes = [chat(client, "hello").status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200]
    assert codes[-1] == 429


def test_cors_allows_the_configured_website(client):
    origin = config.CORS_ORIGINS[0]
    r = client.options("/chat", headers={"Origin": origin, "Access-Control-Request-Method": "POST",
                                         "Access-Control-Request-Headers": "content-type"})
    assert r.headers.get("access-control-allow-origin") == origin


def test_log_has_no_message_text_by_default(client, tmp_path):
    chat(client, "my name is sita and my phone is 9800000000")
    lines = [json.loads(x) for f in tmp_path.glob("chat-*.jsonl") for x in f.read_text(encoding="utf-8").splitlines()]
    assert lines
    assert "9800000000" not in json.dumps(lines)
    assert "sita" not in json.dumps(lines).lower()
    assert {"time", "session", "route", "state", "chars", "ms"} <= set(lines[0])


def test_log_text_is_masked_when_switched_on(client, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LOG_TEXT", True)
    chat(client, "call me on 9800000000 or a@b.com")
    text = "".join(f.read_text(encoding="utf-8") for f in tmp_path.glob("chat-*.jsonl"))
    assert "9800000000" not in text and "a@b.com" not in text
    assert "##########" in text


def test_mask():
    assert mask("9800000000") == "##########"
    assert mask("mail x@y.com now") == "mail [email] now"


def test_old_logs_are_deleted(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    today = date(2026, 11, 5)
    old = tmp_path / f"chat-{(today - timedelta(days=91)).isoformat()}.jsonl"
    new = tmp_path / f"chat-{(today - timedelta(days=10)).isoformat()}.jsonl"
    other = tmp_path / "notes.txt"
    for f in (old, new, other):
        f.write_text("x")
    assert purge_old_logs(90, today) == 1
    assert not old.exists() and new.exists() and other.exists()