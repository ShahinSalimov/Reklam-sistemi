import numpy as np

from app.timing import find, schedule, caption_lines, snap_to_speech


def W(text):  # hər söz 0.5 s
    return [{"w": w, "s": i * 0.5, "e": i * 0.5 + 0.4} for i, w in enumerate(text.split())]


def test_azerbaijani_suffix_and_case():
    assert find(W("Bu gün ARAZ Marketdə endirim"), "araz market") == [(1.0, 1.9)]


def test_russian_inflection():
    assert find(W("оплата банковскими картами возможна"), "банковские карты") == [(0.5, 1.4)]


def test_short_token_must_be_exact():
    assert find(W("evdar qadın"), "ev") == []


def test_no_false_positive():
    assert find(W("bank krediti var"), "bank kartları") == []


def test_start_slightly_before_word_and_offset():
    out, missing = schedule([{"id": "a", "phrases": ["salon"], "offset": 0.2}], W("bizim gözəllik salonu"), 10)
    assert out[0]["start"] == 1.1 and not missing


def test_repeat_and_missing():
    items = [{"id": "a", "phrases": ["salon"], "repeat": True, "duration": 1}, {"id": "b", "phrases": ["apteka"]}]
    out, missing = schedule(items, W("salon x x x x x salon"), 10)
    assert [o["start"] for o in out] == [0, 2.9] and missing == ["b"]


def test_manual_time_clamped_to_video():
    out, _ = schedule([{"id": "a", "time": 99, "duration": 5}], [], 8)
    assert out[0]["start"] == 7.7 and out[0]["end"] == 8


def test_same_slot_never_overlaps():
    items = [{"id": str(i), "time": i, "duration": 5, "position": "left"} for i in range(3)]
    out, _ = schedule(items, [], 20)
    assert [(o["start"], o["end"]) for o in out] == [(0, 1), (1, 2), (2, 7)]


def test_caption_break_on_pause():
    words = [{"w": "a", "s": 0, "e": .2}, {"w": "b", "s": 2, "e": 2.2}]
    assert len(caption_lines(words)) == 2


def test_word_start_snaps_from_silence_to_speech():
    rate = 1000
    audio = np.zeros(5000, np.float32)
    audio[2000:3000] = 0.5  # danışıq 2.0 s-də başlayır
    words = [{"w": "a", "s": 1.1, "e": 2.4}, {"w": "b", "s": 2.5, "e": 2.9}]
    fixed = snap_to_speech(words, audio, rate)
    assert abs(fixed[0]["s"] - 2.0) < 0.05 and fixed[1]["s"] == 2.5


def test_snap_moves_word_lying_fully_in_silence():
    audio = np.zeros(5000, np.float32)
    audio[2000:3000] = 0.5
    fixed = snap_to_speech([{"w": "a", "s": 1.2, "e": 1.6}], audio, 1000)
    assert abs(fixed[0]["s"] - 2.0) < 0.05 and fixed[0]["e"] > fixed[0]["s"]
