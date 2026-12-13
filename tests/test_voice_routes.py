import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.voice import routes, transcriber
from app.voice.transcriber import Transcript


@pytest.fixture
def client(monkeypatch):
    routes._hits.clear()
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def fake(text="i need a plumber in kalanki", speech=True):
    return lambda audio: Transcript(text=text, raw=text, heard_speech=speech,
                                    audio_seconds=3.0, seconds=1.0)


def test_requires_consent(client):
    assert client.post("/transcribe", content=b"abc").status_code == 400


def test_returns_text(client, monkeypatch):
    monkeypatch.setattr(transcriber, "transcribe", fake())
    r = client.post("/transcribe?consent=true", content=b"abc")
    assert r.status_code == 200
    assert r.json()["text"] == "i need a plumber in kalanki"
    assert r.json()["check_text"] is False


def test_silence_flags_check(client, monkeypatch):
    monkeypatch.setattr(transcriber, "transcribe", fake("", False))
    j = client.post("/transcribe?consent=true", content=b"abc").json()
    assert j["heard_speech"] is False and j["check_text"] is True


def test_bad_audio_is_422(client, monkeypatch):
    def boom(audio): raise transcriber.AudioError("cannot read audio")
    monkeypatch.setattr(transcriber, "transcribe", boom)
    assert client.post("/transcribe?consent=true", content=b"x").status_code == 422


def test_busy_is_503(client, monkeypatch):
    def boom(audio): raise transcriber.Busy()
    monkeypatch.setattr(transcriber, "transcribe", boom)
    r = client.post("/transcribe?consent=true", content=b"x")
    assert r.status_code == 503 and r.headers["retry-after"] == "5"


def test_too_large_is_413(client, monkeypatch):
    monkeypatch.setattr(transcriber, "transcribe", fake())
    big = b"0" * (routes.config.VOICE_MAX_BYTES + 1)
    assert client.post("/transcribe?consent=true", content=big).status_code == 413


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(transcriber, "transcribe", fake())
    monkeypatch.setattr(routes.config, "VOICE_RATE_PER_MINUTE", 2)
    codes = [client.post("/transcribe?consent=true", content=b"x").status_code
             for _ in range(3)]
    assert codes == [200, 200, 429]

def test_old_ip_addresses_are_forgotten(monkeypatch):
    routes._hits.clear()
    monkeypatch.setattr(routes, "_last_sweep", 0.0)
    now = [1000.0]
    monkeypatch.setattr(routes.time, "monotonic", lambda: now[0])
    for i in range(500):                          # 500 different customers, one voice message each
        assert routes._rate_ok(f"10.0.0.{i}")
    assert len(routes._hits) == 500
    now[0] += 120                                 # two minutes later, one new customer
    assert routes._rate_ok("10.0.1.1")
    assert list(routes._hits) == ["10.0.1.1"]     # the old addresses are gone


def test_rate_limit_still_works_after_a_sweep(monkeypatch):
    routes._hits.clear()
    monkeypatch.setattr(routes, "_last_sweep", 0.0)
    monkeypatch.setattr(routes.time, "monotonic", lambda: 5000.0)
    for _ in range(routes.config.VOICE_RATE_PER_MINUTE):
        assert routes._rate_ok("1.2.3.4")
    assert not routes._rate_ok("1.2.3.4")
