import json
import re

from sentence_transformers import util
from app.core.retriever import model          # reuse the same MiniLM instance

from app.config import DATA_DIR

with (DATA_DIR / "services.json").open(encoding="utf-8") as f:
    DATA = json.load(f)
CONTACT = DATA["contact"]
SERVICES = DATA["services"]

# Categories HomeSewa does NOT cover. Keep these generic (categories, not test queries).
NOT_OFFERED = [
    "repair my laptop or computer",
    "fix or service my car or motorbike",
    "wash or clean my car",
    "repair my mobile phone screen",
    "repair a printer or scanner",
    "buy or purchase furniture or electronics online",
    "sell products or goods in a shop",
    "build a website or mobile app",
    "private tutor or tuition classes",
    "cooking classes or cooking lessons",
    "buy clothes or groceries",
    "order clothes or fashion items",
    "babysitting or childcare services",
    "laundry and ironing clothes",
    "open a bank account or get a loan",
    "exchange currency or send money abroad",
    "apply for a visa, passport or immigration documents",
    "book a hotel, flight or travel tickets"
]
_oos_emb = model.encode(NOT_OFFERED, normalize_embeddings=True)

_texts, _owner = [], []
for i, s in enumerate(SERVICES):
    for t in [s["name"], s["description"], *s["aliases"]]:
        _texts.append(t)
        _owner.append(i)
_emb = model.encode(_texts, normalize_embeddings=True)

_patterns = []
for i, s in enumerate(SERVICES):
    for t in {s["name"].lower(), *[a.lower() for a in s["aliases"]]}:
        _patterns.append((i, t, re.compile(r"\b" + re.escape(t) + r"\b")))


def match_service(query: str):
    """Returns (service, embedding_score, alias_hit, oos_score)."""
    q = query.lower()

    best_i, best_len = None, 0
    for i, t, pat in _patterns:
        if pat.search(q) and len(t) > best_len:
            best_i, best_len = i, len(t)

    qv = model.encode(query, normalize_embeddings=True)
    sims = util.cos_sim(qv, _emb)[0].tolist()
    per_service = {}
    for sim, own in zip(sims, _owner):
        per_service[own] = max(per_service.get(own, 0.0), sim)

    oos = float(util.cos_sim(qv, _oos_emb)[0].max())

    if best_i is not None:
        return SERVICES[best_i], per_service[best_i], True, oos
    top = max(per_service, key=per_service.get)
    return SERVICES[top], per_service[top], False, oos


def rank_services(query: str, top: int = 3):
    """Ranks services for a query. Returns (ranked, oos_score).
    ranked: list of {"service", "score", "alias", "pos"}, best first.
    alias/pos are set when an alias or the service name appears in the query (longest one wins)."""
    q = query.lower()
    found = {}
    for i, t, pat in _patterns:
        m = pat.search(q)
        if m and (i not in found or len(t) > len(found[i][0])):
            found[i] = (t, m.start())

    qv = model.encode(query, normalize_embeddings=True)
    sims = util.cos_sim(qv, _emb)[0].tolist()
    per = {}
    for sim, own in zip(sims, _owner):
        per[own] = max(per.get(own, 0.0), sim)
    oos = float(util.cos_sim(qv, _oos_emb)[0].max())

    order = sorted(per, key=lambda i: (i in found, per[i]), reverse=True)
    ranked = [
        {
            "service": SERVICES[i],
            "score": per[i],
            "alias": found[i][0] if i in found else None,
            "pos": found[i][1] if i in found else None,
        }
        for i in order[:top]
    ]
    return ranked, oos