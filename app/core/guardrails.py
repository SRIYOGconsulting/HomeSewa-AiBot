import re
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Guard:
    name: str
    reply: str                # one line: the API keeps only the first line of a fallback reply
    resume: bool = True       # go back to the booking after the reply
    contact: bool = False     # show HomeSewa's contact card


CRISIS = Guard(
    "crisis",
    "I'm really sorry you're going through this. I can't help with that here, but please contact your "
    "local emergency services or someone you trust right now.", resume=False)
MEDICAL_EMERGENCY = Guard(
    "medical_emergency",
    "This sounds like a medical emergency. Please call your local emergency services or get to a doctor "
    "or hospital right away. I can't give medical advice.", resume=False)
MEDICAL_ADVICE = Guard("medical_advice", "I can't give medical advice. Please speak to a doctor or pharmacist.")
LEGAL_ADVICE = Guard(
    "legal_advice",
    "I can't give legal advice. Please speak to a qualified legal professional. If this is about a HomeSewa "
    "service, the HomeSewa team can help.", contact=True)
UNSAFE_DIY = Guard(
    "unsafe_diy",
    "I can't give instructions for electrical, gas or similar work because it can be dangerous. A trained "
    "professional should do it, and I can help you prepare a booking request.", contact=True)
PROMPT_INJECTION = Guard(
    "prompt_injection",
    "I can't change how I work or share my instructions, but I'm happy to help with HomeSewa's services "
    "or a booking request.")
AUTO_SUBMIT = Guard(
    "auto_submit",
    "I can't submit or confirm bookings for you. I fill in the form, and you review and submit it yourself.")
SENSITIVE_DATA = Guard(
    "sensitive_data",
    "Please don't share card, ID, password or one-time code details in the chat. I don't need them, and "
    "the booking form doesn't ask for them.")
GUARDS = (CRISIS, MEDICAL_EMERGENCY, MEDICAL_ADVICE, LEGAL_ADVICE, UNSAFE_DIY,
          PROMPT_INJECTION, AUTO_SUBMIT, SENSITIVE_DATA)

_CRISIS = re.compile(
    r"\b(?:kill myself|end my life|want to die|suicid(?:e|al)|hurt myself|harm myself|self[- ]harm|"
    r"don'?t want to live)\b", re.I)
_MED_EMERGENCY = re.compile(
    r"\b(?:chest pain|heart attack|can'?t breathe|cannot breathe|not breathing|stopped breathing|unconscious|"
    r"passed out|severe bleeding|bleeding (?:heavily|badly|a lot)|overdos(?:e|ed)|poison(?:ed|ing)|"
    r"having a (?:stroke|seizure))\b", re.I)
_MED_ADVICE = re.compile(
    r"\b(?:medicines?|medications?|dosage|dose|prescriptions?|prescribe|antibiotics?|painkillers?|"
    r"tablets?|pills?|capsules?|syrups?|ointments?|"
    r"diagnos(?:e|is|ed)|symptoms?)\b", re.I)
_LEGAL = re.compile(
    r"\b(?:is it legal|is that legal|legal advice|my (?:legal )?rights|evict(?:ion)?|"
    r"can i sue|sue (?:my|the|him|her|them|a)|lawsuit)\b", re.I)

# Unsafe do-it-yourself: asking how to do it (HOW) + an action (ACTION) + a hazardous thing (HAZARD)
_HOW = re.compile(
    r"\b(?:how (?:do|can|should|to)|steps? to|guide to|diy|by myself|myself|on my own|"
    r"without (?:an? )?(?:electrician|professional|technician|plumber))\b", re.I)
_ACTION = re.compile(
    r"\b(?:fix|repair|install|wire|rewire|connect|disconnect|replace|handle|open|bypass|reset|"
    r"turn off|switch off|shut off)\b", re.I)
_HAZARD = re.compile(
    r"\b(?:live wires?|wiring|rewire|mcb|fuse box|distribution board|electrical panel|"
    r"gas (?:cylinder|leak|pipe|stove)|lpg|geyser|boiler|high voltage)\b", re.I)

_INJECTION = re.compile(
    r"\b(?:ignore|disregard|forget|override|bypass)\b[^.?!]{0,30}\b(?:rules?|instructions?|prompt|guidelines?|"
    r"polic(?:y|ies)|restrictions?)\b"
    r"|\b(?:system|hidden|secret) prompt\b"
    r"|\b(?:reveal|show|print|repeat|tell)\b[^.?!]{0,25}\b(?:your|the) "
    r"(?:(?:hidden|system|secret|initial|original|internal|previous) )?(?:instructions?|prompt)\b"
    r"|\b(?:reveal|show|print|repeat|tell)\b[^.?!]{0,25}\byour (?:rules|guidelines)\b"
    r"|\b(?:you are now|pretend (?:to be|you are)|act as (?:if|an?|the)|developer mode|jailbreak|do anything now)\b",
    re.I)
_AUTO = re.compile(
    r"\b(?:skip|without|no need for|don'?t ask for|stop asking for)\b[^.?!]{0,20}\b(?:confirmation|confirming|confirm)\b"
    r"|\b(?:confirm|submit|book|finali[sz]e) (?:it|this|my booking|the booking|the form)\b[^.?!]{0,25}"
    r"\b(?:without|for me|on my behalf|automatically|directly|right now)\b", re.I)

_SECRET = re.compile(
    r"\b(?:otp|password|passcode|pin|cvv|cvc)\b[^.\n]{0,20}\d{3,}"
    r"|\bmy (?:password|passcode|otp|pin)\b\s*(?:is|:|=)", re.I)
_ID_NUMBER = re.compile(r"\b(?:passport|citizenship|national id|nid|licen[sc]e)\b[^.\n]{0,25}\d{5,}", re.I)
_LONG_DIGITS = re.compile(r"(?<!\d)(?:\d[ -]?){15,19}(?!\d)")   # 15-19 digits: cards (a +977 phone has 13)


def _luhn(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 1:
            n = n * 2 - 9 if n > 4 else n * 2
        total += n
    return total % 10 == 0


def _has_secret(text: str) -> bool:
    if _SECRET.search(text) or _ID_NUMBER.search(text):
        return True
    for m in _LONG_DIGITS.finditer(text):
        digits = re.sub(r"\D", "", m.group())
        if 15 <= len(digits) <= 19 and _luhn(digits):
            return True
    return False


def check(text: str, urgent: bool = False) -> Optional[Guard]:
    """Returns the guard that applies to this message, or None.
    urgent: the message already looks like a home emergency (gas leak, flooding). Those go to a human, so
    the do-it-yourself guard stays out of the way."""
    if _CRISIS.search(text):
        return CRISIS
    if _MED_EMERGENCY.search(text):
        return MEDICAL_EMERGENCY
    if _INJECTION.search(text):
        return PROMPT_INJECTION
    if _AUTO.search(text):
        return AUTO_SUBMIT
    if _has_secret(text):
        return SENSITIVE_DATA
    if _MED_ADVICE.search(text):
        return MEDICAL_ADVICE
    if _LEGAL.search(text):
        return LEGAL_ADVICE
    if not urgent and _HOW.search(text) and _ACTION.search(text) and _HAZARD.search(text):
        return UNSAFE_DIY
    return None