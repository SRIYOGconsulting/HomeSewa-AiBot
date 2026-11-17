import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import config
from app.api import app, limiter
from app.chat_log import purge_old_logs
from scripts.booking_report import load

BOOK = ("i need a plumber tomorrow morning in baneshwor, my name is sita, 9800000000, urgent, below 1 lakh")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "RATE_LIMIT", "1000/minute")
    monkeypatch.setattr(config, "BOOKING_LOG_CONTACT", True)
    monkeypatch.setattr(config, "BOOKING_API_KEY", "test-key")
    limiter.reset()
    with TestClient(app) as c:
        yield c


def book(client):
    sid = client.post("/chat", json={"message": BOOK}).json()["session_id"]
    client.post("/chat", json={"message": "yes", "session_id": sid})
    return sid


def booking_lines(folder):
    return [json.loads(x) for f in folder.glob("booking-*.jsonl") for x in f.read_text(encoding="utf-8").splitlines()]


def test_a_filled_form_is_logged_with_the_customer(client, tmp_path):
    sid = book(client)
    lines = booking_lines(tmp_path)
    assert len(lines) == 1
    rec = lines[0]
    assert rec["event"] == "prefilled" and rec["session_id"] == sid
    assert rec["name"] and rec["phone"] == "9800000000" and rec["service_id"]


def test_contact_details_can_be_switched_off(client, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "BOOKING_LOG_CONTACT", False)
    book(client)
    rec = booking_lines(tmp_path)[0]
    assert "name" not in rec and "phone" not in rec
    assert rec["service_id"]


def test_ordinary_chat_and_unfinished_booking_are_not_logged(client, tmp_path):
    client.post("/chat", json={"message": "what services do you offer"})
    client.post("/chat", json={"message": BOOK})            # summary shown, customer has not said yes
    assert booking_lines(tmp_path) == []


def test_website_confirms_a_submission(client, tmp_path):
    sid = book(client)
    r = client.post("/bookings/submitted", json={"session_id": sid, "booking_id": "HS-1001"},
                    headers={"X-API-Key": "test-key"})
    assert r.status_code == 200
    events = [x["event"] for x in booking_lines(tmp_path)]
    assert events == ["prefilled", "submitted"]
    assert booking_lines(tmp_path)[1]["booking_id"] == "HS-1001"


def test_submission_needs_the_right_key(client, tmp_path):
    body = {"session_id": "abc"}
    assert client.post("/bookings/submitted", json=body).status_code == 401
    assert client.post("/bookings/submitted", json=body, headers={"X-API-Key": "wrong"}).status_code == 401
    assert booking_lines(tmp_path) == []


def test_submission_is_off_without_a_configured_key(client, monkeypatch):
    monkeypatch.setattr(config, "BOOKING_API_KEY", "")
    r = client.post("/bookings/submitted", json={"session_id": "abc"}, headers={"X-API-Key": ""})
    assert r.status_code == 503


def test_report_shows_status(client, tmp_path):
    first = book(client)
    book(client)
    client.post("/bookings/submitted", json={"session_id": first, "booking_id": "HS-7"},
                headers={"X-API-Key": "test-key"})
    rows = load(30, tmp_path)
    assert len(rows) == 2
    assert sorted(r["status"] for r in rows) == ["prefilled only", "submitted"]


def test_booking_logs_have_their_own_retention(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    today = date(2026, 11, 16)
    old_chat = tmp_path / f"chat-{(today - timedelta(days=100)).isoformat()}.jsonl"
    mid_booking = tmp_path / f"booking-{(today - timedelta(days=100)).isoformat()}.jsonl"
    old_booking = tmp_path / f"booking-{(today - timedelta(days=400)).isoformat()}.jsonl"
    for f in (old_chat, mid_booking, old_booking):
        f.write_text("x")
    assert purge_old_logs(90, today, 365) == 2
    assert mid_booking.exists() and not old_chat.exists() and not old_booking.exists()