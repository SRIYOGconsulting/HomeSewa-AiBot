from datetime import date

import pytest

from app.booking import llm_extractor
from app.booking.llm_extractor import build_prompt, check, extract_hybrid, parse_json
from app.booking.slot_extractor import Extraction

TODAY = date(2026, 10, 12)  # Monday


def reply(text):
    return lambda prompt: text


def rules_returning(slots=None, issues=None):
    return lambda text, today, expecting=None: Extraction(slots=dict(slots or {}), issues=dict(issues or {}))


def test_parse_json_accepts_a_code_fence_and_extra_words():
    raw = 'Sure! ```json\n{"name": "Sita", "phone": null}\n```'
    assert parse_json(raw) == {"name": "Sita", "phone": None}


def test_parse_json_repairs_a_word_without_quotes():
    raw = '{"service_id": plumbing, "area": "Thamel", "name": null, "budget": null}'
    assert parse_json(raw) == {"service_id": "plumbing", "area": "Thamel", "name": None, "budget": None}


@pytest.mark.parametrize("raw", ["no json here", "{bad json}", "[1, 2]", ""])
def test_parse_json_rejects_garbage(raw):
    assert parse_json(raw) is None


def test_null_values_are_ignored():
    keys = ["service_id", "start_date", "shift", "area", "name", "phone", "priority", "budget"]
    assert check({k: None for k in keys}, "hello", TODAY) == ({}, {})


def test_invented_name_is_dropped():
    slots, dropped = check({"name": "Ram"}, "I need a plumber", TODAY)
    assert slots == {} and dropped["name"] == "not in the message"


def test_name_and_phone_are_taken_from_the_message():
    slots, dropped = check({"name": "sita", "phone": "+977-9800000000"}, "I am sita, call 9800000000", TODAY)
    assert slots == {"name": "Sita", "phone": "9800000000"} and dropped == {}


def test_invented_or_invalid_phone_is_dropped():
    assert "phone" in check({"phone": "9811111111"}, "my number is 9800000000", TODAY)[1]
    assert "phone" in check({"phone": "12345"}, "my number is 12345", TODAY)[1]


def test_dates():
    assert check({"start_date": "2026-10-13"}, "tomorrow", TODAY)[0] == {"start_date": "2026-10-13"}
    assert check({"start_date": "2026-10-12"}, "today", TODAY)[0] == {"start_date": "2026-10-12"}
    for bad in ("2026-10-05", "13/10/2026", "2026-02-31"):
        assert "start_date" in check({"start_date": bad}, "x", TODAY)[1]


def test_shift_must_be_a_form_option():
    assert check({"shift": "morning"}, "morning", TODAY)[0] == {"shift": "Morning"}
    assert "shift" in check({"shift": "Evening"}, "evening", TODAY)[1]


def test_area_must_be_a_form_option_and_named_in_the_message():
    assert "area" in check({"area": "Thamel"}, "my kitchen tap leaks", TODAY)[1]
    assert check({"area": "Thamel"}, "come to Thamel", TODAY)[0] == {"area": "Thamel"}
    assert "area" in check({"area": "Pokhara"}, "come to Pokhara", TODAY)[1]


def test_unknown_service_is_dropped():
    assert "service_id" in check({"service_id": "car-wash"}, "wash my car", TODAY)[1]
    assert check({"service_id": "plumbing"}, "my tap drips", TODAY)[0] == {"service_id": "plumbing"}


def test_budget_needs_an_amount_in_the_message():
    assert "budget" in check({"budget": "Below 5 Lakh"}, "a cheap fix please", TODAY)[1]
    assert check({"budget": "Below 5 Lakh"}, "around 2 lakh", TODAY)[0] == {"budget": "Below 5 Lakh"}


def test_rules_win_over_the_model():
    ex, info = extract_hybrid("plumber tomorrow", TODAY, llm=reply('{"service_id": "painting"}'),
                              rules=rules_returning({"service_id": "plumbing"}))
    assert ex.slots == {"service_id": "plumbing"} and info["added"] == []


def test_model_fills_a_gap_the_rules_left():
    ex, info = extract_hybrid("my kitchen tap is dripping, I am Sita", TODAY,
                              llm=reply('{"service_id": "plumbing", "name": "Sita"}'), rules=rules_returning())
    assert ex.slots == {"service_id": "plumbing", "name": "Sita"}
    assert info["added"] == ["service_id", "name"] and info["used"] is True


def test_a_rule_issue_is_not_overridden():
    ex, info = extract_hybrid("I need a massage", TODAY, llm=reply('{"service_id": "massage-therapy"}'),
                              rules=rules_returning(issues={"service_id": "ambiguous"}))
    assert ex.slots == {} and ex.issues == {"service_id": "ambiguous"} and info["added"] == []


def test_invalid_json_falls_back_to_the_rules():
    ex, info = extract_hybrid("x", TODAY, llm=reply("sorry, I cannot"), rules=rules_returning({"area": "Thamel"}))
    assert ex.slots == {"area": "Thamel"} and info["used"] is False and info["error"] == "not valid JSON"


def test_a_model_error_falls_back_to_the_rules():
    def broken(prompt):
        raise RuntimeError("out of memory")
    ex, info = extract_hybrid("x", TODAY, llm=broken, rules=rules_returning({"area": "Thamel"}))
    assert ex.slots == {"area": "Thamel"} and info["error"] == "RuntimeError: out of memory"


def test_no_model_means_rules_only():
    llm_extractor.set_llm(None)
    ex, info = extract_hybrid("x", TODAY, rules=rules_returning({"area": "Thamel"}))
    assert ex.slots == {"area": "Thamel"} and info["error"] == "no model set"


def test_llm_only_mode_ignores_the_rules():
    ex, info = extract_hybrid("I am Sita", TODAY, llm=reply('{"name": "Sita"}'), mode="llm_only",
                              rules=rules_returning({"area": "Thamel"}))
    assert ex.slots == {"name": "Sita"}


def test_unknown_mode_is_refused():
    with pytest.raises(ValueError):
        extract_hybrid("x", TODAY, mode="magic")


def test_prompt_has_what_the_model_needs():
    p = build_prompt("book a plumber", TODAY, expecting="area")
    for part in ("2026-10-12", "Monday", "plumbing", "Thamel", "Morning", "Urgent", "Below 1 Lakh",
                 "book a plumber", "area"):
        assert part in p
