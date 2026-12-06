r"""Finds how many areas fit in the speech model's prompt.

Whisper keeps only the last 223 tokens of the prompt and silently drops the start if it is longer, so the prompt must
stay below that. This loads the model's own tokenizer, counts, and prints the number to put in
app\voice\vocabulary.py as PROMPT_AREA_COUNT.

Run:  python -m scripts.prompt_budget
"""
import argparse

from faster_whisper import WhisperModel

from app import config
from app.voice import vocabulary

LIMIT = 223


def tokens(tokenizer, text: str) -> int:
    return len(tokenizer.encode(" " + text, add_special_tokens=False).ids)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--margin", type=int, default=15, help="tokens to keep free")
    args = parser.parse_args()

    model = WhisperModel(config.VOICE_MODEL, device="cpu", compute_type="int8")
    tok = model.hf_tokenizer
    total = len(vocabulary.PROMPT_AREAS)
    print(f"model {config.VOICE_MODEL}, limit {LIMIT} tokens, keeping {args.margin} free")
    print(f"current setting: PROMPT_AREA_COUNT = {vocabulary.PROMPT_AREA_COUNT} "
          f"-> {tokens(tok, vocabulary.build_prompt())} tokens")
    best = 0
    for n in range(total + 1):
        if tokens(tok, vocabulary.build_prompt(n)) <= LIMIT - args.margin:
            best = n
    print(f"all {total} areas would need {tokens(tok, vocabulary.build_prompt(total))} tokens")
    print(f"\nSet PROMPT_AREA_COUNT = {best}   ({tokens(tok, vocabulary.build_prompt(best))} tokens)")
    if best < total:
        print("Left out of the prompt (still fixed by the text clean-up): " + ", ".join(vocabulary.PROMPT_AREAS[best:]))


if __name__ == "__main__":
    main()