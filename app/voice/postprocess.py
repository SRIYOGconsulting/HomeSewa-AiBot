"""Small, careful corrections to what the speech model wrote, using HomeSewa's own words.

Only three things are changed, and each one is conservative:
1. Phrases the model often mishears ("paste control" -> "pest control").
2. A place name that follows in / at / near / to ... and looks like one of HomeSewa's areas.
3. A phone number said or written in pieces ("98 01 234 567") becomes one number.
Anything else is left exactly as the model wrote it, because the customer sees this text and can edit it.
"""
import re

from rapidfuzz import fuzz, process

from app.voice.vocabulary import AREA_WORDS

PLACE_MATCH = 82            # how close (0 to 100) a word must be to an area name to be replaced
WEEKDAY_MATCH = 85
_PLACE_WORDS = r"(?:in|at|near|to|from|around)"
_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

# Real English words that the model writes for an area name. Used only right after in / at / near / to.
PLACE_CONFUSIONS = {"pattern": "Patan", "tamil": "Thamel", "banesur": "Baneshwor", "bani sur": "Baneshwor",
                    "bannissor": "Baneshwor", "bannisur": "Baneshwor"}

PHRASE_FIXES = [                                   # (pattern, replacement), applied anywhere in the text
    (re.compile(r"\b(?:or|our) (?:paste|past) control\b", re.I), "a pest control"),
    (re.compile(r"\b(?:paste|past) control\b", re.I), "pest control"),
    (re.compile(r"\bgeezers?\b", re.I), "geyser"),
    (re.compile(r"\bear conditioner\b", re.I), "air conditioner"),
]

_DIGIT_WORDS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
                "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"}
_SPOKEN_DIGITS = re.compile(r"\b(?:(?:zero|one|two|three|four|five|six|seven|eight|nine)[\s,-]+){3,}"
                            r"(?:zero|one|two|three|four|five|six|seven|eight|nine)\b", re.I)
_DIGIT_GROUPS = re.compile(r"\b\d{1,4}(?:[\s,-]+\d{1,4}){1,5}\b")
_PLACE = re.compile(rf"\b({_PLACE_WORDS})\s+([A-Za-z]+(?:\s+[A-Za-z]+)?)\b", re.I)


def _canonical_area(candidate: str, areas) -> str:
    """The area this word is meant to be, or '' if it is not clearly one."""
    flat = candidate.lower().replace(" ", "")
    lowered = {a.lower(): a for a in areas}
    if flat in lowered:
        return lowered[flat]
    if candidate.lower() in PLACE_CONFUSIONS:
        return PLACE_CONFUSIONS[candidate.lower()]
    best = process.extractOne(flat, list(lowered), scorer=fuzz.ratio, score_cutoff=PLACE_MATCH)
    return lowered[best[0]] if best else ""


def _fix_places(text: str, areas) -> str:
    def replace(m):
        words = m.group(2).split()
        if words[0].lower() in {a.lower() for a in areas}:
            return m.group(0)                      # already a correct area name: leave it (and the next word) alone
        for size in (2, 1):                        # try two words first: "chaba hill", then one: "pattan"
            if len(words) >= size:
                found = _canonical_area(" ".join(words[:size]), areas)
                if found:
                    return " ".join([m.group(1), found] + words[size:])
        return m.group(0)
    return _PLACE.sub(replace, text)


def _fix_weekdays(text: str) -> str:
    def replace(m):
        word = m.group(0)
        if word.lower() in _WEEKDAYS or len(word) < 6:
            return word
        best = process.extractOne(word.lower(), _WEEKDAYS, scorer=fuzz.ratio, score_cutoff=WEEKDAY_MATCH)
        return best[0].capitalize() if best else word
    return re.sub(r"[A-Za-z]+", replace, text)


def _fix_numbers(text: str) -> str:
    def spoken(m):
        return "".join(_DIGIT_WORDS[w.lower()] for w in re.findall(r"[A-Za-z]+", m.group(0)))

    def groups(m):
        joined = re.sub(r"\D", "", m.group(0))
        return joined if 7 <= len(joined) <= 13 else m.group(0)    # a phone number, not "1 2 3"

    return _DIGIT_GROUPS.sub(groups, _SPOKEN_DIGITS.sub(spoken, text))


def clean(text: str, areas=AREA_WORDS) -> str:
    text = " ".join(text.split())
    for pattern, replacement in PHRASE_FIXES:
        text = pattern.sub(replacement, text)
    return _fix_numbers(_fix_weekdays(_fix_places(text, areas)))
