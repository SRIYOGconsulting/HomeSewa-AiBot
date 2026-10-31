from datetime import date

from app.booking import extractor, llm_extractor

TODAY = date(2026, 10, 12)
MESSAGE = "my tap is dripping, Sita here"          # the rules cannot find the name; a model can
FAKE_MODEL = lambda prompt: '{"name": "Sita"}'


def run(switch, model):
    llm_extractor.set_llm(model)
    try:
        return extractor.extract_slots(MESSAGE, TODAY)
    finally:
        llm_extractor.set_llm(None)


def test_switch_off_means_rules_only(monkeypatch):
    monkeypatch.setattr(extractor, "USE_LLM_EXTRACTOR", False)
    assert "name" not in run(False, FAKE_MODEL).slots


def test_switch_on_uses_the_model_for_gaps(monkeypatch):
    monkeypatch.setattr(extractor, "USE_LLM_EXTRACTOR", True)
    assert run(True, FAKE_MODEL).slots["name"] == "Sita"


def test_switch_on_without_a_model_falls_back_to_rules(monkeypatch):
    monkeypatch.setattr(extractor, "USE_LLM_EXTRACTOR", True)
    assert "name" not in run(True, None).slots
