r"""Measures how well the speech-to-text models hear the recorded test phrases.

Clips live in eval\voice\audio and are named <speaker>_<phrase id>.m4a, for example s1_p01.m4a.
The correct text for each phrase id is in eval\voice\phrases.csv.

Run:  python -m scripts.voice_eval                                   (base.en, all speakers)
      python -m scripts.voice_eval --models tiny.en base.en small.en
      python -m scripts.voice_eval --speakers s1
      python -m scripts.voice_eval --vocab none prompt hotwords both     (try giving the model HomeSewa's words)
Results are also saved as eval\voice\results\<model>-<vocab>.csv, one line per clip.

--vocab options:  none      no help (the baseline)
                  prompt    the word list is given as text the model "read just before"
                  hotwords  the word list is given as words to favour
                  both      prompt and hotwords together
"""
import argparse
import csv
import re
import statistics
import time
from pathlib import Path

VOICE_DIR = Path(__file__).resolve().parents[1] / "eval" / "voice"
AUDIO_DIR = VOICE_DIR / "audio"
RESULTS_DIR = VOICE_DIR / "results"
PHRASES = VOICE_DIR / "phrases.csv"

# Places the scoring checks for. The last twelve are NOT in the model's word list (AREA_WORDS below),
# so they show whether the word list helps only with the words it contains.
AREAS = ("baneshwor", "thamel", "kalanki", "koteshwor", "chabahil", "patan", "lalitpur", "boudha",
         "kirtipur", "balaju", "satdobato", "jawalakhel", "budhanilkantha", "maitidevi", "lazimpat",
         "gongabu", "kalimati", "bhaisepati", "imadol", "suryabinayak")
CLIP = re.compile(r"^(?P<speaker>[a-z0-9]+)_(?P<phrase>p\d{2})\.(?:m4a|wav|mp3|ogg|webm|flac)$", re.I)
# HomeSewa's own words. Edit these two lists: they are what the model is helped with.
AREA_WORDS = ["Baneshwor", "Thamel", "Kalanki", "Koteshwor", "Chabahil", "Patan", "Lalitpur", "Bhaktapur", "Boudha"]
SERVICE_WORDS = ["plumber", "electrician", "geyser", "pest control", "deep cleaning", "air conditioner",
                 "washing machine", "salon at home", "carpenter", "painter", "gardener"]
PROMPT_TEXT = ("HomeSewa home services in Kathmandu. Services: " + ", ".join(SERVICE_WORDS) +
               ". Areas: " + ", ".join(AREA_WORDS) + ".")
HOTWORDS = ", ".join(AREA_WORDS + SERVICE_WORDS)
VOCAB_CHOICES = ("none", "prompt", "hotwords", "both")
NUMBER_WORDS = {str(v): k for k, v in {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                                       "six": 6, "seven": 7, "eight": 8, "nine": 9}.items()}
DIGIT_WORDS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
               "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"}


def normalize(text: str) -> list:
    """Lower case, no punctuation, and phone numbers written the same way: '9801 234 567' -> '9801234567'."""
    words = re.findall(r"[a-z]+(?:'[a-z]+)?|\d+", text.lower().replace("-", " "))
    out, run = [], []

    def flush():                                   # four or more spoken digits in a row are a number
        out.extend(["".join(DIGIT_WORDS[w] for w in run)] if len(run) >= 4 else run)
        run.clear()

    for w in words:
        if w in DIGIT_WORDS:
            run.append(w)
        else:
            flush()
            out.append(w)
    flush()
    merged = []
    for w in out:                                  # join groups of digits that were split by spaces or commas
        if merged and w.isdigit() and merged[-1].isdigit():
            merged[-1] += w
        else:
            merged.append(w)
    return [NUMBER_WORDS[w] if w in NUMBER_WORDS and i + 1 < len(merged) and merged[i + 1] == "lakh" else w
            for i, w in enumerate(merged)]          # "1 lakh" and "one lakh" count as the same


def word_errors(ref: list, hyp: list) -> int:
    """Smallest number of word changes (replace, add, remove) that turns hyp into ref."""
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i]
        for j, h in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h)))
        prev = cur
    return prev[-1]


def load_phrases(path: Path = PHRASES) -> dict:
    with open(path, newline="", encoding="utf-8") as f:
        return {row["id"]: row for row in csv.DictReader(f)}


def find_clips(folder: Path = AUDIO_DIR, speakers=None) -> list:
    clips = []
    for p in sorted(folder.iterdir()) if folder.is_dir() else []:
        m = CLIP.match(p.name)
        if m and (not speakers or m["speaker"].lower() in speakers):
            clips.append((p, m["speaker"].lower(), m["phrase"].lower()))
    return clips


def score(ref_text: str, hyp_text: str) -> dict:
    ref, hyp = normalize(ref_text), normalize(hyp_text)
    ref_numbers = {w for w in ref if w.isdigit() and len(w) >= 7}
    places = [a for a in AREAS if a in ref]
    return {
        "errors": word_errors(ref, hyp),
        "words": len(ref),
        "exact": ref == hyp,
        "number_ok": None if not ref_numbers else ref_numbers <= {w for w in hyp if w.isdigit()},
        "places_ok": None if not places else all(a in hyp for a in places),
    }


def vocab_options(vocab: str) -> dict:
    """The extra arguments for model.transcribe() for one --vocab choice."""
    if vocab not in VOCAB_CHOICES:
        raise ValueError(f"vocab must be one of {VOCAB_CHOICES}")
    options = {}
    if vocab in ("prompt", "both"):
        options["initial_prompt"] = PROMPT_TEXT
    if vocab in ("hotwords", "both"):
        options["hotwords"] = HOTWORDS
    return options


def evaluate(model_name: str, clips: list, phrases: dict, transcribe, vocab: str = "none") -> list:
    rows = []
    for path, speaker, phrase_id in clips:
        if phrase_id not in phrases:
            print(f"skipped {path.name}: no phrase {phrase_id} in phrases.csv")
            continue
        start = time.perf_counter()
        hyp = transcribe(path)
        seconds = time.perf_counter() - start
        ref = phrases[phrase_id]
        rows.append({"model": model_name, "vocab": vocab, "speaker": speaker, "phrase": phrase_id, "type": ref["type"],
                     "reference": ref["text"], "heard": hyp, "seconds": round(seconds, 2),
                     **score(ref["text"], hyp)})
    return rows


def rate(rows: list) -> str:
    words = sum(r["words"] for r in rows)
    return f"{100 * sum(r['errors'] for r in rows) / words:.1f}%" if words else "-"


def count(rows: list, key: str) -> str:
    seen = [r[key] for r in rows if r[key] is not None]
    return f"{sum(seen)}/{len(seen)}"


def report(model_name: str, rows: list, vocab: str = "none") -> None:
    print(f"\n=== {model_name}, vocab {vocab}: {len(rows)} clips ===")
    print(f"word error rate:     {rate(rows)}   (lower is better; 0% is perfect)")
    print(f"sentences exact:     {count(rows, 'exact')}")
    print(f"phone numbers right: {count(rows, 'number_ok')}")
    print(f"place names right:   {count(rows, 'places_ok')}")
    print(f"time per clip:       {statistics.mean(r['seconds'] for r in rows):.1f} s on average")
    for key in ("type", "speaker"):
        print(f"by {key}: " + ", ".join(f"{v} {rate([r for r in rows if r[key] == v])}"
                                        for v in sorted({r[key] for r in rows})))
    worst = sorted(rows, key=lambda r: r["errors"], reverse=True)[:5]
    print("hardest clips:")
    for r in worst:
        if r["errors"]:
            print(f"  {r['speaker']}_{r['phrase']}  said: {r['reference']}\n{'':20}heard: {r['heard']}")


def summary_line(model_name: str, vocab: str, rows: list) -> str:
    return (f"{model_name:9} {vocab:9} {rate(rows):>7} {count(rows, 'exact'):>8} {count(rows, 'number_ok'):>8} "
            f"{count(rows, 'places_ok'):>8} {statistics.mean(r['seconds'] for r in rows):>6.1f} s")


def save(model_name: str, rows: list, vocab: str = "none") -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / f"{model_name}-{vocab}.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def main() -> None:
    from faster_whisper import WhisperModel

    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=["base.en"])
    parser.add_argument("--speakers", nargs="+", default=None, help="for example: s1 s2")
    parser.add_argument("--vocab", nargs="+", default=["none"], choices=VOCAB_CHOICES)
    args = parser.parse_args()

    clips = find_clips(speakers=[s.lower() for s in args.speakers] if args.speakers else None)
    if not clips:
        raise SystemExit(f"No clips like s1_p01.m4a found in {AUDIO_DIR}")
    phrases = load_phrases()
    print(f"{len(clips)} clips from speakers: {', '.join(sorted({c[1] for c in clips}))}")

    lines = []
    for name in args.models:
        model = WhisperModel(name, device="cpu", compute_type="int8")
        for vocab in args.vocab:
            options = vocab_options(vocab)

            def transcribe(path):
                segments, _ = model.transcribe(str(path), language="en", beam_size=5, vad_filter=True, **options)
                return " ".join(s.text.strip() for s in segments)

            rows = evaluate(name, clips, phrases, transcribe, vocab)
            report(name, rows, vocab)
            print(f"saved: {save(name, rows, vocab)}")
            lines.append(summary_line(name, vocab, rows))

    print("\n=== Summary ===")
    print(f"{'model':9} {'vocab':9} {'WER':>7} {'exact':>8} {'numbers':>8} {'places':>8} {'time':>8}")
    print("\n".join(lines))


if __name__ == "__main__":
    main()