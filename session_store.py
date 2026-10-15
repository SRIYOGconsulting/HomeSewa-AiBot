import os
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from booking_schema import BookingDraft

SESSION_TTL_SECONDS = int(os.getenv("SESSION_TTL_SECONDS", "1800"))  # 30 minutes idle
MAX_SESSIONS = int(os.getenv("MAX_SESSIONS", "5000"))
PURGE_INTERVAL = 60.0  # seconds between cleanups of expired sessions


@dataclass
class Session:
    id: str
    draft: BookingDraft = field(default_factory=BookingDraft)
    state: Optional[str] = None          # None, or one of booking_schema.STATES
    asking: tuple = ()                   # the fields the bot's last question asked for
    queued: tuple = ()                   # other services the customer mentioned
    last_seen: float = 0.0
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    def prefill(self) -> Optional[dict]:
        """Booking data for the frontend form. Only after explicit confirmation."""
        if self.state != "ready":
            return None
        return self.draft.model_dump(exclude_none=True)


class SessionStore:
    """In-memory sessions with idle expiry. Per process: lost on restart, not shared."""

    def __init__(self, ttl: float = SESSION_TTL_SECONDS, max_sessions: int = MAX_SESSIONS,
                 clock: Callable[[], float] = time.monotonic):
        self.ttl = ttl
        self.max_sessions = max_sessions
        self._clock = clock
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()
        self._last_purge = clock()

    def get_or_create(self, session_id: Optional[str] = None) -> Session:
        now = self._clock()
        with self._lock:
            if now - self._last_purge >= PURGE_INTERVAL:
                self._purge(now)
            s = self._sessions.get(session_id) if session_id else None
            if s is not None and now - s.last_seen > self.ttl:
                del self._sessions[session_id]
                s = None
            if s is None:
                if len(self._sessions) >= self.max_sessions:
                    self._evict_oldest()
                s = Session(id=secrets.token_urlsafe(16))
                self._sessions[s.id] = s
            s.last_seen = now
            return s

    def delete(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    def purge(self) -> int:
        with self._lock:
            return self._purge(self._clock())

    def _purge(self, now: float) -> int:
        expired = [i for i, s in self._sessions.items() if now - s.last_seen > self.ttl]
        for i in expired:
            del self._sessions[i]
        self._last_purge = now
        return len(expired)

    def _evict_oldest(self) -> None:
        oldest = min(self._sessions.values(), key=lambda s: s.last_seen)
        del self._sessions[oldest.id]

    def __len__(self) -> int:
        with self._lock:
            return len(self._sessions)