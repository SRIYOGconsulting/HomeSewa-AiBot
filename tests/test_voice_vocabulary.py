from app.booking import slot_extractor
from app.voice import vocabulary

# The chatbot writes these two names differently from the usual spelling. Voice uses the usual spelling.
SPELLING = {"Bouddha": "Boudha", "Kalimiti": "Kalimati"}


def chatbot_areas() -> set:
    names = slot_extractor._AREA_NAMES
    values = names.values() if isinstance(names, dict) else names
    return {SPELLING.get(n, n) for n in values}


def test_voice_areas_match_the_chatbots_areas():
    assert set(vocabulary.AREA_WORDS) == chatbot_areas()


def test_no_area_is_listed_twice():
    assert len(vocabulary.PROMPT_AREAS) == len(set(vocabulary.PROMPT_AREAS))


def test_prompt_uses_the_first_areas_in_order():
    n = vocabulary.PROMPT_AREA_COUNT
    assert 1 <= n <= len(vocabulary.PROMPT_AREAS)
    assert vocabulary.PROMPT_TEXT.endswith(", ".join(vocabulary.PROMPT_AREAS[:n]) + ".")


def test_prompt_names_services_and_days():
    for word in vocabulary.SERVICE_WORDS + vocabulary.WEEKDAYS:
        assert word in vocabulary.PROMPT_TEXT