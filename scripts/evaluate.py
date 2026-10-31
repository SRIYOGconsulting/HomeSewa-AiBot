import json
import sys
from collections import defaultdict, Counter
from pathlib import Path

from app.core.router import route

EVAL_DIR = Path(__file__).resolve().parents[1] / "eval"
path = EVAL_DIR / (sys.argv[1] if len(sys.argv) > 1 else "eval_400.json")
with path.open(encoding="utf-8") as f:
    tests = json.load(f)

by_route = defaultdict(lambda: [0, 0])
by_tag = defaultdict(lambda: [0, 0])
confusion = Counter()
fails, ok = [], 0

for t in tests:
    r = route(t["query"])
    good = r["route"] == t["route"] and ("id" not in t or r["id"] == t["id"])
    tag = t.get("tag", "-")
    by_route[t["route"]][1] += 1
    by_tag[tag][1] += 1
    if good:
        ok += 1
        by_route[t["route"]][0] += 1
        by_tag[tag][0] += 1
    else:
        wrong = r["route"] if r["route"] != t["route"] else f"{r['route']} (wrong id: {r['id']})"
        confusion[(t["route"], wrong)] += 1
        fails.append((t, r))

print(f"\nFile: {path}")
print(f"Overall: {ok}/{len(tests)} = {ok/len(tests):.1%}\n")

print("By expected route:")
for k, (c, n) in sorted(by_route.items()):
    print(f"  {k:9s} {c}/{n}  {c/n:.0%}")

print("\nBy query type:")
for k, (c, n) in sorted(by_tag.items()):
    print(f"  {k:9s} {c}/{n}  {c/n:.0%}")

if confusion:
    print("\nWhat went wrong (expected -> got):")
    for (e, g), n in confusion.most_common():
        print(f"  {e:9s} -> {g}: {n}")

print(f"\nFailures ({len(fails)}):")
for t, r in fails:
    print(f"- [{t.get('tag','-')}] '{t['query']}'\n    expected {t['route']}/{t.get('id')}  got {r['route']}/{r['id']}  {r['scores']}")

with (EVAL_DIR / "failures.json").open("w", encoding="utf-8") as f:
    json.dump([{"query": t["query"], "expected": t, "got": {k: r[k] for k in ('route', 'id', 'scores')}} for t, r in fails],
              f, indent=1, ensure_ascii=False)