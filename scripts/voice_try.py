r"""Transcribes one audio file with a free Whisper model and prints the text and how long it took.

Run:  python -m scripts.voice_try path\to\clip.m4a            (uses the base.en model)
      python -m scripts.voice_try path\to\clip.m4a small.en
The first run downloads the model (a few hundred MB at most). Nothing is sent anywhere after that.
"""
import sys
import time

from faster_whisper import WhisperModel


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("Usage: python -m scripts.voice_try path\\to\\clip [tiny.en|base.en|small.en]")
    path = sys.argv[1]
    name = sys.argv[2] if len(sys.argv) > 2 else "base.en"

    start = time.perf_counter()
    model = WhisperModel(name, device="cpu", compute_type="int8")
    loaded = time.perf_counter()
    segments, info = model.transcribe(path, language="en", beam_size=5, vad_filter=True)
    text = " ".join(s.text.strip() for s in segments)      # the work happens here, while the segments are read
    done = time.perf_counter()

    print(f"model:            {name}")
    print(f"audio length:     {info.duration:.1f} s")
    print(f"model load time:  {loaded - start:.1f} s")
    print(f"transcribe time:  {done - loaded:.1f} s")
    print(f"text:             {text or '(nothing heard)'}")


if __name__ == "__main__":
    main()