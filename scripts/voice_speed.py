r"""Measures speed, memory and accuracy of the speech settings on a sample of the recorded clips.

Run:  python -m scripts.voice_speed                                       (base.en and small.en, beam size 1 and 5)
      python -m scripts.voice_speed --models small.en --beams 1 --clips 30
      python -m scripts.voice_speed --threads 4

Keep the laptop plugged in and awake while it runs, and close other heavy programs, so the times are fair.
Beam size is how many alternative wordings the model weighs: 1 is faster, 5 is usually a little more accurate.
"""
import argparse
import math
import statistics
import time

import psutil

from scripts.voice_eval import count, find_clips, load_phrases, rate, score, vocab_options


def pick(clips: list, n: int) -> list:
    """n clips spread evenly over the list, so every speaker and phrase type is included."""
    if n >= len(clips):
        return clips
    step = len(clips) / n
    return [clips[int(i * step)] for i in range(n)]


def percentile(values: list, p: float) -> float:
    values = sorted(values)
    return values[max(0, math.ceil(p * len(values)) - 1)]


def megabytes(process) -> float:
    info = process.memory_info()
    return getattr(info, "peak_wset", info.rss) / 1024 / 1024        # peak on Windows, current elsewhere


def measure(model, clips: list, phrases: dict, beam: int, vocab: str) -> dict:
    options = vocab_options(vocab)
    model.transcribe(str(clips[0][0]), language="en", beam_size=beam, vad_filter=True, **options)   # warm-up
    seconds, audio, rows = [], 0.0, []
    for path, _speaker, phrase_id in clips:
        start = time.perf_counter()
        segments, info = model.transcribe(str(path), language="en", beam_size=beam, vad_filter=True, **options)
        heard = " ".join(s.text.strip() for s in segments)
        seconds.append(time.perf_counter() - start)
        audio += info.duration
        rows.append(score(phrases[phrase_id]["text"], heard))
    return {"rows": rows, "mean": statistics.mean(seconds), "p95": percentile(seconds, 0.95),
            "realtime": sum(seconds) / audio if audio else float("nan")}


def main() -> None:
    from faster_whisper import WhisperModel

    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=["base.en", "small.en"])
    parser.add_argument("--beams", nargs="+", type=int, default=[1, 5])
    parser.add_argument("--clips", type=int, default=24, help="how many clips to use")
    parser.add_argument("--vocab", default="prompt", choices=("none", "prompt", "hotwords", "both"))
    parser.add_argument("--threads", type=int, default=0, help="CPU threads (0 = the library's default)")
    args = parser.parse_args()

    phrases = load_phrases()
    clips = pick([c for c in find_clips() if c[2] in phrases], args.clips)
    if not clips:
        raise SystemExit("No clips found")
    process = psutil.Process()
    print(f"{len(clips)} clips, vocab {args.vocab}, threads {args.threads or 'default'}, {psutil.cpu_count(logical=True)} CPU threads on this computer")

    lines = []
    for name in args.models:
        before = megabytes(process)
        started = time.perf_counter()
        model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=args.threads)
        load = time.perf_counter() - started
        for beam in args.beams:
            result = measure(model, clips, phrases, beam, args.vocab)
            rows = result["rows"]
            lines.append(f"{name:9} {beam:>4} {rate(rows):>7} {count(rows, 'exact'):>7} {count(rows, 'places_ok'):>7} "
                         f"{result['mean']:>7.1f}s {result['p95']:>6.1f}s {result['realtime']:>6.2f}x "
                         f"{megabytes(process):>7.0f} MB {load:>6.1f}s")
            print(lines[-1])
        del model
        print(f"({name} added about {megabytes(process) - before:.0f} MB of memory)")

    print("\n=== Summary ===")
    print(f"{'model':9} {'beam':>4} {'WER':>7} {'exact':>7} {'places':>7} {'mean':>8} {'p95':>7} {'real-time':>7} {'memory':>10} {'load':>7}")
    print("\n".join(lines))
    print("real-time: seconds of work per second of audio (1.00x means as slow as the speech itself).")


if __name__ == "__main__":
    main()