from datetime import date
import pytest
from app.booking.slot_extractor import (Parsed, extract_area, extract_budget, extract_priority, extract_service,
                                        extract_slots, parse_date, parse_name, parse_phone, parse_shift, parse_time)
TODAY = date(2026, 10, 12)  


@pytest.mark.parametrize("text,value,status", [
    ("tomorrow", "2026-10-13", "ok"),
    ("I need a plumber tomorrow at 5pm", "2026-10-13", "ok"),
    ("day after tomorrow", "2026-10-14", "ok"),
    ("today", "2026-10-12", "ok"),
    ("this Saturday morning", "2026-10-17", "ok"),
    ("Friday", "2026-10-16", "ok"),
    ("monday", "2026-10-19", "ok"),           # today is Monday: the next one
    ("next friday", None, "ambiguous"),
    ("19 October", "2026-10-19", "ok"),
    ("October 19th", "2026-10-19", "ok"),
    ("19th Oct", "2026-10-19", "ok"),
    ("2026-10-19", "2026-10-19", "ok"),
    ("book on 19 October at 11am", "2026-10-19", "ok"),
    ("5 January", "2027-01-05", "ok"),         # far enough back: next year
    ("5 October", None, "past"),               # a week ago: probably a mistake
    ("5 October 2025", None, "past"),
    ("yesterday", None, "past"),
    ("31 February", None, "invalid"),
    ("my number is 9800000000", None, "none"),
    ("I need a plumber", None, "none"),
])
def test_parse_date(text, value, status):
    r = parse_date(text, TODAY)
    assert (r.value, r.status) == (value, status)


@pytest.mark.parametrize("text,value,status", [
    ("5pm", "17:00", "ok"),
    ("5 pm", "17:00", "ok"),
    ("5:30 pm", "17:30", "ok"),
    ("11am", "11:00", "ok"),
    ("12pm", "12:00", "ok"),
    ("12am", "00:00", "ok"),
    ("17:00", "17:00", "ok"),
    ("9:15", "09:15", "ok"),
    ("noon", "12:00", "ok"),
    ("tomorrow at 5pm in Baneshwor", "17:00", "ok"),
    ("Saturday morning 10am", "10:00", "ok"),
    ("19 October at 11am", "11:00", "ok"),
    ("at 5", None, "ambiguous"),
    ("this Saturday morning", None, "vague"),
    ("good morning, I need a plumber", None, "none"),
    ("13pm", None, "invalid"),
    ("my number is 9800000000", None, "none"),
    ("19 October", None, "none"),
])
def test_parse_time(text, value, status):
    r = parse_time(text)
    assert (r.value, r.status) == (value, status)

@pytest.mark.parametrize("text,value,status", [
    ("9800000000", "9800000000", "ok"),
    ("my number is +977-9800000000", "9800000000", "ok"),
    ("98 0000 0000", "9800000000", "ok"),
    ("Ram Shrestha, 9811111111", "9811111111", "ok"),
    ("call me on 9800000000 tomorrow at 5pm", "9800000000", "ok"),
    ("9800000000 and 9811111111", "9800000000", "ok"),
    ("my number is 12345", None, "invalid"),
    ("tomorrow 2026-10-19 at 5:30pm", None, "none"),
    ("19-10-2026", None, "none"),
    ("house 12 Baneshwor", None, "none"),
    ("I need a plumber", None, "none"),
])
def test_parse_phone(text, value, status):
    r = parse_phone(text)
    assert (r.value, r.status) == (value, status)


@pytest.mark.parametrize("text,sid", [
    ("I need a plumber tomorrow at 5pm in Baneshwor", "plumbing"),
    ("I want to book plumbing", "plumbing"),
    ("AC not cooling, can someone come Friday 2pm to Kalanki? Hari 9822222222", "ac-services"),
    ("book a painter on 19 October at 11am in Thamel, Maya 9833333333", "painting"),
    ("I want to book an electrician for tomorrow", "electrical-repairs"),
    ("I want a deep cleaning", "deep-cleaning"),
    ("I want to book house cleaning", "deep-cleaning"),
    ("I need tiling done tomorrow 10am in Lalitpur, name Sunil", "tiling"),
])
def test_service_from_alias(text, sid):
    r = extract_service(text)
    assert (r.value, r.status) == (sid, "ok")


def test_two_services_are_both_returned_in_order():
    r = extract_service("I need deep cleaning and pest control")
    assert r.status == "multiple"
    assert r.candidates == ("deep-cleaning", "pest-control")
    assert r.value == "deep-cleaning"


def test_bare_massage_asks_which():
    r = extract_service("I want a massage at home")
    assert r.status == "ambiguous"
    assert set(r.candidates) == {"massage-therapy", "spa-at-home"}



def test_wall_crack_is_ambiguous():
    r = extract_service("my wall has a crack, I need it fixed")
    assert r.status == "ambiguous" and set(r.candidates) == {"drywall-repair", "masonry-repair"}


@pytest.mark.xfail(strict=False, reason="depends on embedding scores")
def test_shelf_is_ambiguous():
    r = extract_service("I need a shelf put up on my wall")
    assert r.status == "ambiguous" and set(r.candidates) == {"handyman", "carpentry"}

@pytest.mark.xfail(strict=False, reason="depends on embedding scores")
def test_car_wash_is_not_offered():
    assert extract_service("book a car wash for tomorrow").status == "none"


@pytest.mark.xfail(strict=False, reason="depends on embedding scores")
def test_burst_pipe_is_plumbing():
    r = extract_service("my water pipe burst and the kitchen is flooding right now")
    assert (r.value, r.status) == ("plumbing", "ok")


@pytest.mark.parametrize("text,value,status", [
    ("this Saturday morning", "Morning", "ok"),
    ("afternoon please", "Afternoon", "ok"),
    ("tonight", "Night", "ok"),
    ("at night", "Night", "ok"),
    ("during the day", "Day", "ok"),
    ("daytime", "Day", "ok"),
    ("evening", None, "ambiguous"),
    ("morning or afternoon", None, "ambiguous"),
    ("5pm", None, "ambiguous"),
    ("at 5", None, "ambiguous"),
    ("Saturday morning 10am", "Morning", "ok"),
    ("good morning, I need a plumber", None, "none"),
    ("I need a plumber tomorrow", None, "none"),
])
def test_parse_shift(text, value, status):
    r = parse_shift(text)
    assert (r.value, r.status) == (value, status)


@pytest.mark.parametrize("text,value", [
    ("Baneshwor", "Baneshwor"),
    ("New Baneshwor", "New Baneshwor"),
    ("I live in Jawalakhel, Lalitpur", "Jawalakhel"),
    ("boudha", "Bouddha"),
    ("Kamal Pokhari", "Kamalpokhari"),
    ("kalimati", "Kalimiti"),
    ("bhaktpur", "Bhaktapur"),
    ("Durbar Marg", "Durbar Marg"),
    ("come to Kalanki", "Kalanki"),
])
def test_extract_area_ok(text, value):
    r = extract_area(text)
    assert (r.value, r.status) == (value, "ok")


def test_extract_area_other_results():
    assert extract_area("Pokhara").status == "outside"
    assert extract_area("my kitchen tap is leaking").status == "none"
    r = extract_area("from Thamel to Kalanki")
    assert r.status == "ambiguous" and set(r.candidates) == {"Thamel", "Kalanki"}


@pytest.mark.parametrize("text,value,status", [
    ("urgent", "Urgent", "ok"),
    ("it's an emergency", "Urgent", "ok"),
    ("flooding right now", "Urgent", "ok"),
    ("normal", "Normal", "ok"),
    ("not urgent", "Normal", "ok"),
    ("no rush, whenever", "Normal", "ok"),
    ("urgent but no rush", None, "ambiguous"),
    ("tomorrow at 5pm", None, "none"),
])
def test_extract_priority(text, value, status):
    r = extract_priority(text)
    assert (r.value, r.status) == (value, status)


@pytest.mark.parametrize("text,value,status", [
    ("below 5 lakh", "Below 5 Lakh", "ok"),
    ("under 1 lakh", "Below 1 Lakh", "ok"),
    ("less than 3 lakh", "Below 5 Lakh", "ok"),
    ("above 25 lakh", "Above 25 Lakh", "ok"),
    ("more than 10 lakh", None, "ambiguous"),
    ("my budget is 50k", "Below 1 Lakh", "ok"),
    ("Rs 50,000", "Below 1 Lakh", "ok"),
    ("around 2 lakh", "Below 5 Lakh", "ok"),
    ("rs 2 lakh", "Below 5 Lakh", "ok"),
    ("1 lakh", "Below 1 Lakh", "ok"),            # exactly on a limit: that limit's range
    ("30 lakh", "Above 25 Lakh", "ok"),
    ("1 crore", "Above 25 Lakh", "ok"),
    ("2 lakh or 3 lakh", None, "ambiguous"),
    ("my number is 9800000000", None, "none"),
    ("I need a plumber", None, "none"),
])
def test_extract_budget(text, value, status):
    r = extract_budget(text)
    assert (r.value, r.status) == (value, status)


def test_budget_bare_number_needs_bare_ok():
    assert extract_budget("50000").status == "none"
    assert extract_budget("50000", bare_ok=True).value == "Below 1 Lakh"
    assert extract_budget("5", bare_ok=True).status == "ambiguous"

@pytest.mark.parametrize("text,expecting,value", [
    ("my name is Sita", None, "Sita"),
    ("my name is sita shrestha, 9800000000", None, "Sita Shrestha"),
    ("plumber in Patan, name Sunil", None, "Sunil"),
    ("I am Ram from Thamel", None, "Ram"),
    ("this is Maya", None, "Maya"),
    ("Ram Shrestha, 9811111111", None, "Ram Shrestha"),
    ("come Friday to Kalanki Hari 9822222222", None, "Hari"),
    ("Sita Rai", "name", "Sita Rai"),
    ("sita", "name", "Sita"),
    ("I am looking for a plumber", None, None),
    ("this is urgent", None, None),
    ("Baneshwor 9800000000", None, None),
    ("Call 9800000000", None, None),
    ("Jawalakhel", "name", None),
    ("yes", "name", None),
    ("Sita Rai", None, None),          # a bare name is only accepted when the bot asked for it
])
def test_parse_name(text, expecting, value):
    assert parse_name(text, expecting).value == value


def _has(ex, expected: dict):
    assert expected.items() <= ex.slots.items(), (expected, ex.slots)


def test_extract_slots_everything_in_one_message():
    ex = extract_slots("I need a plumber tomorrow morning in Baneshwor, my name is Sita, "
                       "9800000000, urgent, below 1 lakh", TODAY)
    _has(ex, {"service_id": "plumbing", "start_date": "2026-10-13", "shift": "Morning",
              "area": "Baneshwor", "name": "Sita", "phone": "9800000000",
              "priority": "Urgent", "budget": "Below 1 Lakh"})
    assert ex.issues == {}


def test_extract_slots_clock_time_goes_to_the_note():
    ex = extract_slots("Saturday morning 10am", TODAY)
    _has(ex, {"start_date": "2026-10-17", "shift": "Morning"})
    assert ex.note == "Preferred time: 10:00"


def test_extract_slots_evening_needs_a_question():
    ex = extract_slots("tomorrow evening", TODAY)
    _has(ex, {"start_date": "2026-10-13"})
    assert ex.issues.get("shift") == "ambiguous"


def test_extract_slots_outside_area():
    ex = extract_slots("I need an electrician in Pokhara tomorrow", TODAY)
    _has(ex, {"service_id": "electrical-repairs", "start_date": "2026-10-13"})
    assert ex.issues.get("area") == "outside"


def test_extract_slots_second_service_is_queued():
    ex = extract_slots("I need deep cleaning and pest control", TODAY)
    _has(ex, {"service_id": "deep-cleaning"})
    assert ex.queued == ("pest-control",)


def test_extract_slots_bare_budget_after_the_question():
    assert extract_slots("50000", TODAY, expecting="budget").slots.get("budget") == "Below 1 Lakh"
    assert "budget" not in extract_slots("50000", TODAY).slots


def test_extract_slots_invalid_phone_is_reported():
    assert extract_slots("my number is 12345", TODAY).issues.get("phone") == "invalid"


@pytest.mark.parametrize("text,ids", [
    ("I want plants for my home", {"indoor-planting", "garden-care"}),
    ("there is a crack in my ceiling", {"drywall-repair", "masonry-repair"}),
])
def test_generic_terms_ask_which(text, ids):
    r = extract_service(text)
    assert r.status == "ambiguous" and set(r.candidates) == ids


def test_named_alias_beats_generic_term():
    assert extract_service("my bathroom tiles are cracked").value == "tiling"
    assert extract_service("I need a carpenter for my shelf").value == "carpentry"


def test_name_loses_the_full_stop_after_it():
    from datetime import date
    ex = extract_slots("I am Hari. 9841000111. normal.", date(2026, 10, 12))
    assert ex.slots["name"] == "Hari"

# A budget amount must not be read as a phone number, and voice-style spaced digits are a phone.
@pytest.mark.parametrize("text,expecting,slots,issues", [
    ("It's a urgent request and the budget is $1000000.", "budget",
     {"priority": "Urgent"}, {"budget": "currency"}),      # not NPR: the bot asks again
    ("budget rs 5000.", "budget", {"budget": "Below 1 Lakh"}, {}),
    ("9 8 4 1 9 5 5 4 8 3", "phone", {"phone": "9841955483"}, {}),
    ("+977 98-4195-5483", "phone", {"phone": "9841955483"}, {}),
])
def test_money_and_spaced_phone(text, expecting, slots, issues):
    ex = extract_slots(text, TODAY, expecting)
    for k, v in slots.items():
        assert ex.slots.get(k) == v
    assert ex.issues == issues


# Budgets are in Nepali rupees only; any other currency is reported so the bot asks for NPR.
@pytest.mark.parametrize("text", ["100 dollar", "$100", "100$", "usd 2k", "under 500 usd", "50 euros",
                                  "£200", "5000 inr", "$1000000."])
def test_other_currency_asks_for_npr(text):
    assert extract_budget(text, bare_ok=True) == Parsed(None, "currency")


@pytest.mark.parametrize("text,value", [
    ("budget is 50000", "Below 1 Lakh"),
    ("rs 5000", "Below 1 Lakh"),
    ("50000 rupees", "Below 1 Lakh"),
    ("npr 300000", "Below 5 Lakh"),
    ("below 10 lakh", "Below 10 Lakh"),
])
def test_npr_budget(text, value):
    assert extract_budget(text, bare_ok=True).value == value


def test_dollar_amount_is_not_a_phone():
    assert parse_phone("my budget is 1000000 dollars").status == "none"


# The form's options: Below 1 / 5 / 10 / 25 Lakh, Above 25 Lakh. An amount on a limit goes in that limit's range.
@pytest.mark.parametrize("text,value", [
    ("99999", "Below 1 Lakh"), ("1 lakh", "Below 1 Lakh"), ("100000", "Below 1 Lakh"),
    ("100001", "Below 5 Lakh"), ("2 lakh", "Below 5 Lakh"), ("5 lakh", "Below 5 Lakh"), ("500000", "Below 5 Lakh"),
    ("5.5 lakh", "Below 10 Lakh"), ("10 lakh", "Below 10 Lakh"),
    ("15 lakh", "Below 25 Lakh"), ("25 lakh", "Below 25 Lakh"),
    ("26 lakh", "Above 25 Lakh"), ("1 crore", "Above 25 Lakh"),
    ("below 5 lakh", "Below 5 Lakh"), ("up to 25 lakh", "Below 25 Lakh"), ("above 25 lakh", "Above 25 Lakh"),
])
def test_budget_ranges_match_the_form(text, value):
    assert extract_budget(text, bare_ok=True).value == value
