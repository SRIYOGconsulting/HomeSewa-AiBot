import json
import re
from pathlib import Path

from rapidfuzz import process
from rapidfuzz.distance import DamerauLevenshtein

from rapidfuzz import process
from rapidfuzz.distance import DamerauLevenshtein

from data_loader import ROOT_DIR, load_faq

def _words(text):
    return re.findall(r"[a-z]+", text.lower())


KNOWN = set()
for e in load_faq():
    KNOWN.update(_words(e["question"] + " " + e["answer"]))
with (ROOT_DIR / "services.json").open(encoding="utf-8") as f:
    for s in json.load(f)["services"]:
        KNOWN.update(_words(s["name"] + " " + s["description"] + " " + " ".join(s["aliases"])))

CANDIDATES = sorted(w for w in KNOWN if len(w) >= 5)
MIN_LEN = 5          # don't touch short words
MIN_SIM = 0.80       # 1 edit for 5-9 letters, 2 edits for 10+ letters


def fix_typos(query: str) -> str:
    parts = re.findall(r"[A-Za-z]+|[^A-Za-z]+", query)   # keep spaces/punctuation as-is
    out = []
    for p in parts:
        lw = p.lower()
        if p.isalpha() and len(lw) >= MIN_LEN and lw not in KNOWN:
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