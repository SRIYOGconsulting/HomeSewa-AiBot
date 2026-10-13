import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional


@dataclass(frozen=True)
class Parsed:
    """Result of one extractor. status: ok | none | past | invalid | ambiguous | vague."""
    value: Optional[str]
    status: str

    @property
    def ok(self) -> bool:
        return self.status == "ok"


NONE = Parsed(None, "none")

_MONTH_ALT = ("january|february|march|april|may|june|july|august|september|october|november|december|"
              "jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec")
_MONTH_NUM = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
_WEEKDAYS = {d: i for i, d in enumerate(
    ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"])}

_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DAY_MONTH = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:of\s+)?({_MONTH_ALT})\b(?:\s*,?\s*(\d{{4}})(?!\d))?")
_MONTH_DAY = re.compile(
    rf"\b({_MONTH_ALT})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?!\s*(?:am|pm|:))(?:\s*,?\s*(\d{{4}})(?!\d))?")


def _ok(d: date) -> Parsed:
    return Parsed(d.isoformat(), "ok")


def _explicit(day: int, month: int, year: Optional[int], today: date) -> Parsed:
    """Year given: past dates are rejected.
    Year omitted: a date up to 30 days back is treated as a mistake (past),
    anything older is taken to mean next year (for example '5 January' said in December)."""
    try:
        if year is not None:
            d = date(year, month, day)
            return _ok(d) if d >= today else Parsed(None, "past")
        d = date(today.year, month, day)
        delta = (today - d).days
        if 0 < delta <= 30:
            return Parsed(None, "past")
        if delta > 30:
            d = date(today.year + 1, month, day)
        return _ok(d)
    except ValueError:
        return Parsed(None, "invalid")


def parse_date(text: str, today: date) -> Parsed:
    """today is passed in (not read from the clock) so results are repeatable in tests."""
    t = text.lower()

    m = _ISO.search(t)
    if m:
        return _explicit(int(m[3]), int(m[2]), int(m[1]), today)

    m = _DAY_MONTH.search(t)
    if m:
        return _explicit(int(m[1]), _MONTH_NUM[m[2][:3]], int(m[3]) if m[3] else None, today)

    m = _MONTH_DAY.search(t)
    if m:
        return _explicit(int(m[2]), _MONTH_NUM[m[1][:3]], int(m[3]) if m[3] else None, today)

    if re.search(r"\bday after tomorrow\b", t):
        return _ok(today + timedelta(days=2))
    if re.search(r"\b(tomorrow|tmrw|tmr)\b", t):
        return _ok(today + timedelta(days=1))
    if re.search(r"\byesterday\b", t):
        return Parsed(None, "past")
    if re.search(r"\b(today|tonight)\b", t):
        return _ok(today)

    m = re.search(rf"\b(next\s+)?({'|'.join(_WEEKDAYS)})\b", t)
    if m:
        if m[1]:  # "next friday" can mean this week's or the following week's: ask
            return Parsed(None, "ambiguous")
        days = (_WEEKDAYS[m[2]] - today.weekday()) % 7 or 7  # next one after today
        return _ok(today + timedelta(days=days))

    return NONE


def parse_time(text: str) -> Parsed:
    t = re.sub(r"\bgood\s+(morning|afternoon|evening|night)\b", " ", text.lower())

    m = re.search(r"\b(\d{1,2})(?::([0-5]\d))?\s*([ap])\.?m\b", t)
    if m:
        hour, minute = int(m[1]), int(m[2] or 0)
        if not 1 <= hour <= 12:
            return Parsed(None, "invalid")
        if m[3] == "a":
            hour = 0 if hour == 12 else hour
        else:
            hour = 12 if hour == 12 else hour + 12
        return Parsed(f"{hour:02d}:{minute:02d}", "ok")

    m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", t)
    if m:
        return Parsed(f"{int(m[1]):02d}:{m[2]}", "ok")

    if re.search(r"\bnoon\b", t):
        return Parsed("12:00", "ok")

    m = re.search(rf"\bat\s+(\d{{1,2}})\b(?!\s*(?:{_MONTH_ALT}|am|pm|:))", t)
    if m and 1 <= int(m[1]) <= 12:
        return Parsed(None, "ambiguous")  # "at 5": morning or evening?

    if re.search(r"\b(morning|afternoon|evening|night)\b", t):
        return Parsed(None, "vague")  # the bot asks for an exact time

    return NONE