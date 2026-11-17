"""Two kinds of logs, one JSON line per event, one file per day.

chat-DATE.jsonl     one line per message. By default no text from the customer: only the route, the booking
                    state and timings. LOG_TEXT=1 also keeps the message with digits and e-mails masked.
                    Deleted after LOG_RETENTION_DAYS.
booking-DATE.jsonl  one line each time the chatbot prepared a booking form ("prefilled") and each time the website
                    reports that the customer submitted it ("submitted"). Holds the booking details and, if
                    BOOKING_LOG_CONTACT=1, the customer's name and phone. Deleted after BOOKING_LOG_RETENTION_DAYS.
"""
import hashlib
import json
import logging
import re
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from app import config

_log = logging.getLogger("chatbot.log")
_lock = threading.Lock()
_DIGITS = re.compile(r"\d")
_EMAIL = re.compile(r"\S+@\S+")
_FILE = re.compile(r"^(chat|booking)-(\d{4}-\d{2}-\d{2})\.jsonl$")
_BOOKING_FIELDS = ("service_id", "start_date", "shift", "city", "area", "priority", "budget")


def mask(text: str) -> str:
    """Hides phone numbers and e-mail addresses."""
    return _DIGITS.sub("#", _EMAIL.sub("[email]", text))


def log_chat(session_id: str, message: str, reply: dict, state, millis: int) -> None:
    """Writes one line. A logging problem must never break a chat reply."""
    now = datetime.now(timezone.utc)
    record = {
        "time": now.isoformat(timespec="seconds"),
        "session": hashlib.sha256(session_id.encode()).hexdigest()[:8],   # not the real id
        "route": reply.get("route"),
        "id": reply.get("id"),
        "state": state,
        "guardrail": reply.get("guardrail"),
        "chars": len(message),
        "ms": millis,
    }
    if config.LOG_TEXT:
        record["message"] = mask(message)
    _append("chat", now, record)


def log_booking(event: str, session_id: str, prefill: dict = None, booking_id: str = None) -> None:
    """event is 'prefilled' (the chatbot filled the form) or 'submitted' (the website says the customer submitted it)."""
    now = datetime.now(timezone.utc)
    record = {"time": now.isoformat(timespec="seconds"), "event": event, "session_id": session_id}
    if booking_id:
        record["booking_id"] = booking_id
    if prefill:
        record.update({k: prefill[k] for k in _BOOKING_FIELDS if k in prefill})
        if config.BOOKING_LOG_CONTACT:
            record.update({k: prefill[k] for k in ("name", "phone") if k in prefill})
    _append("booking", now, record)


def _append(prefix: str, now: datetime, record: dict) -> None:
    try:
        folder = Path(config.LOG_DIR)
        folder.mkdir(parents=True, exist_ok=True)
        with _lock, open(folder / f"{prefix}-{now.date().isoformat()}.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        _log.exception("could not write the %s log", prefix)


def purge_old_logs(days: int = None, today: date = None, booking_days: int = None) -> int:
    """Deletes daily log files older than their retention. Returns how many were deleted."""
    keep = {"chat": config.LOG_RETENTION_DAYS if days is None else days,
            "booking": config.BOOKING_LOG_RETENTION_DAYS if booking_days is None else booking_days}
    today = today or datetime.now(timezone.utc).date()
    folder = Path(config.LOG_DIR)
    deleted = 0
    if not folder.is_dir():
        return 0
    for path in folder.iterdir():
        m = _FILE.match(path.name)
        if not m:
            continue
        try:
            if date.fromisoformat(m.group(2)) < today - timedelta(days=keep[m.group(1)]):
                path.unlink()
                deleted += 1
        except (ValueError, OSError):
            _log.exception("could not delete %s", path.name)
    return deleted