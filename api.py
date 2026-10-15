import hashlib
import json
import logging
import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal, Optional

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StringConstraints

from router import route
from service_matcher import CONTACT, SERVICES
from session_store import Session, SessionStore
from booking_flow import handle, nepal_today

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("homesewa")

ROOT_DIR = Path(__file__).resolve().parent
LOG_PATH = ROOT_DIR / "chat_log.jsonl"
_log_lock = threading.Lock()
SERVICE_BY_ID = {s["id"]: s for s in SERVICES}
sessions = SessionStore()

# Set ALLOWED_ORIGINS="https://homesewa.app,http://localhost:3000" when deploying
ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",") if o.strip()]

app = FastAPI(title="HomeSewa Assistant")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

SessionId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]


class ChatRequest(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    session_id: Optional[SessionId] = None


class Link(BaseModel):
    label: str
    url: str


class Contact(BaseModel):
    phone: str
    whatsapp: str
    email: str


class ChatResponse(BaseModel):
    answer: str
    route: Literal["greeting", "faq", "service", "escalate", "fallback","booking"]
    links: list[Link] = []
    contact: Optional[Contact] = None
    session_id: str
    state: Optional[Literal["collecting", "confirming", "ready", "cancelled", "escalated"]] = None
    needs_confirmation: bool = False
    prefill: Optional[dict[str, str]] = None


def build_response(result: dict, session: Session) -> ChatResponse:
    route_name, answer = result["route"], result["answer"]
    links, contact = [], None

    if route_name == "service":
        svc = SERVICE_BY_ID[result["id"]]
        answer = answer.split("\n")[0]
        links = [
            Link(label="Book now", url=svc["book_url"]),
            Link(label="View details", url=svc["url"]),
        ]
        contact = Contact(**CONTACT)
    elif route_name in ("escalate", "fallback"):
        answer = answer.split("\n")[0]
        contact = Contact(**CONTACT)

    if result.get("contact") and contact is None:   # the flow can ask for the contact card
        contact = Contact(**CONTACT)
        
    return ChatResponse(
        answer=answer,
        route=route_name,
        links=links,
        contact=contact,
        session_id=session.id,
        state=session.state,
        needs_confirmation=session.state == "confirming",
        prefill=session.prefill(),
    )


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"\+?\d[\d\s\-]{7,}\d")


def redact(text: str) -> str:
    """Remove emails and phone-like numbers (9+ digits) before anything is logged."""
    text = _EMAIL.sub("[email]", text)
    return _PHONE.sub(lambda m: "[phone]" if sum(c.isdigit() for c in m.group()) >= 9 else m.group(), text)


def log_chat(query: str, result: dict, ms: float, session: Session, was_active: bool = False) -> None:
    in_booking = was_active or session.state in ("collecting", "confirming")
    row = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "session": hashlib.sha256(session.id.encode()).hexdigest()[:8],
        "query": "[booking details redacted]" if in_booking else redact(query),
        "route": result["route"],
        "id": result["id"],
        "scores": result["scores"],
        "ms": round(ms, 1),
    }
    try:
        with _log_lock, LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        logger.exception("Could not write chat log")



@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong. Please try again."})


@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    t0 = time.perf_counter()
    session = sessions.get_or_create(req.session_id)
    with session.lock:
        was_active = session.state in ("collecting", "confirming")
        result = handle(session, req.message, nepal_today(), route)
        response = build_response(result, session)
        log_chat(req.message, result, (time.perf_counter() - t0) * 1000, session, was_active)
    return response