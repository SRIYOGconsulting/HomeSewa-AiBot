r"""Sends every recorded clip to the RUNNING /transcribe endpoint and scores what comes back.

This tests the whole path the website will use: upload, speech model, word list and text clean-up.
Clips live in eval\voice\audio and are named <speaker>_<phrase id>.<ext>, for example s1_p41.m4a or s1n_p41.m4a (noisy).

1. Start the server with a high voice limit (the test sends many clips quickly):
       set VOICE_RATE_PER_MINUTE=1000
       uvicorn app.api:app
2. In another terminal:
       python -m scripts.voice_api_test
       python -m scripts.voice_api_test --speakers s1n s3
       python -m scripts.voice_api_test --server http://127.0.0.1:8000

Prints the usual report and the most common "said -> written" mistakes.
Results are saved as eval\voice\results\server-api-<speakers>.csv, one line per clip.
"""
import argparse
import difflib
import time
from collections import Counter
from pathlib import Path

import httpx

from scripts.voice_eval import evaluate, find_clips, load_phrases, normalize, rate, report, save, summary_line

CONTENT_TYPES = {".m4a": "audio/mp4", ".wav": "audio/wav", ".mp3": "audio/mpeg", ".ogg": "audio/ogg",
                 ".webm": "audio/webm", ".flac": "audio/flac"}


def confusions(rows: list) -> Counter:
    """Counts 'said -> written' pairs (and missing/extra words) over all clips."""
    pairs = Counter()
    for r in rows:
        ref, hyp = normalize(r["reference"]), normalize(r["heard"])
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=ref, b=hyp, autojunk=False).get_opcodes():
            if tag == "equal":
                continue
            said = " ".join(ref[i1:i2]) or "(nothing)"
            written = " ".join(hyp[j1:j2]) or "(dropped)"
            pairs[f"{said} -> {written}"] += 1
    return pairs


def post_clip(client: httpx.Client, server: str, path: Path, tries: int = 4) -> str:
    """Sends one clip. Waits and retries when the server says 'too many requests' or 'busy'."""
    data = path.read_bytes()
    headers = {"Content-Type": CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")}
    for attempt in range(tries):
        r = client.post(f"{server}/transcribe?consent=true", content=data, headers=headers)
        if r.status_code in (429, 503) and attempt < tries - 1:
            time.sleep(int(r.headers.get("retry-after", "5")))
            continue
        if r.status_code != 200:
            print(f"  {path.name}: HTTP {r.status_code} {r.text[:100]}")
            return ""
        return r.json()["text"]
    return ""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", default="http://127.0.0.1:8000")
    parser.add_argument("--speakers", nargs="+", default=None, help="for example: s1 s1n s3")
    args = parser.parse_args()

    speakers = [s.lower() for s in args.speakers] if args.speakers else None
    clips = find_clips(speakers=speakers)
    if not clips:
        raise SystemExit("No clips found in eval\\voice\\audio")
    phrases = load_phrases()
    print(f"{len(clips)} clips from: {', '.join(sorted({c[1] for c in clips}))}")

    with httpx.Client(timeout=120) as client:
        try:
            client.get(f"{args.server}/health", timeout=5).raise_for_status()
        except httpx.HTTPError:
            raise SystemExit(f"The server at {args.server} is not running. Start it with: uvicorn app.api:app")
        label = "api"
        rows = evaluate("server", clips, phrases, lambda p: post_clip(client, args.server, p), label)

    report("server", rows, label)
    print("\nMost common mistakes (said -> written):")
    for pair, n in confusions(rows).most_common(15):
        print(f"  {n:3}  {pair}")

    for speaker in sorted({r["speaker"] for r in rows}):
        part = [r for r in rows if r["speaker"] == speaker]
        print(f"  {speaker:5} word error rate {rate(part)} over {len(part)} clips")

    suffix = "api-" + ("-".join(speakers) if speakers else "all")
    print(f"\nsaved: {save('server', rows, suffix)}")
    print("\n=== Summary ===")
    print(summary_line("server", label, rows))


if __name__ == "__main__":
    main()