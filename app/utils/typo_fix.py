import json
import re

from rapidfuzz import process
from rapidfuzz.distance import DamerauLevenshtein

from app.config import DATA_DIR, TYPO_MIN_LEN as MIN_LEN, TYPO_MIN_SIM as MIN_SIM
from app.utils.data_loader import load_faq
from app.core.retriever import model

def _words(text):
    return re.findall(r"[a-z]+", text.lower())


KNOWN = set()
for e in load_faq():
    KNOWN.update(_words(e["question"] + " " + e["answer"]))
with (DATA_DIR / "services.json").open(encoding="utf-8") as f:
    for s in json.load(f)["services"]:
        KNOWN.update(_words(s["name"] + " " + s["description"] + " " + " ".join(s["aliases"])))

CANDIDATES = sorted(w for w in KNOWN if len(w) >= MIN_LEN)
COMMON = {w for w in model.tokenizer.get_vocab() if w.isalpha()}   # real English words are left alone
COMMON_LIST = sorted(w for w in COMMON if len(w) >= 6)              # second try: ordinary English words
COMMON_MIN_SIM = 0.85                                               # stricter, because the list is much larger
_EPS = 1e-9   # a score of exactly MIN_SIM must pass, despite floating-point rounding

_PREFIXES = ("un", "re", "dis", "pre", "over", "under")
_SUFFIXES = ("ing", "ed", "d", "es", "s", "er", "ers", "ly", "ment", "ness", "able")


def _looks_real(word: str) -> bool:
    """'unblocked' and 'reschedule' are real words built from known ones ('blocked', 'schedule'): not typos.
    The model's word list leaves out many such forms, so they are checked here before any correction."""
    stems = {word[len(p):] for p in _PREFIXES if word.startswith(p)} | {word}
    stems |= {s[:-len(x)] for s in set(stems) for x in _SUFFIXES if s.endswith(x)}
    return any(len(s) >= 4 and s != word and (s in COMMON or s in KNOWN) for s in stems)


def _accept(word: str, m, min_sim: float) -> bool:
    """A close enough match that is not just the word with letters added at the start or end:
    'reschedule' contains 'schedule', so it is a real word ('re' + 'schedule'), not a typo."""
    return bool(m) and m[1] >= min_sim - _EPS and m[0] not in word


def fix_typos(query: str) -> str:
    parts = re.findall(r"[A-Za-z]+|[^A-Za-z]+", query)   # keep spaces/punctuation as-is
    out = []
    for p in parts:
        lw = p.lower()
        if (p.isalpha() and len(lw) >= MIN_LEN and lw not in KNOWN and lw not in COMMON
                and not _looks_real(lw)):
            m = process.extractOne(lw, CANDIDATES, scorer=DamerauLevenshtein.normalized_similarity)
            if _accept(lw, m, MIN_SIM):                # compared here: rapidfuzz's own cutoff refuses exactly 0.8
                out.append(m[0])
                continue
            if len(lw) >= 6:                           # "priner" -> "printer", so off-topic questions are recognised
                m = process.extractOne(lw, COMMON_LIST, scorer=DamerauLevenshtein.normalized_similarity)
                if _accept(lw, m, COMMON_MIN_SIM):
                    out.append(m[0])
                    continue
        out.append(p)
    return "".join(out)


if __name__ == "__main__":
    for q in ["plumbnig service", "i need an electrcian", "my washng machine is not draining", "do you sell furniture"]:
        print(q, "->", fix_typos(q))