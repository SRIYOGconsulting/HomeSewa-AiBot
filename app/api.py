"""The web service. One job: take a customer message, return the chatbot's reply.

Run:  uvicorn app.api:app --reload      (then open http://127.0.0.1:8000/docs)
"""
import logging
import secrets
import time
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app import config
from app.booking.booking_flow import handle, nepal_today
from app.booking.session_store import SessionStore
from app.chat_log import log_booking, log_chat, purge_old_logs
from app.core.router import route
from app.voice import transcriber
from app.voice.routes import router as voice_router

log = logging.getLogger("chatbot.api")
store = SessionStore()
limiter = Limiter(key_func=get_remote_address)


@asynccontextmanager
async def lifespan(app: FastAPI):
    purge_old_logs()                                   # delete logs older than the retention period
    route("what services do you offer")                # load the model now, not on the first customer's message
    try:
        transcriber.warm_up()                          # load the speech model now too
    except Exception:
        log.exception("speech model could not be loaded; /transcribe will retry on first use")
    yield


app = FastAPI(title="HomeSewa Chatbot API", version="1.0.0", lifespan=lifespan,
              description="Answers questions about HomeSewa and prepares booking requests. "
                          "It never books anything: the customer reviews and submits the website form.")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS,
                   allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type", "X-API-Key"])
app.include_router(voice_router)


class ChatRequest(BaseModel):
    message: str = Field(..., max_length=config.MAX_MESSAGE_CHARS, description="What the customer typed.")
    session_id: Optional[str] = Field(None, max_length=100,
                                      description="Leave out on the first message. Send back the one you received.")

    @field_validator("message")
    @classmethod
    def not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("message must not be empty")
        return v


class ChatResponse(BaseModel):
    session_id: str = Field(..., description="Send this back with the next message.")
    answer: str
    route: str = Field(..., description="greeting, faq, service, booking, escalate or fallback")
    id: Optional[str] = Field(None, description="Id of the FAQ entry or service used, if any.")
    state: Optional[str] = Field(None, description="Booking state: collecting, confirming, ready, cancelled, "
                                                   "escalated, or null when no booking is going on.")
    prefill: Optional[dict] = Field(None, description="Form data. Only present when state is 'ready'.")
    contact: bool = Field(False, description="True when the reply points the customer to HomeSewa directly.")
    guardrail: Optional[str] = Field(None, description="Set when the bot refused the request, and why.")


@app.get("/health")
def health():
    return {"status": "ok", "active_sessions": len(store)}


@app.post("/chat", response_model=ChatResponse)
@limiter.limit(lambda: config.RATE_LIMIT)
def chat(request: Request, body: ChatRequest):
    started = time.perf_counter()
    session = store.get_or_create(body.session_id)
    try:
        with session.lock:                             # one message at a time per customer
            reply = handle(session, body.message, nepal_today(), route)
            state, prefill = session.state, session.prefill()
    except Exception:
        log.exception("chat failed")
        raise HTTPException(status_code=500, detail="Something went wrong. Please try again.")
    log_chat(session.id, body.message, reply, state, round((time.perf_counter() - started) * 1000))
    if state == "ready" and prefill:                   # the chatbot has just filled in a booking form
        log_booking("prefilled", session.id, prefill)
    return ChatResponse(session_id=session.id, answer=reply["answer"], route=reply["route"], id=reply.get("id"),
                        state=state, prefill=prefill, contact=bool(reply.get("contact")),
                        guardrail=reply.get("guardrail"))


@app.delete("/sessions/{session_id}", status_code=204, response_class=Response)
def end_session(session_id: str):
    """Clears a customer's booking draft, for example when the website's chat is closed or reset."""
    store.delete(session_id)
    return Response(status_code=204)


class BookingSubmitted(BaseModel):
    session_id: str = Field(..., max_length=100, description="The session_id of the chat that filled the form.")
    booking_id: Optional[str] = Field(None, max_length=100, description="HomeSewa's own reference for the booking.")


@app.post("/bookings/submitted")
def booking_submitted(body: BookingSubmitted, x_api_key: Optional[str] = Header(None)):
    """Called by HomeSewa's own server (never by the browser) when a customer submits a form that the chatbot filled.
    It only adds a line to the booking log, so the booking can be traced back to the chat."""
    if not config.BOOKING_API_KEY:
        raise HTTPException(status_code=503, detail="Booking confirmation is not switched on.")
    if not x_api_key or not secrets.compare_digest(x_api_key.encode(), config.BOOKING_API_KEY.encode()):
        raise HTTPException(status_code=401, detail="Invalid API key.")
    log_booking("submitted", body.session_id, booking_id=body.booking_id)
    return {"ok": True}