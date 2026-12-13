import pytest

from app.voice.postprocess import clean


@pytest.mark.parametrize("heard,expected", [
    # a phone number said in pieces becomes one number
    ("9 8 4 1 9 5 5 4 8 3", "9841955483"),
    ("my number is 9 8 4 1 9 5 5 4 8 3.", "my number is 9841955483."),
    ("98 41 95 54 83", "9841955483"),
    ("call me on 9801 234 567", "call me on 9801234567"),
    ("+977 9 8 4 1 9 5 5 4 8 3", "+9779841955483"),
    ("977 98 41 95 54 83", "9779841955483"),
    ("nine eight four one nine five five four eight three", "9841955483"),
    # only the phone number is joined, not the number after it
    ("98 41 95 54 83, 5 pm", "9841955483, 5 pm"),
    # numbers that are not phone numbers are left alone
    ("1 2 3", "1 2 3"),
    ("1 2 3 4 5 6 7", "1 2 3 4 5 6 7"),
    ("on 12 12 2026 at 5", "on 12 12 2026 at 5"),
    ("I need 2 plumbers for 3 days", "I need 2 plumbers for 3 days"),
])
def test_phone_numbers_in_pieces(heard, expected):
    assert clean(heard) == expected


def test_known_mishearings_are_fixed():
    assert clean("I need paste control") == "I need pest control"
    assert clean("my geezer is broken") == "my geyser is broken"
