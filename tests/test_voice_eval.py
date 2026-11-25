import pytest

from scripts.voice_eval import HOTWORDS, PROMPT_TEXT, find_clips, normalize, score, vocab_options, word_errors


def test_normalize_ignores_case_and_punctuation():
    assert normalize("What services do you offer?") == ["what", "services", "do", "you", "offer"]


def test_normalize_joins_split_phone_numbers():
    assert normalize("call me on 9801 234 567.") == ["call", "me", "on", "9801234567"]
    assert normalize("my number is 98,012,345") == ["my", "number", "is", "98012345"]


def test_normalize_turns_spoken_digits_into_a_number():
    assert normalize("nine eight zero one two three four five six seven")[0] == "9801234567"


def test_one_lakh_is_not_turned_into_a_digit():
    assert normalize("below one lakh") == ["below", "one", "lakh"]


def test_word_errors():
    assert word_errors(["a", "b", "c"], ["a", "b", "c"]) == 0
    assert word_errors(["a", "b", "c"], ["a", "x", "c"]) == 1       # one wrong word
    assert word_errors(["a", "b", "c"], ["a", "c"]) == 1            # one missing word
    assert word_errors(["a", "b"], ["a", "b", "c"]) == 1            # one extra word
    assert word_errors([], ["a"]) == 1


def test_score_checks_number_and_place():
    s = score("i need a plumber in baneshwor, my number is 9801234567",
              "I need a plumber in Banesur. My number is 98 01 234 567")
    assert s["number_ok"] is True
    assert s["places_ok"] is False
    assert s["errors"] == 1 and not s["exact"]


def test_score_without_a_number_or_place():
    s = score("what services do you offer", "What services do you offer?")
    assert s["exact"] and s["number_ok"] is None and s["places_ok"] is None


def test_find_clips_uses_the_file_names(tmp_path):
    for name in ("s1_p01.m4a", "s2_p15.wav", "notes.txt", "bad.m4a", "s1_p1.m4a"):
        (tmp_path / name).write_text("x")
    clips = find_clips(tmp_path)
    assert [(c[1], c[2]) for c in clips] == [("s1", "p01"), ("s2", "p15")]
    assert [c[1] for c in find_clips(tmp_path, speakers=["s2"])] == ["s2"]


def test_1_lakh_and_one_lakh_count_the_same():
    assert normalize("below 1 lakh") == normalize("below one lakh")
    assert normalize("call 1 person")[1] == "1"            # only before "lakh"


def test_vocab_options():
    assert vocab_options("none") == {}
    assert vocab_options("prompt") == {"initial_prompt": PROMPT_TEXT}
    assert vocab_options("hotwords") == {"hotwords": HOTWORDS}
    assert vocab_options("both") == {"initial_prompt": PROMPT_TEXT, "hotwords": HOTWORDS}
    with pytest.raises(ValueError):
        vocab_options("other")


def test_word_lists_contain_the_areas():
    assert "Baneshwor" in PROMPT_TEXT and "Koteshwor" in HOTWORDS