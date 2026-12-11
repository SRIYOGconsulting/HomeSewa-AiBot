import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional
from app.booking.booking_schema import AREAS, BUDGETS, PRIORITIES, canonical, normalize_phone
from rapidfuzz import fuzz, process

from app.config import (
    EXTRACTOR_MARGIN as MARGIN,
    EXTRACTOR_MIN_SCORE as MIN_SCORE,
    EXTRACTOR_OOD_MIN as OOD_MIN,
    EXTRACTOR_OOS_MARGIN as OOS_MARGIN,
)
from app.core.service_matcher import SERVICES, rank_services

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

    m = re.search(rf"\bat\s+(\d{{1,2}})\b(?!\s*(?:{_MONTH_ALT}|am|pm|:|lakh|lakhs|lac|lacs|crore|k\b))", t)
    if m and 1 <= int(m[1]) <= 12:
        return Parsed(None, "ambiguous")  # "at 5": morning or evening?

    if re.search(r"\b(morning|afternoon|evening|night)\b", t):
        return Parsed(None, "vague")  # the bot asks for an exact time

    return NONE

# ---------- phone ----------
_DATE_LIKE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}\b")
_MOBILE = re.compile(r"(?<!\d)(?:\+?977[\s-]*)?9(?:[\s-]*\d){9}(?!\d)")   # "9 8 4 1 ..." (voice) too
_NUMBER = re.compile(r"\+?\d[\d\s-]{3,}\d")
_MONEY = re.compile(
    r"(?:[$€£₹]|\brs\.?|\bnrs\.?|\bnpr|\brupees|\b(?:usd|inr|eur|gbp|aud|cad)\b)\s*\d[\d,]*(?:\.\d+)?"
    r"|\d[\d,]*(?:\.\d+)?\s*(?:[$€£₹]|(?:lakhs?|lacs?|crores?|k|rs|npr|rupees|dollars?|usd|bucks|"
    r"euros?|eur|pounds?|gbp|inr|aud|cad)\b)", re.I)


def parse_phone(text: str) -> Parsed:
    """Nepali mobile numbers only. A number-like string that is not a valid mobile is 'invalid'."""
    cleaned = _DATE_LIKE.sub(" ", text)  # dates must not look like phone numbers
    cleaned = _MONEY.sub(" ", cleaned)   # nor amounts of money ("$1000000", "Rs 5000", "5 lakh")
    m = _MOBILE.search(cleaned)
    if m:
        return Parsed(normalize_phone(m.group()), "ok")
    if _NUMBER.search(cleaned):
        return Parsed(None, "invalid")
    return NONE


# ---------- service ----------
GENERIC_ALIASES = {"massage": ("massage-therapy", "spa-at-home")}
GENERIC_TERMS = [   # words that fit more than one service: always ask which one
    (r"\b(shelf|shelves)\b", ("handyman", "carpentry")),
    (r"\bcracks?\b", ("drywall-repair", "masonry-repair")),
    (r"\bplants?\b", ("indoor-planting", "garden-care")),
]  # a bare word that fits two services


@dataclass(frozen=True)
class ServiceResult:
    value: Optional[str]       # service id, or the first one mentioned when status is 'multiple'
    status: str                # ok | none | ambiguous | multiple
    candidates: tuple = ()


def extract_service(text: str) -> ServiceResult:
    ranked, oos = rank_services(text)

    named = sorted((r for r in ranked if r["alias"]), key=lambda r: r["pos"])
    if len(named) >= 2:                       # the customer named several services
        ids = tuple(r["service"]["id"] for r in named)
        return ServiceResult(ids[0], "multiple", ids)
    if len(named) == 1:
        r = named[0]
        if r["alias"] in GENERIC_ALIASES:
            return ServiceResult(None, "ambiguous", GENERIC_ALIASES[r["alias"]])
        sid = r["service"]["id"]
        return ServiceResult(sid, "ok", (sid,))

    for pattern, ids in GENERIC_TERMS:          
        if re.search(pattern, text.lower()):    
            return ServiceResult(None, "ambiguous", ids) 

    top, second = ranked[0], ranked[1]        # no alias: decide by meaning
    if top["score"] < MIN_SCORE or (oos >= OOD_MIN and oos > top["score"] - OOS_MARGIN):
        return ServiceResult(None, "none")
    if top["score"] - second["score"] < MARGIN:
        return ServiceResult(None, "ambiguous", (top["service"]["id"], second["service"]["id"]))
    sid = top["service"]["id"]
    return ServiceResult(sid, "ok", (sid,))

# ---------- shift (the form's "Preferred Time") ----------
_SHIFT_WORDS = [
    (r"\b(daytime|day\s*time|day\s*shift|during the day)\b", "Day"),
    (r"\bmorning\b", "Morning"),
    (r"\bafternoon\b", "Afternoon"),
    (r"\b(tonight|night)\b", "Night"),
]


def parse_shift(text: str) -> Parsed:
    """Maps words to the form's shifts. 'evening' fits two shifts, and a clock time can't be
    mapped until HomeSewa says what hours each shift covers: both are 'ambiguous' (the bot asks)."""
    t = re.sub(r"\bgood\s+(morning|afternoon|evening|night)\b", " ", text.lower())
    if re.search(r"\bevening\b", t):
        return Parsed(None, "ambiguous")
    found = {shift for pat, shift in _SHIFT_WORDS if re.search(pat, t)}
    if len(found) == 1:
        return Parsed(found.pop(), "ok")
    if len(found) > 1 or parse_time(t).status in ("ok", "ambiguous"):
        return Parsed(None, "ambiguous")
    return NONE


# ---------- area ----------
_AREA_ALIASES = {
    "boudha": "Bouddha", "boudhanath": "Bouddha", "bouddhanath": "Bouddha",
    "kamal pokhari": "Kamalpokhari", "kalimati": "Kalimiti", "chabhil": "Chabahil",
    "gyaneshwar": "Gyaneshwor", "baneshwar": "Baneshwor", "new baneshwar": "New Baneshwor",
    "koteshwar": "Koteshwor", "maharajganj": "Maharajgunj", "kupondole": "Kupandole",
    "tripureshwar": "Tripureshwor", "basundara": "Basundhara", "newroad": "New Road",
}
_OUTSIDE = {"pokhara", "biratnagar", "butwal", "bharatpur", "chitwan", "dharan",
            "birgunj", "janakpur", "nepalgunj", "hetauda", "dhangadhi"}
_AREA_NAMES = {a.lower(): a for a in AREAS} | _AREA_ALIASES   # lowercase spelling -> the form's option
_AREA_KEYS = sorted(_AREA_NAMES, key=len, reverse=True)        # "new baneshwor" is tried before "baneshwor"
_FUZZY = {k: v for k, v in _AREA_NAMES.items() if " " not in k and len(k) >= 6}


@dataclass(frozen=True)
class AreaResult:
    value: Optional[str]
    status: str                # ok | none | ambiguous | outside
    candidates: tuple = ()


def extract_area(text: str) -> AreaResult:
    cur = " " + re.sub(r"[^a-z]+", " ", text.lower()) + " "
    found = []
    for key in _AREA_KEYS:
        if f" {key} " in cur:
            found.append(_AREA_NAMES[key])
            cur = cur.replace(f" {key} ", "  ")     # so "baneshwor" isn't found again inside "new baneshwor"
    for word in set(cur.split()):                   # spelling mistakes in single-word areas
        if len(word) >= 6:
            m = process.extractOne(word, list(_FUZZY), scorer=fuzz.ratio, score_cutoff=86)
            if m:
                found.append(_FUZZY[m[0]])
    found = list(dict.fromkeys(found))
    if len(found) == 1:
        return AreaResult(found[0], "ok", (found[0],))
    if len(found) > 1:
        return AreaResult(None, "ambiguous", tuple(found))
    if _OUTSIDE & set(cur.split()):
        return AreaResult(None, "outside")
    return AreaResult(None, "none")


# ---------- priority ----------
_NORMAL = re.compile(r"\b(normal|not urgent|no rush|not in a hurry|no hurry|whenever)\b")
_URGENT = re.compile(r"\b(urgent|urgently|asap|emergency|immediately|right now|as soon as possible)\b")


def extract_priority(text: str) -> Parsed:
    t = text.lower()
    normal = _NORMAL.search(t)
    urgent = _URGENT.search(_NORMAL.sub(" ", t))    # "not urgent" must not count as urgent
    if normal and urgent:
        return Parsed(None, "ambiguous")
    if urgent:
        return Parsed(canonical("Urgent", PRIORITIES) or "Urgent", "ok")
    if normal:
        return Parsed(canonical("Normal", PRIORITIES) or "Normal", "ok")
    return NONE


# ---------- budget (the buckets come from the form's Budget options) ----------
_BELOW, _ABOVE = [], None
for _opt in BUDGETS:
    _m = re.fullmatch(r"(below|above)\s+(\d+(?:\.\d+)?)\s+lakh", _opt.lower())
    if _m and _m[1] == "below":
        _BELOW.append((float(_m[2]) * 100_000, _opt))
    elif _m:
        _ABOVE = (float(_m[2]) * 100_000, _opt)
_BELOW.sort()

_UNITS = r"(lakh|lakhs|lac|lacs|crore|crores)"
_UNIT_VALUE = {"lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "crore": 1e7, "crores": 1e7}
_LIMIT = re.compile(
    rf"\b(below|under|less than|up to|upto|within|above|over|more than)\s+(?:rs\.?\s*|npr\s*)?(\d+(?:\.\d+)?)\s*{_UNITS}\b")
_AMOUNT_UNIT = re.compile(rf"(\d+(?:\.\d+)?)\s*{_UNITS}\b")
_AMOUNT_K = re.compile(r"\b(\d+(?:\.\d+)?)\s*k\b")
_AMOUNT_RS = re.compile(
    r"(?:\brs\.?|\bnpr|\bnrs\.?|\brupees)\s*(\d+(?:\.\d+)?)(?!\.?\d)(?!\s*(?:lakh|lakhs|lac|lacs|crore|crores|k)\b)"
    r"|\b(\d+(?:\.\d+)?)\s*(?:rs|npr|rupees)\b")
_FOREIGN = re.compile(                              # budgets are in NPR only: anything else, the bot asks again
    r"[$€£¥₹]|\b(?:dollars?|usd|us\s*d|bucks|euros?|eur|pounds?|gbp|sterling|inr|indian\s+rupees?|"
    r"yen|yuan|rmb|aud|cad|dirhams?|aed|riyals?|sar|ringgit|myr)\b")
_BARE = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)(?!\.?\d)")   # a full stop after the number is fine


def _bucket(amount: float, strict: bool) -> Optional[str]:
    """Smallest 'Below X' option that fits. strict: the amount itself must be under X."""
    for limit, opt in _BELOW:
        if (amount < limit) if strict else (amount <= limit):
            return opt
    return _ABOVE[1] if _ABOVE else None


def _with_limit(word: Optional[str], amount: float) -> Parsed:
    """An amount in rupees, with the word before it ('below', 'above' or none)."""
    if word in ("below", "under", "less than", "up to", "upto", "within"):
        opt = _bucket(amount, strict=False)
    elif word:                                      # "above 25 lakh"
        opt = _ABOVE[1] if _ABOVE and amount >= _ABOVE[0] else None
    else:
        opt = _bucket(amount, strict=True)
    return Parsed(opt, "ok") if opt else Parsed(None, "ambiguous")


def extract_budget(text: str, bare_ok: bool = False) -> Parsed:
    """Maps what the customer says to one of the form's Budget options (Nepali rupees only).
    Another currency ("$100", "50 euros") is not converted: status 'currency', so the bot asks for NPR.
    bare_ok: the bot just asked for the budget, so a plain number such as 50000 counts."""
    if not _BELOW and not _ABOVE:
        return NONE
    t = _MOBILE.sub(" ", _DATE_LIKE.sub(" ", text.lower())).replace(",", "")
    if _FOREIGN.search(t):
        return Parsed(None, "currency")
    m = _LIMIT.search(t)
    if m:
        return _with_limit(m[1], float(m[2]) * _UNIT_VALUE[m[3]])
    amounts = [float(a) * _UNIT_VALUE[u] for a, u in _AMOUNT_UNIT.findall(t)]
    amounts += [float(a) * 1000 for a in _AMOUNT_K.findall(t)]
    amounts += [float(a or b) for a, b in _AMOUNT_RS.findall(t)]
    if not amounts and bare_ok:
        amounts = [float(a) for a in _BARE.findall(t)]
        if amounts and max(amounts) < 1000:
            return Parsed(None, "ambiguous")        # "5": rupees? lakh?
    if len(set(amounts)) == 1:
        opt = _bucket(amounts[0], strict=True)
        return Parsed(opt, "ok") if opt else NONE
    return Parsed(None, "ambiguous") if amounts else NONE

# ---------- name ----------
_NAME_INTRO = re.compile(
    r"\b(?:my name is|my name's|name is|name\s*:|name\s+(?:to|as)|name|this is|call me|i am|i'm)\s+"
    r"([a-z][a-z.'-]*(?:\s+[a-z][a-z.'-]*){0,3})", re.I)
_CAP_BEFORE_PHONE = re.compile(r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})\s*,?\s*(?=\+?\d{2})")
_LOWER_BEFORE_PHONE = re.compile(r"(?:^|[\s,;.])([a-z]{3,15})\s*,?\s*(?=\+?(?:977[\s-]*)?9\d)", re.I)
_AREA_WORDS = {w for a in AREAS for w in a.lower().split()}
_SERVICE_WORDS = {w for sv in SERVICES for t in [sv["name"], *sv["aliases"]] for w in re.findall(r"[a-z]+", t.lower())}
_NAME_STOP = (
    set(_MONTH_ALT.split("|")) | set(_WEEKDAYS) | _AREA_WORDS | {
        "and", "or", "but", "from", "in", "at", "on", "for", "to", "my", "the", "a", "an", "i", "we",
        "phone", "number", "mobile", "contact", "call", "need", "want", "looking", "calling", "trying",
        "book", "booking", "tomorrow", "today", "tonight", "urgent", "normal", "please", "here", "is",
        "am", "not", "so", "very", "sorry", "interested", "planning", "wondering", "just", "also",
        "currently", "living", "staying", "based", "moving", "available", "ready", "ok", "okay", "fine",
        "new", "should", "use", "would", "like", "can", "could", "will", "with", "by", "as", "of", "it",
        "that", "this", "there", "then", "if", "when", "what", "how", "thanks", "thank", "hi", "hello",
        "hey", "yes", "no", "sure", "cancel", "morning", "afternoon", "evening", "night", "day",
        "budget", "below", "above", "lakh",
    }
)


_NOT_A_NAME = {"around", "about", "approx", "approximately", "rupees", "npr", "rs", "plumber", "electrician", "painter",
               "carpenter", "cleaner", "gardener", "mason", "technician", "gmail", "email", "whatsapp", "viber",
               "mobile", "cell", "telephone", "tel", "contact", "reach", "dial", "text", "me", "us", "at", "number"}


def _name_from(tokens) -> list[str]:
    out = []
    for tok in tokens:
        w = tok.lower().strip(".'-")
        if len(w) < 2 or w in _NAME_STOP:
            break
        out.append(tok)
    return out


def _clean_name(words) -> str:
    """Joins the words and drops punctuation left on the end ('Prakash.' -> 'Prakash')."""
    return " ".join(words).strip(" .'-").title()


def parse_name(text: str, expecting: Optional[str] = None) -> Parsed:
    """Only confident results: an introduction ('my name is ...'), capitalised words right before a
    phone number, or, when the bot just asked for it, a short reply that is only a name."""
    m = _NAME_INTRO.search(text)
    if m:
        words = _name_from(m[1].split())
        if words:
            return Parsed(_clean_name(words), "ok")

    for m in _CAP_BEFORE_PHONE.finditer(text):
        words = []
        for tok in reversed(m[1].split()):     # keep the part that is not an area, month or day
            if tok.lower() in _NAME_STOP:
                break
            words.insert(0, tok)
        if words:
            return Parsed(_clean_name(words), "ok")

    for m in _LOWER_BEFORE_PHONE.finditer(text):      # "ram 9856789012": a plain word right before the number
        w = m[1].lower()
        if w not in _NAME_STOP and w not in _SERVICE_WORDS and w not in _NOT_A_NAME:
            return Parsed(_clean_name([m[1]]), "ok")

    if expecting in ("name", "phone"):
        rest = _NUMBER.sub(" ", _MOBILE.sub(" ", text))
        tokens = re.findall(r"[A-Za-z][A-Za-z.'-]*", rest)
        if 1 <= len(tokens) <= 4 and len(_name_from(tokens)) == len(tokens):
            return Parsed(_clean_name(tokens), "ok")
    return NONE


# ---------- everything together ----------
@dataclass
class Extraction:
    slots: dict = field(default_factory=dict)       # booking field -> value (only confident results)
    issues: dict = field(default_factory=dict)      # booking field -> ambiguous | invalid | past | outside
    candidates: dict = field(default_factory=dict)  # booking field -> options to offer the customer
    queued: tuple = ()                              # services mentioned after the first one
    note: Optional[str] = None                      # exact time etc. for the form's Message box


_SLANG = {
    "tmrw": "tomorrow", "tmr": "tomorrow", "tmrrw": "tomorrow", "tmorrow": "tomorrow", "2morrow": "tomorrow",
    "tomorow": "tomorrow", "tommorow": "tomorrow", "tommorrow": "tomorrow", "tomorro": "tomorrow",
    "mrng": "morning", "morng": "morning", "mornin": "morning", "aftrnoon": "afternoon", "afternon": "afternoon",
    "nite": "night",
}
_SLANG_RE = re.compile(r"\b(" + "|".join(map(re.escape, _SLANG)) + r")\b", re.I)


def _expand_slang(text: str) -> str:
    return _SLANG_RE.sub(lambda m: _SLANG[m[1].lower()], text)


def _fix_for_service(text: str) -> str:
    """Corrects spelling mistakes before the service is looked up (names are left as typed)."""
    try:
        from app.utils.typo_fix import fix_typos
    except ImportError:
        return text
    return fix_typos(text)


_DAY_ONLY = re.compile(r"^\W*(?:the )?day(?: ?time)?\W*$", re.I)


def extract_slots(text: str, today: date, expecting: Optional[str] = None) -> Extraction:
    """Reads one customer message. 'expecting' is the field the bot just asked for, if any.
    It only reports what it found; the booking flow decides what to ask next."""
    ex = Extraction()
    text = _expand_slang(text)

    s = extract_service(_fix_for_service(text))
    if s.status in ("ok", "multiple"):
        ex.slots["service_id"] = s.value
        if s.status == "multiple":
            ex.queued = s.candidates[1:]
    elif s.status == "ambiguous":
        ex.issues["service_id"] = "ambiguous"
        ex.candidates["service_id"] = s.candidates

    def take(name, result):
        if result.status == "ok":
            ex.slots[name] = result.value
        elif result.status != "none":
            ex.issues[name] = result.status
            cands = getattr(result, "candidates", ())
            if cands:
                ex.candidates[name] = cands

    take("start_date", parse_date(text, today))
    if expecting == "shift" and _DAY_ONLY.match(text):      # a bare "day" is the Day shift when the bot just asked
        ex.slots["shift"] = "Day"
    else:
        take("shift", parse_shift(text))
    take("area", extract_area(text))
    take("phone", parse_phone(text))
    take("name", parse_name(text, expecting))
    take("priority", extract_priority(text))
    take("budget", extract_budget(text, bare_ok=(expecting == "budget")))

    t = parse_time(text)
    if t.ok:
        ex.note = f"Preferred time: {t.value}"   # the form has shifts, not clock times
    return ex