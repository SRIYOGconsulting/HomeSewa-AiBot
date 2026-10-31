import json
import sys
from datetime import date
from pathlib import Path

from app.booking.slot_extractor import extract_slots

EVAL_DIR = Path(__file__).resolve().parents[1] / "eval"
path = EVAL_DIR / (sys.argv[1] if len(sys.argv) > 1 else "booking_dialogues.json")
data = json.loads(path.read_text(encoding="utf-8"))
today = date.fromisoformat(data["today"])

checks = failed = 0
for case in data["cases"]:
    acc, expecting = {}, None
    for n, turn in enumerate(case["turns"], 1):
        ex = extract_slots(turn["user"], today, expecting)
        acc.update(ex.slots)
        exp, problems = turn["expect"], []

        for k, v in exp.get("slots", {}).items():
            checks += 1
            if acc.get(k) != v:
                problems.append(f"slot {k}: expected {v!r}, got {acc.get(k)!r}")
        for k, v in exp.get("issues", {}).items():
            checks += 1
            if ex.issues.get(k) != v:
                problems.append(f"issue {k}: expected {v!r}, got {ex.issues.get(k)!r}")
        if "clarify" in exp:
            checks += 1
            got = set(ex.candidates.get("service_id", ()))
            if got != set(exp["clarify"]):
                problems.append(f"clarify: expected {exp['clarify']}, got {sorted(got)}")
        if "queued" in exp:
            checks += 1
            if list(ex.queued) != exp["queued"]:
                problems.append(f"queued: expected {exp['queued']}, got {list(ex.queued)}")
        if exp.get("asks"):
            checks += 1
            if exp["asks"] in acc:
                problems.append(f"asks {exp['asks']}, but it was already filled: {acc[exp['asks']]!r}")

        if problems:
            failed += len(problems)
            print(f"\n[{case['id']}] turn {n}: {turn['user']!r}")
            for p in problems:
                print("   ", p)
        expecting = exp.get("asks")

print(f"\n{checks - failed}/{checks} checks passed")