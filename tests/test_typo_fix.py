import pytest

from app.utils.typo_fix import fix_typos


@pytest.mark.parametrize("typed,fixed", [
    ("slaon", "salon"),             # one swap in a 5-letter word: a score of exactly 0.8 must pass
    ("plmber", "plumber"),
    ("plumbnig", "plumbing"),
    ("electrcian", "electrician"),
    ("priner", "printer"),          # ordinary English words, so off-topic questions are recognised
    ("crrency", "currency"),
])
def test_typos_are_fixed(typed, fixed):
    assert fix_typos(typed) == fixed


@pytest.mark.parametrize("word", [
    "reschedule",                   # 're' + 'schedule': must not become 'schedule'
    "unblocked",                    # 'un' + 'blocked': must not become 'unlocked'
    "repainting", "plumbers", "dishwashers",
    "kalanki", "baneshwor", "jawalakhel", "shrestha", "namaste",   # places and names
])
def test_real_words_and_names_are_left_alone(word):
    assert fix_typos(word) == word
