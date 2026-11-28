"""Turns a short audio clip into text.

The model is loaded once and kept in memory. The clip is read from memory and is never written to disk, and
nothing about its content (audio or text) is logged here.
"""
import io
import threading
import time
from dataclasses import dataclass

from app import config
from app.voice.postprocess import clean
from app.voice.vocabulary import PROMPT_TEXT


class AudioError(ValueError):
    """The clip cannot be used: empty, too large, too long, or not audio."""


class Busy(RuntimeError):
    """Too many clips are being transcribed at the moment."""


@dataclass(frozen=True)
class Transcript:
    text: str                 # what to show the customer (cleaned)
    raw: str                  # what the model wrote
    heard_speech: bool        # False when the clip was silent or only noise
    audio_seconds: float
    seconds: float            # how long the transcription took


_model = None
_model_lock = threading.Lock()
_slots = None


def _load_model():
    from faster_whisper import WhisperModel
    return WhisperModel(config.VOICE_MODEL, device="cpu", compute_type="int8", cpu_threads=config.VOICE_CPU_THREADS)


def get_model():
    global _model
    with _model_lock:
        if _model is None:
            _model = _load_model()
        return _model


def set_model(model) -> None:
    """Use a given model (for tests), or None to load a fresh one on the next call."""
    global _model, _slots
    with _model_lock:
        _model, _slots = model, None


def _get_slots():
    global _slots
    with _model_lock:
        if _slots is None:
            _slots = threading.BoundedSemaphore(config.VOICE_MAX_CONCURRENT)
        return _slots


def warm_up() -> None:
    get_model()


def transcribe(audio: bytes) -> Transcript:
    if not audio:
        raise AudioError("The recording is empty.")
    if len(audio) > config.VOICE_MAX_BYTES:
        raise AudioError("The recording is too large.")
    slots = _get_slots()
    if not slots.acquire(timeout=config.VOICE_QUEUE_SECONDS):
        raise Busy("Too many recordings are being processed. Please try again in a moment.")
    try:
        model = get_model()
        started = time.perf_counter()
        try:
            segments, info = model.transcribe(io.BytesIO(audio), language="en", beam_size=config.VOICE_BEAM_SIZE,
                                              vad_filter=True, initial_prompt=PROMPT_TEXT)
        except Exception as error:                 # the library raises many kinds of errors for bad audio
            raise AudioError("The recording could not be read as audio.") from error
        if info.duration > config.VOICE_MAX_SECONDS:
            raise AudioError(f"The recording is longer than {config.VOICE_MAX_SECONDS} seconds.")
        if getattr(info, "duration_after_vad", info.duration) < 0.3:
            raw = ""                               # nothing but silence or noise
        else:
            raw = " ".join(s.text.strip() for s in segments).strip()
        text = clean(raw)
        return Transcript(text=text, raw=raw, heard_speech=bool(text), audio_seconds=round(info.duration, 1),
                          seconds=round(time.perf_counter() - started, 2))
    finally:
        slots.release()
