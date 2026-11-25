from scripts.voice_speed import percentile, pick


def test_pick_spreads_over_the_list():
    clips = list(range(10))
    assert pick(clips, 5) == [0, 2, 4, 6, 8]
    assert pick(clips, 20) == clips


def test_percentile():
    assert percentile([5, 1, 3, 2, 4], 0.95) == 5
    assert percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 0.5) == 5