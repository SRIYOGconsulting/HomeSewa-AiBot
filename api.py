import json
import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal, Optional

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StringConstraints
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from router import route
from service_matcher import CONTACT, SERVICES

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("homesewa")

ROOT_DIR = Path(__file__).resolve().parent
LOG_PATH = Path(os.getenv("CHAT_LOG_PATH", ROOT_DIR / "chat_log.jsonl"))
_log_lock = threading.Lock()
SERVICE_BY_ID = {s["id"]: s for s in SERVICES}

# e.g. ALLOWED_ORIGINS="https://homesewa.app,http://localhost:3000"
ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",") if o.strip()]
RATE_LIMIT = os.getenv("RATE_LIMIT", "30/minute")

limiter = Limiter(key_func=get_remote_address)


@asynccontextmanager
async def lifespan(app: FastAPI):
    route("do you do plumbing")  # warm-up: loads models and runs one full routing pass
    logger.info("Warm-up done, ready to serve")
    yield


app = FastAPI(title="HomeSewa Assistant", version="1.0.0", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class ChatRequest(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class Link(BaseModel):
    label: str
    url: str


class Contact(BaseModel):
    phone: str
    whatsapp: str
    email: str


class ChatResponse(BaseModel):
    answer: str
    route: Literal["greeting", "faq", "service", "escalate", "fallback"]
    links: list[Link] = []
    contact: Optional[Contact] = None


def build_response(result: dict) -> ChatResponse:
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

    return ChatResponse(answer=answer, route=route_name, links=links, contact=contact)


def log_chat(query: str, result: dict, ms: float) -> None:
    row = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "query": query,
        "route": result["route"],
        "id": result["id"],
        "scores": result["scores"],
        "ms": round(ms, 1),
    }
    try:
        with _log_lock, LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        logger.exception("Could not write chat log")  # never fail a request because of logging


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong. Please try again."})


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
@limiter.limit(RATE_LIMIT)
def chat(request: Request, req: ChatRequest):
    t0 = time.perf_counter()
    result = route(req.message)
    log_chat(req.message, result, (time.perf_counter() - t0) * 1000)
    return build_response(result)