"""Shows what changed between two evaluation runs.

Usage (from the chatbot folder):
    python -m scripts.compare_failures                              # eval/failures_before.json vs eval/failures.json
    python -m scripts.compare_failures failures_baseline.json       # another 'before' file in eval/
Run scripts.evaluate first so eval/failures.json is the latest run."""
import json
import sys
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parents[1] / "eval"


def load(name: str) -> dict:
    items = json.loads((EVAL_DIR / name).read_text(encoding="utf-8"))
    return {i["query"]: i for i in items}


def describe(item: dict) -> str:
    exp, got = item["expected"], item["got"]
    return f"    expected {exp['route']}/{exp.get('id')}  got {got['route']}/{got['id']}"


before_name = sys.argv[1] if len(sys.argv) > 1 else "failures_before.json"
before, now = load(before_name), load("failures.json")

fixed = [q for q in before if q not in now]
broken = [q for q in now if q not in before]

print(f"Failures: {len(before)} before -> {len(now)} now")
print(f"\nFixed ({len(fixed)}):")
for q in fixed:
    print(f"  + {q!r}")
print(f"\nNewly broken ({len(broken)}):")
for q in broken:
    print(f"  - {q!r}")
    print(describe(now[q]))