"""Compares the three ways of reading a booking message on the same sample conversations:
rules (rules only), hybrid (rules first, model fills gaps), llm_only (model only, checked).

Scores only the slot values each turn is expected to contain. A slot is 'right' if it equals the
expected value, 'wrong' if a different value was filled in, 'missing' if nothing was filled in.
In Colab: set the model first (llm_extractor.set_llm(...)), then call compare()."""
import json
import sys
from datetime import date
from pathlib import Path

from app.booking import llm_extractor
from app.booking.slot_extractor import extract_slots

EVAL_DIR = Path(__file__).resolve().parents[1] / "eval"


def run(mode: str, data: dict, llm=None) -> dict:
    today = date.fromisoformat(data["today"])
    stats = {"right": 0, "wrong": 0, "missing": 0, "calls": 0, "seconds": 0.0, "fallbacks": 0, "dropped": 0}
    wrong_list = []

    for case in data["cases"]:
        acc, expecting = {}, None
        for turn in case["turns"]:
            exp = turn["expect"]
            if mode == "rules":
                ex = extract_slots(turn["user"], today, expecting)
            else:
                ex, info = llm_extractor.extract_hybrid(turn["user"], today, expecting, llm=llm, mode=mode)
                stats["calls"] += 1
                stats["seconds"] += info["seconds"]
                stats["fallbacks"] += 0 if info["used"] else 1
                stats["dropped"] += len(info["dropped"])
            acc.update(ex.slots)
            for k, v in exp.get("slots", {}).items():
                got = acc.get(k)
                if got == v:
                    stats["right"] += 1
                elif got is None:
                    stats["missing"] += 1
                else:
                    stats["wrong"] += 1
                    wrong_list.append(f"[{case['id']}] {k}: expected {v!r}, got {got!r}")
            expecting = exp.get("asks")
    stats["wrong_list"] = wrong_list
    return stats


def compare(modes=("rules", "hybrid", "llm_only"), filename="booking_dialogues.json", llm=None, show_wrong=True):
    data = json.loads((EVAL_DIR / filename).read_text(encoding="utf-8"))
    results = {m: run(m, data, llm) for m in modes}

    print(f"{'mode':10s} {'right':>6s} {'wrong':>6s} {'missing':>8s} {'accuracy':>9s} {'sec/msg':>8s} {'fallbacks':>10s} {'dropped':>8s}")
    for m, s in results.items():
        total = s["right"] + s["wrong"] + s["missing"]
        acc = f"{100 * s['right'] / total:.1f}%" if total else "-"
        sec = f"{s['seconds'] / s['calls']:.1f}" if s["calls"] else "-"
        print(f"{m:10s} {s['right']:6d} {s['wrong']:6d} {s['missing']:8d} {acc:>9s} {sec:>8s} {s['fallbacks']:10d} {s['dropped']:8d}")

    if show_wrong:
        for m, s in results.items():
            if s["wrong_list"]:
                print(f"\nWrong values in {m}:")
                for line in s["wrong_list"]:
                    print("  ", line)
    return results


if __name__ == "__main__":
    compare(filename=sys.argv[1] if len(sys.argv) > 1 else "booking_dialogues.json")