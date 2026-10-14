import pytest
from fastapi.testclient import TestClient

import api
from api import app, redact
from booking_schema import BookingDraft
from session_store import SessionStore

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    log = tmp_path / "chat_log.jsonl"
    monkeypatch.setattr(api, "LOG_PATH", log)
    monkeypatch.setattr(api, "sessions", SessionStore(ttl=1800, max_sessions=100))
    return log


def post(message, session_id=None):
    payload = {"message": message}
    if session_id:
        payload["session_id"] = session_id
    return client.post("/chat", json=payload)


def test_v1_fields_unchanged():
    body = post("hi").json()
    assert body["route"] == "greeting"
    assert body["answer"]
    assert body["links"] == []
    assert body["contact"] is None
    assert isinstance(body["session_id"], str) and body["session_id"]
    assert body["state"] is None
    assert body["needs_confirmation"] is False
    assert body["prefill"] is None


def test_service_route_still_has_links_and_contact():
    body = post("do you do plumbing").json()
    assert body["route"] == "service"
    assert len(body["links"]) == 2
    assert body["contact"] is not None


def test_session_id_is_reused():
    sid = post("hi").json()["session_id"]
    assert post("thanks", sid).json()["session_id"] == sid


def test_unknown_session_id_gets_a_new_one():
    assert post("hi", "made_up_id").json()["session_id"] != "made_up_id"


@pytest.mark.parametrize("bad", ["bad id!", "a" * 65])
def test_invalid_session_id_returns_422(bad):
    r = client.post("/chat", json={"message": "hi", "session_id": bad})
    assert r.status_code == 422


def test_sessions_are_isolated():
    a = post("hi").json()["session_id"]
    b = post("hi").json()["session_id"]
    assert a != b
    api.sessions.get_or_create(a).state = "confirming"
    body_a, body_b = post("hi", a).json(), post("hi", b).json()
    assert body_a["state"] == "confirming" and body_a["needs_confirmation"] is True
    assert body_b["state"] is None and body_b["needs_confirmation"] is False


def test_prefill_only_after_confirmation():
    sid = post("hi").json()["session_id"]
    s = api.sessions.get_or_create(sid)
    s.draft = BookingDraft(service_id="plumbing", start_date="2026-10-15", shift="Afternoon",
                           area="Baneshwor", name="Sita", phone="9800000000")
    for state in ("collecting", "confirming", "cancelled", "escalated"):
        s.state = state
        assert post("hi", sid).json()["prefill"] is None
    s.state = "ready"
    body = post("hi", sid).json()
    assert body["prefill"]["service_id"] == "plumbing"
    assert body["prefill"]["phone"] == "9800000000"
    assert body["needs_confirmation"] is False


def test_redact():
    assert redact("call +977-9852024365") == "call [phone]"
    assert redact("my number is 98 0000 0000") == "my number is [phone]"
    assert redact("mail sita@example.com") == "mail [email]"
    assert redact("tomorrow 2026-10-13 at 5pm") == "tomorrow 2026-10-13 at 5pm"


def test_log_masks_phone_and_email(isolate):
    post("my number is 9800000000 and email sita@example.com")
    text = isolate.read_text(encoding="utf-8")
    assert "9800000000" not in text and "sita@example.com" not in text
    assert "[phone]" in text and "[email]" in text


def test_log_hides_messages_during_booking(isolate):
    sid = post("hi").json()["session_id"]
    api.sessions.get_or_create(sid).state = "collecting"
    post("Sita from Baneshwor", sid)
    text = isolate.read_text(encoding="utf-8")
    assert "Baneshwor" not in text
    assert "[booking details redacted]" in text


def test_log_has_no_raw_session_id(isolate):
    sid = post("hi").json()["session_id"]
    assert sid not in isolate.read_text(encoding="utf-8")