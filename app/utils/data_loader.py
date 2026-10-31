import json

from app.config import DATA_DIR, FAQ_FILES


def load_faq() -> list[dict]:
    faq = []
    for name in FAQ_FILES:
        with (DATA_DIR / name).open(encoding="utf-8") as f:
            faq.extend(json.load(f))
    ids = [str(e["id"]) for e in faq]
    assert len(ids) == len(set(ids)), "Duplicate ids across data files"
    return faq