import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
DATA_FILES = ["faq.json", "policies.json", "faq_additions.json"]


def load_faq() -> list[dict]:
    faq = []
    for name in DATA_FILES:
        with (ROOT_DIR / name).open(encoding="utf-8") as f:
            faq.extend(json.load(f))
    ids = [str(e["id"]) for e in faq]
    assert len(ids) == len(set(ids)), "Duplicate ids across data files"
    return faq