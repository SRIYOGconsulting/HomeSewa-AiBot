import utils.net
import utils.clients
import utils.http_session
import utils.transport
import utils.session
import math
import re

from sentence_transformers import SentenceTransformer, util
from app.config import (
    DEBUG,
    RETRIEVER_KEYWORD_TRUST as KW_TRUST,
    RETRIEVER_KEYWORD_WEIGHT as KW_WEIGHT,
    RETRIEVER_MODEL as MODEL_NAME,
    RETRIEVER_OOS_MARGIN as OOS_MARGIN,
    RETRIEVER_THRESHOLD as THRESHOLD,
    RETRIEVER_USE_BRAND_NORM as USE_BRAND_NORM,
    RETRIEVER_W_ANSWER as W_A,
    RETRIEVER_W_QUESTION as W_Q,
   )
from app.utils.data_loader import load_faq
FAQ = load_faq()

# # ---------- config ----------
# MODEL_NAME = "all-MiniLM-L6-v2"
# THRESHOLD = 0.22      # min combined score to accept an FAQ match
# KW_WEIGHT = 0.15      # weight of the IDF keyword-overlap bonus
# OOS_MARGIN = 0.05     # FAQ question-similarity must beat the best OOS anchor by this much
# W_Q, W_A = 0.5, 0.5   # question / answer embedding weights (0.5/0.5 = plain average)

# USE_BRAND_NORM = True # replace "HomeSewa" with "your company" before encoding
# KW_TRUST = None       # set to e.g. 0.6 to skip the OOS guard when keyword overlap >= 0.6
# DEBUG = False         # set True to print scores for every query

# Things HomeSewa genuinely does NOT offer. Do NOT add real services here
# (plumbing, electrical, AC, spa, gardening, pest control, ...) -- those are in services.json.
OOS_ANCHORS = [
    "book a flight ticket",
    "do you sell mobile phones",
    "order food delivery from a restaurant",
    "book a taxi ride",
    "i want a bank loan",
    "buy or sell a house",
    "what is the weather today",
    "tell me a joke",
    "who is the prime minister",
    "book a doctor consultation at a hospital",
]

STOP = {
    "the", "and", "for", "you", "your", "are", "can", "does", "do", "how", "what",
    "who", "which", "with", "this", "that", "have", "has", "any", "from", "about",
    "our", "will", "get", "there", "their", "them", "its", "also", "would",
}

# ---------- helpers ----------
_BRAND = re.compile(r"\bhome\s?sewa\b", re.I)


def norm(text: str) -> str:
    """Only used for encoding; the FAQ text shown to users is never changed."""
    return _BRAND.sub("your company", text) if USE_BRAND_NORM else text


def tokens(text: str):
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w not in STOP]


# ---------- load ----------
model = SentenceTransformer(MODEL_NAME)

Q_EMB = model.encode([norm(e["question"]) for e in FAQ], normalize_embeddings=True)
A_EMB = model.encode([norm(e["answer"]) for e in FAQ], normalize_embeddings=True)
OOS_EMB = model.encode(OOS_ANCHORS, normalize_embeddings=True)

# IDF over FAQ documents (question + answer)
DOC_TOKENS = [set(tokens(e["question"] + " " + e["answer"])) for e in FAQ]
_N = len(FAQ)
_df = {}
for d in DOC_TOKENS:
    for t in d:
        _df[t] = _df.get(t, 0) + 1
_DEFAULT_IDF = math.log(_N + 1) + 1


def idf(t: str) -> float:
    return math.log((_N + 1) / (_df[t] + 1)) + 1 if t in _df else _DEFAULT_IDF


def keyword_overlap(query_tokens, doc_tokens) -> float:
    """IDF-weighted share of query words found in the doc (0..1)."""
    qs = set(query_tokens)
    total = sum(idf(t) for t in qs)
    if total == 0:
        return 0.0
    return sum(idf(t) for t in qs if t in doc_tokens) / total


# ---------- main API ----------
def find_match(query: str):
    """Returns (faq_entry_or_None, score). Score is always returned so the router can compare it."""
    qv = model.encode(norm(query), normalize_embeddings=True)

    q_sim = util.cos_sim(qv, Q_EMB)[0]
    a_sim = util.cos_sim(qv, A_EMB)[0]
    base = W_Q * q_sim + W_A * a_sim

    qt = tokens(query)
    overlaps = [keyword_overlap(qt, DOC_TOKENS[i]) for i in range(_N)]
    scores = [float(base[i]) + KW_WEIGHT * overlaps[i] for i in range(_N)]
    best = max(range(_N), key=scores.__getitem__)
    score = scores[best]

    if score < THRESHOLD:
        return None, score

    # out-of-scope guard: compare the closest anchor with the matched question's similarity
    oos_scores = util.cos_sim(qv, OOS_EMB)[0]
    oos = float(oos_scores.max())
    kw = overlaps[best]
    trusted = KW_TRUST is not None and kw >= KW_TRUST
    rejected = (not trusted) and oos > float(q_sim[best]) - OOS_MARGIN

    if DEBUG:
        print(
            f"DEBUG '{query}' -> '{FAQ[best]['question']}' score={score:.3f} "
            f"q_sim={float(q_sim[best]):.3f} base={float(base[best]):.3f} kw={kw:.2f} "
            f"oos={oos:.3f} ('{OOS_ANCHORS[int(oos_scores.argmax())]}') rejected={rejected}"
        )

    if rejected:
        return None, score
    return FAQ[best], score


if __name__ == "__main__":
    DEBUG = True
    for q in ["where is your office located", "are your cleaners trained", "do you sell mobile phones"]:
        entry, s = find_match(q)
        print(f"  => {entry['question'] if entry else None}  ({s:.3f})\n")