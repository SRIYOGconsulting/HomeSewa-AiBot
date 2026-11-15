"""Chat logs: one JSON line per message, one file per day, deleted after LOG_RETENTION_DAYS.

By default a log line holds no text from the customer: only the route, the booking state and timings.
Set LOG_TEXT=1 to also keep the message with digits and e-mail addresses masked (names cannot be masked).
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
_FILE = re.compile(r"^chat-(\d{4}-\d{2}-\d{2})\.jsonl$")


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
    try:
        folder = Path(config.LOG_DIR)
        folder.mkdir(parents=True, exist_ok=True)
        with _lock, open(folder / f"chat-{now.date().isoformat()}.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        _log.exception("could not write the chat log")


def purge_old_logs(days: int = None, today: date = None) -> int:
    """Deletes daily log files older than 'days'. Returns how many were deleted."""
    days = config.LOG_RETENTION_DAYS if days is None else days
    cutoff = (today or datetime.now(timezone.utc).date()) - timedelta(days=days)
    folder = Path(config.LOG_DIR)
    deleted = 0
    if not folder.is_dir():
        return 0
    for path in folder.iterdir():
        m = _FILE.match(path.name)
        if not m:
            continue
        try:
            if date.fromisoformat(m.group(1)) < cutoff:
                path.unlink()
                deleted += 1
        except (ValueError, OSError):
            _log.exception("could not delete %s", path.name)
    return deleted