import re
from app.config import (
    ROUTER_ALIAS_BONUS as ALIAS_BONUS,
    ROUTER_FAQ_OK as FAQ_OK,
    ROUTER_MARGIN_ALIAS as MARGIN_ALIAS,
    ROUTER_MARGIN_EMBED as MARGIN_EMBED,
    ROUTER_OOD_MIN as OOD_MIN,
    ROUTER_SERVICE_THRESHOLD as SERVICE_THR,
    ROUTER_SVC_OOS_MARGIN as SVC_OOS_MARGIN,
)
from app.core.retriever import find_match
from app.core.service_matcher import match_service, CONTACT
from app.utils.typo_fix import fix_typos


SLANG = {"u": "you", "ur": "your", "r": "are", "pls": "please", "plz": "please"}

CONTACT_LINE = f"Phone: {CONTACT['phone']} | WhatsApp: {CONTACT['whatsapp']} | Email: {CONTACT['email']}"
FALLBACK = "I'm not sure about that. Please contact HomeSewa directly:\n" + CONTACT_LINE
ESCALATION_MSG = "This needs a member of the HomeSewa team. Please contact them directly:\n" + CONTACT_LINE
GREETING_MSG = "Hello! I'm HomeSewa's AI assistant. Ask me about our services or common questions."
THANKS_MSG = "You're welcome! Is there anything else I can help with?"

GREETING = re.compile(r"^\s*(hi+|hello+|hey+|namaste|good (morning|afternoon|evening))\W*$", re.I)
THANKS = re.compile(r"^\s*(thanks?|thank you|thx|ok thanks)\W*$", re.I)

# Complaints, money disputes, safety issues, and account actions -> always a human.
# Hypothetical questions ("what if something gets damaged") deliberately do NOT match.
ESCALATE = re.compile(
    r"\b(refund|money back|charged twice|double charged|overcharged|dispute|fraud|scam|"
    r"unsafe|harass\w*|theft|stole\w*|lawyer|legal action|sue|court|"
    r"reschedul\w*|payment (status|failed|pending)|order status)\b"
    r"|\bcancel\w* (my|the) (booking|order)\b"
    r"|\b(damaged|broke|ruined|injured|hurt)\s+(my|our|me|him|her)\b",
    re.I,
)
HUMAN = re.compile(
    r"\b(talk|speak|chat) (to|with) (a |an |the )?(person|human|agent|someone|representative|staff|support)\b"
    r"|\b(real|live) (person|human|agent)\b|\bhuman agent\b", re.I)

POLICY_Q = re.compile(r"\b(policy|policies|terms of service|terms and conditions)\b", re.I)
COMPARE = re.compile(r"\b(diff\w*|versus|vs|compar\w*)\b", re.I)
FIRST_PERSON = re.compile(r"\b(i|me|my|we|our|mine)\b", re.I)


def clean(q: str) -> str:
    return re.sub(r"\b(u|ur|r|pls|plz)\b", lambda m: SLANG[m.group(1).lower()], q, flags=re.I)


def format_service(s):
    return (
        f"Yes, HomeSewa offers {s['name']}. {s['description']}\n"
        f"Book here: {s['book_url']}\n"
        f"Details: {s['url']}\n"
        f"Or contact us: {CONTACT['phone']} (WhatsApp: {CONTACT['whatsapp']})"
    )


def route(query: str) -> dict:
    if GREETING.match(query):
        return {"route": "greeting", "id": None, "answer": GREETING_MSG, "scores": {}}
    if THANKS.match(query):
        return {"route": "greeting", "id": None, "answer": THANKS_MSG, "scores": {}}

    q = fix_typos(clean(query))

    if (ESCALATE.search(q) and not (POLICY_Q.search(q) and not FIRST_PERSON.search(q))) or HUMAN.search(q):
        return {"route": "escalate", "id": None, "answer": ESCALATION_MSG, "scores": {}}

    faq, f = find_match(q)
    svc, s, hit, oos = match_service(q)

    s_adj = s + (ALIAS_BONUS if hit else 0.0)
    margin = MARGIN_ALIAS if hit else MARGIN_EMBED
    out_of_domain = (not hit) and oos >= OOD_MIN and oos > s - SVC_OOS_MARGIN
    scores = {"faq": round(f, 3), "service": round(s_adj, 3), "oos": round(oos, 3), "alias_hit": hit}

    if out_of_domain and f < max(FAQ_OK, oos):
        return {"route": "fallback", "id": None, "answer": FALLBACK, "scores": scores}
    if (not out_of_domain and s_adj >= SERVICE_THR and s_adj >= f + margin
            and not (COMPARE.search(q) and faq is not None and f >= FAQ_OK)):
        return {"route": "service", "id": svc["id"], "answer": format_service(svc), "scores": scores}
    if faq is not None:
        return {"route": "faq", "id": faq["id"], "answer": faq["answer"], "scores": scores}
    return {"route": "fallback", "id": None, "answer": FALLBACK, "scores": scores}


if __name__ == "__main__":
    for q in ["hi", "thanks", "i want a refund", "you damaged my floor",
              "what if something gets damaged during service", "do you do plumbing", "can you fix my car"]:
        r = route(q)
        print(f"{q!r:55s} -> {r['route']}")