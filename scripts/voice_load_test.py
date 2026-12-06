r"""Several customers speaking at once: how fast is /transcribe, and does the chat stay responsive?

Start the server with a high voice limit (the test sends many clips quickly):
    set VOICE_RATE_PER_MINUTE=1000
    uvicorn app.api:app
Then, in another terminal:
    python -m scripts.voice_load_test
    python -m scripts.voice_load_test --levels 1 2 4 --per-level 8 --pid 12345

--pid is the server's process id, to print its memory. Find it with (PowerShell):
    Get-NetTCPConnection -LocalPort 8000 | Select-Object -First 1 OwningProcess

For each level (users speaking at the same moment) it prints how many requests worked (200), were told the service is
busy (503) or too many (429), the time per request, and the slowest typed /chat reply seen while the voice requests ran.
503 is the expected, correct answer when more people speak than VOICE_MAX_CONCURRENT allows.
"""
import argparse
import statistics
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import httpx

from scripts.voice_api_test import CONTENT_TYPES
from scripts.voice_eval import find_clips


def one_request(server: str, path) -> tuple:
    data = path.read_bytes()
    headers = {"Content-Type": CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")}
    start = time.perf_counter()
    try:
        r = httpx.post(f"{server}/transcribe?consent=true", content=data, headers=headers, timeout=180)
        return r.status_code, time.perf_counter() - start
    except httpx.HTTPError:
        return 0, time.perf_counter() - start


def chat_probe(server: str, stop: threading.Event, out: list) -> None:
    """Sends a typed question every 3 seconds while the voice requests run."""
    while not stop.wait(3):
        start = time.perf_counter()
        try:
            r = httpx.post(f"{server}/chat", json={"message": "what services do you offer"}, timeout=60)
            out.append((r.status_code, time.perf_counter() - start))
        except httpx.HTTPError:
            out.append((0, time.perf_counter() - start))


def memory_mb(pid) -> str:
    if not pid:
        return "-"
    try:
        import psutil
        return f"{psutil.Process(pid).memory_info().rss / 1024 / 1024:.0f} MB"
    except Exception:
        return "?"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", default="http://127.0.0.1:8000")
    parser.add_argument("--levels", nargs="+", type=int, default=[1, 2, 4, 8])
    parser.add_argument("--per-level", type=int, default=8, help="requests sent at each level")
    parser.add_argument("--clips", type=int, default=6, help="how many different recordings to reuse")
    parser.add_argument("--pid", type=int, default=None, help="server process id, to print its memory")
    args = parser.parse_args()

    clips = [c[0] for c in find_clips(speakers=["s1"])][:args.clips]
    if not clips:
        raise SystemExit("No s1 clips found in eval\\voice\\audio")
    try:
        httpx.get(f"{args.server}/health", timeout=5).raise_for_status()
    except httpx.HTTPError:
        raise SystemExit(f"The server at {args.server} is not running. Start it with: uvicorn app.api:app")
    print(f"{len(clips)} different recordings, {args.per_level} requests per level. Memory before: {memory_mb(args.pid)}")

    print(f"\n{'users':>5} {'ok(200)':>8} {'busy(503)':>10} {'many(429)':>10} {'other':>6} "
          f"{'avg s':>7} {'max s':>7} {'chat max s':>11} {'memory':>8}")
    for level in args.levels:
        stop, probe = threading.Event(), []
        threading.Thread(target=chat_probe, args=(args.server, stop, probe), daemon=True).start()
        jobs = [clips[i % len(clips)] for i in range(args.per_level)]
        with ThreadPoolExecutor(max_workers=level) as pool:
            results = list(pool.map(lambda p: one_request(args.server, p), jobs))
        stop.set()
        codes = Counter(code for code, _ in results)
        times = [t for code, t in results if code == 200] or [0]
        chat_max = max((t for _, t in probe), default=0)
        other = sum(n for code, n in codes.items() if code not in (200, 503, 429))
        print(f"{level:>5} {codes[200]:>8} {codes[503]:>10} {codes[429]:>10} {other:>6} "
              f"{statistics.mean(times):>7.1f} {max(times):>7.1f} {chat_max:>11.1f} {memory_mb(args.pid):>8}")
        time.sleep(3)                                  # let the server settle before the next level


if __name__ == "__main__":
    main()