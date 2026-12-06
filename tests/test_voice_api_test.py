from scripts.voice_api_test import confusions


def row(ref, heard):
    return {"reference": ref, "heard": heard}


def test_counts_replaced_words():
    c = confusions([row("i need a plumber in thamel", "i need a plumber in tamil"),
                    row("send a plumber to thamel", "send a plumber to tamil")])
    assert c["thamel -> tamil"] == 2


def test_reports_dropped_words():
    c = confusions([row("come as soon as possible", "come as soon possible")])
    assert any("(dropped)" in k for k in c)


def test_perfect_clip_has_no_mistakes():
    assert not confusions([row("i need a plumber", "I need a plumber.")])