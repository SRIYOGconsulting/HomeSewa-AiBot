"""The voice endpoint must not keep or log what the customer said, on success or on failure."""
import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import config
from app.voice import routes, transcriber
from app.voice.transcriber import Transcript

SECRET_TEXT = "my phone is 9801234567"
SECRET_AUDIO = b"RIFF-secret-audio-bytes-1234"


@pytest.fixture
def client(tmp_path, monkeypatch):
    routes._hits.clear()
    monkeypatch.chdir(tmp_path)                                  # any file the endpoint wrote would appear here
    monkeypatch.setattr(config, "LOG_DIR", tmp_path / "logs")
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app, raise_server_exceptions=False)


def says(text=SECRET_TEXT):
    return lambda audio: Transcript(text=text, raw=text, heard_speech=True, audio_seconds=3.0, seconds=1.0)


def nothing_leaked(caplog, tmp_path):
    assert SECRET_TEXT not in caplog.text and "9801234567" not in caplog.text
    assert "secret-audio" not in caplog.text
    assert list(tmp_path.rglob("*")) == [], "the endpoint wrote a file"


def test_success_stores_and_logs_nothing(client, monkeypatch, caplog, tmp_path):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(transcriber, "transcribe", says())
    r = client.post("/transcribe?consent=true", content=SECRET_AUDIO)
    assert r.status_code == 200 and r.json()["text"] == SECRET_TEXT
    nothing_leaked(caplog, tmp_path)


def test_unreadable_audio_stores_and_logs_nothing(client, monkeypatch, caplog, tmp_path):
    caplog.set_level(logging.DEBUG)

    def fail(audio):
        raise transcriber.AudioError("could not read the audio")
    monkeypatch.setattr(transcriber, "transcribe", fail)
    assert client.post("/transcribe?consent=true", content=SECRET_AUDIO).status_code == 422
    nothing_leaked(caplog, tmp_path)


def test_unexpected_error_does_not_echo_the_audio_or_text(client, monkeypatch, caplog, tmp_path):
    caplog.set_level(logging.DEBUG)

    def crash(audio):
        raise RuntimeError("model crashed")
    monkeypatch.setattr(transcriber, "transcribe", crash)
    r = client.post("/transcribe?consent=true", content=SECRET_AUDIO)
    assert r.status_code == 500
    assert "secret-audio" not in r.text and SECRET_TEXT not in r.text
    nothing_leaked(caplog, tmp_path)


def test_without_consent_the_audio_is_never_processed(client, monkeypatch, caplog, tmp_path):
    called = []
    monkeypatch.setattr(transcriber, "transcribe", lambda audio: called.append(audio))
    assert client.post("/transcribe", content=SECRET_AUDIO).status_code == 400
    assert client.post("/transcribe?consent=false", content=SECRET_AUDIO).status_code == 400
    assert called == []
    nothing_leaked(caplog, tmp_path)


def test_oversized_audio_is_rejected_before_processing(client, monkeypatch):
    called = []
    monkeypatch.setattr(transcriber, "transcribe", lambda audio: called.append(audio))
    big = b"0" * (config.VOICE_MAX_BYTES + 1)
    assert client.post("/transcribe?consent=true", content=big).status_code == 413
    assert called == []