import re
from datetime import date, datetime, timedelta, timezone
from typing import Callable
from pydantic import ValidationError
from app.booking.booking_schema import BUDGETS, PRIORITIES, REQUIRED, SHIFTS, BookingDraft
from app.core.service_matcher import SERVICES
from app.booking.extractor import extract_slots
from app.core.guardrails import check as guardrail_check

NEPAL_TZ = timezone(timedelta(hours=5, minutes=45))   # Nepal has no daylight saving
SERVICE_NAME = {s["id"]: s["name"] for s in SERVICES}
ACTIVE = ("collecting", "confirming")
FINISHED = ("ready", "cancelled", "escalated")
STRONG = ("start_date", "shift", "area", "phone", "name", "priority", "budget")
GROUPS = [("service_id",), ("start_date", "shift"), ("area",), ("name", "phone"), ("priority", "budget")]


def nepal_today() -> date:
    return datetime.now(NEPAL_TZ).date()


def _or(options) -> str:
    options = list(options)
    return options[0] if len(options) == 1 else ", ".join(options[:-1]) + " or " + options[-1]


# ---------- what the bot says ----------
INTRO = "Sure, I'll help you prepare a booking request. You'll review and submit the form yourself.\n\n"

READY = ("Done. I've filled in the booking form with these details. Please review it and press Submit yourself: "
         "nothing is booked until you do. HomeSewa will then match a professional based on your service "
         "requirements. You can also add photos in the form.")

URGENT_TEXT = ("This sounds urgent. Please call the HomeSewa team right away using the contact details below. "
               "If anyone is in danger, contact your local emergency services first.")

AI_ANSWER = ("I'm HomeSewa's AI assistant, not a person. I can answer questions about HomeSewa's services and "
             "help you prepare a booking request. If you'd like to speak to a team member, just say so.")

QUESTIONS = {
    ("service_id",): "Which service would you like to book? For example Plumbing, Electrical Repairs or Deep Cleaning.",
    ("start_date", "shift"): f"On which date would you like the service to start, and which shift suits you: {_or(SHIFTS)}?",
    ("start_date",): "On which date would you like the service to start?",
    ("shift",): f"Which shift suits you: {_or(SHIFTS)}?",
    ("area",): "Which area of Kathmandu is it in? For example Baneshwor, Thamel or Kalanki.",
    ("name", "phone"): "What name should I put on the request, and what is your phone number?",
    ("name",): "What name should I put on the request?",
    ("phone",): "What is your phone number?",
    ("priority", "budget"): f"Is this request {_or(PRIORITIES)}, and which budget range fits: {_or(BUDGETS)}?",
    ("priority",): f"Is this request {_or(PRIORITIES)}?",
    ("budget",): f"Which budget range fits: {_or(BUDGETS)}?",
}

# ---------- reading the message ----------
_RISK = re.compile(
    r"\b(flood(?:ing|ed)?|burst|gas leak|smells? (?:of|like) gas|on fire|fire|smoke|sparks?|sparking|"
    r"electric shock|electrocuted|shocked|exposed wires?|burning smell|"
    r"ceiling (?:is )?(?:falling|collapsing|collapsed))\b", re.I)

_AI_Q = re.compile(
    r"\b(?:are|r)\s+(?:you|u)\s+(?:a\s+|an\s+)?(?:real\s+)?(?:human|person|robot|bot|ai|machine)\b"
    r"|\bis this (?:a )?(?:bot|robot|ai|human|real person)\b", re.I)

_W = (r"(?:yes|yeah|yep|yup|ok|okay|sure|confirm|confirmed|correct|right|haan|hajur|please|go ahead|do it|"
      r"looks good|that'?s (?:right|correct)|fill (?:it )?in|thanks|thank you)")

_YES = re.compile(
    rf"^(?=.*\b(?:yes|yeah|yep|yup|ok|okay|sure|confirm|confirmed|correct|right|haan|hajur|go ahead|looks good)\b)"
    rf"\s*{_W}(?:[\s,.!]+{_W})*[\s.!]*$", re.I)

_NO = re.compile(r"^\s*(?:no|nope|nah|wrong|incorrect|not (?:right|correct))\b", re.I)

_CANCEL = re.compile(
    r"\b(?:cancel|never\s?mind|forget it|stop|don'?t book|do not book|start over|"
    r"(?:don'?t|do not|no longer|not)\s+(?:want|wish|need|like|going)\s+(?:to\s+)?(?:book|continue|proceed|go ahead)|"
    r"changed my mind|maybe later|some other time|leave it|skip it|not interested)\b"
    r"|^\s*(?:no thanks|not (?:right )?now)\W*$", re.I)

_STOP = re.compile(
    r"(?:don'?t|do not|no longer|not)\s+(?:want|wish|need|like|going)\s+(?:to\s+)?(?:book|continue|proceed|go ahead)"
    r"|(?:don'?t|do not)\s+need\s+(?:any\s+)?(?:services?|help)"
    r"|(?:clear|reset|delete|remove|erase)\s+(?:the |my |this |it |all )?(?:form|booking|request|details|everything|data)\b"
    r"|changed my mind|maybe later|some other time|not interested|^\s*(?:no thanks|not (?:right )?now)\W*$", re.I)

_FILL_FORM = re.compile(r"\b(?:fill|submit|prefill)\b.*\bform\b", re.I)

_CONTINUE = re.compile(
    r"^\W*(?:(?:ok(?:ay)?|yes|so|please|let'?s|lets)[\s,]+)*(?:continue|resume|go on|carry on|proceed)\b", re.I)

_START_BOOKING = re.compile(
    r"\b(?:(?:start|begin|continue|resume|make|proceed with)\s+(?:the |a |my |with the |with a |new |another )?(?:booking|book)"
    r"|(?:i|we)\s+(?:want|wish)\s+to\s+book|(?:i'?d|i would|we would)\s+like\s+to\s+book|book (?:a |the )?service"
    r"|new booking|book now|let'?s book|lets book)\b", re.I)

_CLEAR_FORM = re.compile(
    r"\b(?:clear|reset|delete|remove|erase)\s+(?:the |my |this |it |all )?(?:form|booking|request|details|everything)\b", re.I)

_SWITCH = re.compile(r"\b(?:instead|actually|change (?:the )?service|switch|rather)\b", re.I)

_QUESTION = re.compile(
    r"^\s*(?:do|does|did|is|are|can you|could you|will you|would you|what|whats|how|which|where|when|why|who)\b", re.I)

_INFO = re.compile(
    r"\b(?:how much|price|prices|cost|costs|rate|rates|charges?|fee|fees|to know|information|details|tell me about)\b", re.I)

_BOOK_VERB = re.compile(
    r"\b(?:book|booking|schedule|arrange|appointment|hire|i need|i want|i'd like|i would like|need an?|want an?|"
    r"looking for|can someone|could someone|someone to|send (?:a|an|someone)|get (?:a|an))\b", re.I)


_COMPARE = re.compile(r"\b(?:different|difference|differ|versus|vs|compare|better than)\b", re.I)

_OFFER_Q = re.compile(r"^\W*(?:do|does|can|could|is|are)\s+(?:you|we|it|they)\s+(?:offer|provide|have|do)\b", re.I)

_FILLER = re.compile(
    r"^(?:ok(?:ay)?|hi|hello|hey|please|so|yes|can i|could i|may i|i want to|i would like to|i'd like to|"
    r"i wish to|we want to|let'?s|lets)\b[\s,]*", re.I)

_GENERIC = {"book", "book now", "book a service", "book service", "book an appointment", "book appointment",
            "make a booking", "make a new booking", "start a booking", "start booking", "new booking",
            "continue with the booking", "continue the booking", "continue booking", "resume the booking",
            "resume booking", "book something"}


def _generic_booking(text: str) -> bool:
    """'book a service', 'i want to make a booking': the customer wants to book but has not said what."""
    t = re.sub(r"[^a-z' ]+", " ", text.lower())
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\s+(?:please|pls|plz)$", "", t)
    while True:
        u = _FILLER.sub("", t).strip()
        if u == t:
            break
        t = u
    return t in _GENERIC


def _wants_booking(text: str, ex) -> bool:
    """A booking starts only when a service is named and the message sounds like a request."""
    if (_COMPARE.search(text) or _OFFER_Q.match(text)) and not _BOOK_VERB.search(text):
        return False
    if not ("service_id" in ex.slots or ex.issues.get("service_id") == "ambiguous"):
        return False
    if _INFO.search(text):
        return False
    strong = any(k in ex.slots or k in ex.issues for k in STRONG)
    if _QUESTION.search(text) and not strong:
        return False
    return bool(_BOOK_VERB.search(text) or strong)


# ---------- building replies ----------
def _reply(text, route="booking", contact=False, id=None, scores=None, guardrail=None) -> dict:
    return {"route": route, "id": id, "answer": text, "scores": scores or {}, "contact": contact,
            "guardrail": guardrail}


def _summary(d: BookingDraft) -> str:
    when = date.fromisoformat(d.start_date).strftime("%d %B %Y")
    lines = [
        "Here is what I'll fill in on the booking form:",
        f"- Service: {SERVICE_NAME[d.service_id]}",
        f"- Start date: {when}",
        f"- Shift: {d.shift}",
        f"- Area: {d.area}, {d.city}",
        f"- Name: {d.name}",
        f"- Phone: {d.phone}",
        f"- Priority: {d.priority}",
        f"- Budget: {d.budget}",
    ]
    if d.message:
        lines.append(f"- Message: {d.message}")
    lines += ["", "Shall I fill in the form with these details? You'll review it and submit it yourself. "
                  "Reply yes to continue, or tell me what to change."]
    return "\n".join(lines)


def _next_fields(missing: list) -> tuple:
    for group in GROUPS:
        fields = tuple(f for f in group if f in missing)
        if fields:
            return fields
    return ()


def _ask(session, intro="") -> dict:
    fields = _next_fields(session.draft.missing())
    session.asking = fields
    return _reply(intro + QUESTIONS[fields])


def _resume(session) -> str:
    missing = session.draft.missing()
    if not missing:
        return _summary(session.draft) if session.state == "confirming" else \
            "Please tell me which detail you would like to correct."
    return "Back to your booking: " + QUESTIONS[_next_fields(missing)]


def _clarify(field: str, issue: str, ex) -> str:
    if field == "service_id":
        names = [SERVICE_NAME[i] for i in ex.candidates.get("service_id", ())]
        if len(names) >= 2:
            return f"Which service do you mean: {_or(names)}?"
    elif field == "area":
        if issue == "outside":
            return ("I can prepare bookings for Kathmandu and nearby areas. Which area of Kathmandu should the "
                    "service be in? If it is somewhere else, please contact the HomeSewa team directly.")
        names = ex.candidates.get("area", ())
        if issue == "ambiguous" and len(names) >= 2:
            return f"Which area should the service be in: {_or(names)}?"
    elif field == "phone":
        return "That phone number doesn't look right. Please send a 10-digit mobile number starting with 9."
    elif field == "start_date":
        return {
            "past": "That date has already passed. Please give a date from today onwards.",
            "ambiguous": "Please give the exact date, for example 19 October.",
            "invalid": "I couldn't read that date. Please try something like 19 October or tomorrow.",
        }.get(issue, QUESTIONS[("start_date",)])
    elif field == "shift":
        return f"Please choose one of the form's shifts: {_or(SHIFTS)}."
    elif field == "priority":
        return f"Is this request {_or(PRIORITIES)}?"
    elif field == "budget":
        if issue == "currency":
            return ("Please give your budget in Nepali rupees (NPR), for example Rs 50,000 or 5 lakh. "
                    f"Which range fits: {_or(BUDGETS)}?")
        return f"Which budget range fits: {_or(BUDGETS)}?"
    return QUESTIONS.get((field,), "Could you say that again?")


# ---------- state changes ----------
def _apply(session, ex) -> dict:
    """Put the extracted values into the draft. Returns the fields the schema refused."""
    data = session.draft.model_dump()
    bad = {}
    for k, v in ex.slots.items():
        try:
            BookingDraft(**{**data, k: v})
        except ValidationError:
            bad[k] = "invalid"
            continue
        data[k] = v
    if ex.note:
        msg = data.get("message") or ""
        if ex.note not in msg:
            data["message"] = f"{msg}; {ex.note}" if msg else ex.note
    session.draft = BookingDraft(**data)
    return bad


def _issue(session, field, issue, ex, intro) -> dict:
    session.state, session.asking = "collecting", (field,)
    return _reply(intro + _clarify(field, issue, ex), contact=(field == "area" and issue == "outside"))


def _ready(session) -> dict:
    session.state, session.asking = "ready", ()
    text = READY
    if session.queued:
        names = _or([SERVICE_NAME[i] for i in session.queued])
        text += f" You also asked for {names}. Once you've submitted this request, tell me and I'll prepare that one too."
    return _reply(text)


def _urgent(session, text, today) -> dict:
    ex = extract_slots(text, today)
    sid = ex.slots.get("service_id")
    session.draft = BookingDraft(service_id=sid, priority="Urgent") if sid else BookingDraft()
    session.queued, session.asking, session.state = (), (), "escalated"
    return _reply(URGENT_TEXT, route="escalate")


def _interrupt(session, res) -> dict:
    """A question or unclear message in the middle of a booking: answer it, then go back to the booking."""
    if res["route"] in ("faq", "service", "greeting"):
        first = res["answer"].split("\n")[0] if res["route"] == "service" else res["answer"]
        route = "booking" if res["route"] == "service" else res["route"]   # no Book now links mid-booking
        keep_id = res["id"] if route == res["route"] else None
        return _reply(f"{first}\n\n{_resume(session)}", route=route, id=keep_id, scores=res["scores"])
    return _reply("Sorry, I didn't understand that. " + _resume(session))


# ---------- the entry point ----------
def handle(session, text: str, today: date, route_fn: Callable[[str], dict]) -> dict:
    """Takes one customer message and returns a reply shaped like the router's result."""
    text = text.strip()
    if session.state in FINISHED:                     # the last booking is over: start fresh
        session.state, session.asking = None, ()
    active = session.state in ACTIVE

    g = guardrail_check(text, urgent=bool(_RISK.search(text)))
    if g:                                          # a refusal never changes the booking
        if g.resume and active:
            return _reply(f"{g.reply}\n\n{_resume(session)}", route="booking", guardrail=g.name)
        return _reply(g.reply, route="fallback", contact=g.contact, guardrail=g.name)

    if _RISK.search(text):
        return _urgent(session, text, today)

    if _AI_Q.search(text):
        return _reply(AI_ANSWER + (f"\n\n{_resume(session)}" if active else ""), route="greeting")

    res = route_fn(text)                              # refunds, complaints and "talk to a person"
    if res["route"] == "escalate":
        session.state, session.asking = "escalated", ()
        return res

    expecting = session.asking[-1] if (active and session.asking) else None
    ex = extract_slots(text, today, expecting)
    if active and session.draft.service_id and "service_id" not in session.asking and not _SWITCH.search(text):
        ex.slots.pop("service_id", None)              # a stray match must not change the service
        ex.issues.pop("service_id", None)
        ex.candidates.pop("service_id", None)
        ex.queued = ()
    if active and session.draft.phone and "phone" not in session.asking and ex.issues.get("phone") == "invalid":
        ex.issues.pop("phone")                        # a stray number (budget, house no.) must not reopen the phone
    strong = any(k in ex.slots or k in ex.issues for k in STRONG)
    has_input = bool(ex.slots or ex.issues)

    if not active:
        if _generic_booking(text):                    # wants to book but named no service: ask which one
            session.draft, session.queued = BookingDraft(), ()
            session.state, session.asking = "collecting", ()
            return _ask(session, INTRO)
        if not _wants_booking(text, ex):
            if _FILL_FORM.search(text) or (
                    _START_BOOKING.search(text) and not _QUESTION.search(text) and not _INFO.search(text)):
                session.draft, session.queued = BookingDraft(), ()
                session.state, session.asking = "collecting", ()
                return _ask(session, INTRO)           # no service named yet: ask which one
            if _CLEAR_FORM.search(text):
                return _reply("There is no booking in progress right now. "
                              "If you'd like to book a service, just tell me which one.")
            return res                                # an ordinary question: the router's answer
        session.draft, session.queued = BookingDraft(), ()
        session.state, session.asking = "collecting", ()
        intro = INTRO
    else:
        intro = ""
        if _STOP.search(text) or (_CANCEL.search(text) and not has_input):
            session.draft, session.queued = BookingDraft(), ()
            session.state, session.asking = "cancelled", ()
            return _reply("No problem, I've cleared this booking request. "
                          "Tell me whenever you'd like to start another one.")
        if _FILL_FORM.search(text) and not has_input:
            if session.state == "confirming":
                return _ready(session)
            return _reply("I can fill in the booking form as soon as I have the details. " + _resume(session))
        if session.state == "confirming" and not has_input:
            if _YES.match(text):
                return _ready(session)
            if _NO.match(text):
                session.asking = ()
                return _reply("No problem. What would you like to change: the service, date, shift, area, "
                              "name, phone, priority or budget?")
        if _CONTINUE.search(text) and not has_input:
            return _reply(_resume(session))
        if not strong and (_QUESTION.search(text) or not has_input):
            return _interrupt(session, res)

    bad = _apply(session, ex)
    if ex.queued and not session.queued:
        session.queued = ex.queued
    issues = {**ex.issues, **bad}
    for field in REQUIRED:
        if field in issues:
            return _issue(session, field, issues[field], ex, intro)
    if not session.draft.missing():
        session.state, session.asking = "confirming", ()
        return _reply(intro + _summary(session.draft))
    session.state = "collecting"
    return _ask(session, intro)