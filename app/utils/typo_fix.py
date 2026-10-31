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

def fix_typos(query: str) -> str:
    parts = re.findall(r"[A-Za-z]+|[^A-Za-z]+", query)   # keep spaces/punctuation as-is
    out = []
    for p in parts:
        lw = p.lower()
        if p.isalpha() and len(lw) >= MIN_LEN and lw not in KNOWN and lw not in COMMON:
            m = process.extractOne(lw, CANDIDATES,
                                   scorer=DamerauLevenshtein.normalized_similarity,
                                   score_cutoff=MIN_SIM)
            if m:
                out.append(m[0])
                continue
        out.append(p)
    return "".join(out)


if __name__ == "__main__":
    for q in ["plumbnig service", "i need an electrcian", "my washng machine is not draining", "do you sell furniture"]:
        print(q, "->", fix_typos(q))