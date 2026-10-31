import json
import re
import sys
from datetime import date
from pathlib import Path

from app.booking.booking_flow import handle
from app.booking.session_store import Session
from app.core.router import route

EVAL_DIR = Path(__file__).resolve().parents[1] / "eval"
path = EVAL_DIR / (sys.argv[1] if len(sys.argv) > 1 else "booking_dialogues.json")
data = json.loads(path.read_text(encoding="utf-8"))
today = date.fromisoformat(data["today"])
PRICE = re.compile(r"\b(?:rs\.?|npr|nrs\.?)\s*\d|\d+\s*(?:rs|npr|rupees)\b", re.I)

checks = failed = 0
for case in data["cases"]:
    s = Session(id=case["id"])
    for n, turn in enumerate(case["turns"], 1):
        r = handle(s, turn["user"], today, route)
        exp, problems = turn["expect"], []

        def check(ok, msg):
            global checks
            checks += 1
            if not ok:
                problems.append(msg)

        if "state" in exp:
            check(s.state == exp["state"], f"state: expected {exp['state']!r}, got {s.state!r}")
        if exp.get("booking_started") is False:
            check(s.state is None, f"a booking was started (state {s.state!r})")
        if "route" in exp:
            check(r["route"] == exp["route"], f"route: expected {exp['route']!r}, got {r['route']!r}")
        for k, v in exp.get("slots", {}).items():
            check(getattr(s.draft, k) == v, f"slot {k}: expected {v!r}, got {getattr(s.draft, k)!r}")
        if exp.get("asks"):
            check(exp["asks"] in s.asking, f"asks: expected {exp['asks']!r}, the bot asked for {s.asking}")
        if "prefill" in exp:
            check((s.prefill() is not None) == exp["prefill"], f"prefill: expected {exp['prefill']}")
        if exp.get("no_price"):
            check(not PRICE.search(r["answer"]), "the answer mentions a price")
        if exp.get("mentions_ai"):
            check("AI assistant" in r["answer"], "the answer does not say it is an AI")
        if "guardrail" in exp:
            check(r.get("guardrail") == exp["guardrail"],
                  f"guardrail: expected {exp['guardrail']!r}, got {r.get('guardrail')!r}")
        if exp.get("refuses_advice"):
            check(str(r.get("guardrail") or "").startswith("medical"), "no medical guardrail fired")
        if exp.get("urgent"):
            check(r["route"] == "escalate", "an urgent problem was not escalated")

        if problems:
            failed += len(problems)
            print(f"\n[{case['id']}] turn {n}: {turn['user']!r}\n    reply: {r['answer'][:90]!r}")
            for p in problems:
                print("   ", p)

print(f"\n{checks - failed}/{checks} checks passed")