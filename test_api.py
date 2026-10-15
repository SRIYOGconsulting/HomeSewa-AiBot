import importlib
import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
import api
from api import app



client = TestClient(app)

@pytest.fixture(autouse=True)
def isolate_log(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "LOG_PATH", tmp_path / "chat_log.jsonl")



def post(message):
    return client.post("/chat", json={"message": message})


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_greeting():
    body = post("hi").json()
    assert body["route"] == "greeting"
    assert body["links"] == []
    assert body["contact"] is None


def test_faq():
    body = post("Does HomeSewa provide residential cleaning?").json()
    assert body["route"] == "faq"
    assert body["links"] == []
    assert body["contact"] is None


def test_service():
    body = post("do you do plumbing").json()
    assert body["route"] == "service"
    assert len(body["links"]) == 2
    assert body["contact"] is not None
    assert "http" not in body["answer"]      # URLs must only be in links


@pytest.mark.parametrize("message,expected", [
    ("i want a refund", "escalate"),
    ("can you fix my car", "fallback"),
])

def test_contact_routes(message, expected):
    body = post(message).json()
    assert body["route"] == expected
    assert body["links"] == []
    assert body["contact"] is not None
    assert "Phone:" not in body["answer"]    # contact info must only be in contact


@pytest.mark.parametrize("payload", [
    {"message": ""},
    {"message": "   "},
    {"message": "a" * 501},
    {},
])
def test_bad_input_returns_422(payload):
    assert client.post("/chat", json=payload).status_code == 422


def test_max_length_is_accepted():
    assert post("a" * 500).status_code == 200


def test_import_from_other_cwd_works(monkeypatch, tmp_path):
    root = Path(__file__).resolve().parent
    monkeypatch.chdir(tmp_path)
    for name in ["api", "router", "retriever", "service_matcher", "typo_fix", "data_loader", "booking_schema", "session_store","slot_extractor","booking_flow"]:
        sys.modules.pop(name, None)

    sys.path.insert(0, str(root))
    mod = importlib.import_module("api")
    assert mod.app is not None