"""Lists the bookings the chatbot prepared, and which of them the customer went on to submit.

Run:  python -m scripts.booking_report            (last 30 days)
      python -m scripts.booking_report --days 7
"""
import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app import config


def load(days: int, folder: Path = None) -> list:
    """One row per chat that filled a form, newest first."""
    folder = Path(folder or config.LOG_DIR)
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    rows = {}
    for path in sorted(folder.glob("booking-*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
                when = datetime.fromisoformat(rec["time"])
            except (ValueError, KeyError):
                continue
            if when < cutoff:
                continue
            row = rows.setdefault(rec["session_id"], {"status": "prefilled only"})
            if rec["event"] == "prefilled":
                row.update({k: v for k, v in rec.items() if k != "event"})
            elif rec["event"] == "submitted":
                row["status"] = "submitted"
                row["booking_id"] = rec.get("booking_id", "")
                row.setdefault("time", rec["time"])
    return sorted(rows.values(), key=lambda r: r.get("time", ""), reverse=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=30)
    rows = load(parser.parse_args().days)
    if not rows:
        print("No bookings in the booking log yet.")
        return
    print(f"{'time (UTC)':20} {'status':15} {'name':14} {'phone':12} {'service':18} {'area':12} booking id")
    for r in rows:
        print(f"{r.get('time', '')[:19]:20} {r['status']:15} {r.get('name', '-'):14} {r.get('phone', '-'):12} "
              f"{r.get('service_id', '-'):18} {r.get('area', '-'):12} {r.get('booking_id', '')}")
    done = sum(r["status"] == "submitted" for r in rows)
    print(f"\n{len(rows)} forms filled by the chatbot, {done} submitted by the customer.")


if __name__ == "__main__":
    main()