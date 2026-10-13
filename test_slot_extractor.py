from datetime import date

import pytest

from slot_extractor import parse_date, parse_time

TODAY = date(2026, 10, 12)  # Monday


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