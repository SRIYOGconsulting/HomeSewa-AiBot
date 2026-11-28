"""POST /transcribe: audio in, text out. Nothing is stored or logged."""
import time
from collections import defaultdict, deque

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from app import config
from app.voice import transcriber

router = APIRouter()
_hits = defaultdict(deque)  # ip -> timestamps of recent requests


def _rate_ok(ip: str) -> bool:
    now = time.monotonic()
    q = _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= config.VOICE_RATE_PER_MINUTE:
        return False
    q.append(now)
    return True


@router.post("/transcribe")
async def transcribe(request: Request, consent: bool = False):
    if not consent:
        raise HTTPException(400, "consent=true is required to process audio")

    ip = request.client.host if request.client else "unknown"
    if not _rate_ok(ip):
        raise HTTPException(429, "too many voice requests, try again in a minute",
                            headers={"Retry-After": "60"})

    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > config.VOICE_MAX_BYTES:
        raise HTTPException(413, "audio is too large")
    audio = await request.body()
    if len(audio) > config.VOICE_MAX_BYTES:
        raise HTTPException(413, "audio is too large")

    try:
        result = await run_in_threadpool(transcriber.transcribe, audio)
    except transcriber.Busy:
        raise HTTPException(503, "voice service is busy, try again",
                            headers={"Retry-After": "5"})
    except transcriber.AudioError as e:
        raise HTTPException(422, str(e))

    words = len(result.text.split())
    return {
        "text": result.text,
        "heard_speech": result.heard_speech,
        "check_text": (not result.heard_speech) or words < 2,
    }