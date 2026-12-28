"""Video editing: the orders, the plan's limits, and a real render of a small made-up video."""
from fractions import Fraction

import numpy as np
import pytest

from shauryafall import edit, quick


@pytest.mark.parametrize("t", ["edit this video", "ये है मेरी वीडियो, इसको एडिट कर दो", "meri video edit karo", "please edit my video and add captions"])
def test_orders(t):
    assert edit.wants(t)


@pytest.mark.parametrize("t", ["how to edit a video", "open the video", "edit this document", "video एडिट मत करो", "I was editing a video yesterday"])
def test_not_orders(t):
    assert not edit.wants(t)


def test_order_after_showing_the_video():
    assert edit.wants("इसको एडिट कर दो", "video") and not edit.wants("इसको एडिट कर दो")


def test_plan_is_kept_in_range():
    p = edit.checked({"look": "x", "shape": 5, "clips": [{"start": -4, "end": 99, "speed": 50, "zoom": "nan"}, {"start": 3, "end": 2}]}, 10)
    assert p["look"] == "none" and p["shape"] == "keep"
    assert p["clips"] == [dict(start=0, end=10, speed=2, zoom=1, fade=False, effect="none")]
    with pytest.raises(ValueError):
        edit.checked({"clips": []}, 10)


def test_text_cannot_carry_codes():
    s = edit.subtitles(dict(start=0, end=2, speed=1), [(0, 1, "{\\p1}hi")], (640, 360))
    assert "{" not in s.split("[Events]")[1] and "hi" in s


@pytest.fixture(scope="module")
def film(tmp_path_factory):
    """8 s, 30 fps: brightness rises with time; the sound is silent, then a tone from 4 s on."""
    import av
    f = tmp_path_factory.mktemp("v") / "film.mp4"
    with av.open(str(f), "w") as c:
        v, a = c.add_stream("libx264", rate=30), c.add_stream("aac", rate=48000, layout="stereo")
        v.width, v.height, v.pix_fmt = 640, 360, "yuv420p"
        for i in range(240):
            c.mux(v.encode(av.VideoFrame.from_ndarray(np.full((360, 640, 3), i, "uint8"), format="rgb24")))
        c.mux(v.encode(None))
        t = np.arange(8 * 48000) / 48000
        s = np.where(t >= 4, 0.5 * np.sin(2 * np.pi * 440 * t), 0).astype("float32")
        for k in range(0, len(s), 1024):
            fr = av.AudioFrame.from_ndarray(np.ascontiguousarray(np.stack([s[k:k + 1024]] * 2)), format="fltp", layout="stereo")
            fr.sample_rate, fr.pts, fr.time_base = 48000, k, Fraction(1, 48000)
            c.mux(a.encode(fr))
        c.mux(a.encode(None))
    return f


def read(path):
    import av
    with av.open(str(path)) as c:
        light = [float(f.to_ndarray(format="gray").mean()) for f in c.decode(video=0)]
    with av.open(str(path)) as c:
        sound = np.concatenate([f.to_ndarray()[0] for f in c.decode(audio=0)])
    with av.open(str(path)) as c:
        times = [p.dts for p in c.demux(video=0) if p.dts is not None]
        return light, sound, (c.streams.video[0].width, c.streams.video[0].height), times


@pytest.mark.parametrize("cursors", ["multi", "single"])
def test_render(film, tmp_path, cursors):
    said = []
    e = edit.Editor({"cursors": cursors}, lambda n, w: said.append((n, w)), film)
    assert len(e.crew) == (10 if cursors == "multi" else 1) and len({c for _, c in e.crew}) == len(e.crew)
    plan = edit.checked({"shape": "vertical", "clips": [{"start": 5, "end": 7}, {"start": 1, "end": 3, "speed": 2, "zoom": 1.2}]}, 8)
    light, sound, size, times = read(e.render(plan, [], tmp_path))
    assert size == (1080, 1920) and len(light) == 90 and times == sorted(set(times))
    assert abs(light[0] - 150) < 5 and abs(light[59] - 209) < 5 and abs(light[60] - 30) < 5 and abs(light[89] - 88) < 6
    assert np.abs(np.diff(light[:60]) - 1).max() < 2.5                   # no picture lost or repeated where parts meet
    assert np.abs(sound[24000:90000]).max() > 0.3 and np.abs(sound[100000:140000]).max() < 0.05
    if cursors == "multi":
        assert len({n for n, _ in said}) > 1


def test_captions_look_and_fade_render(film, tmp_path):
    e = edit.Editor({}, lambda *_: None, film)
    words = [(0.2, 0.8, "hello"), (0.8, 1.4, "दुनिया")]
    for look in edit.LOOKS:
        plan = edit.checked({"look": look, "captions": True, "title": "नमस्ते", "clips": [{"start": 0, "end": 2, "fade": True}]}, 8)
        (tmp_path / "bare").mkdir(exist_ok=True)
        light, *_ = read(e.render(plan, words, tmp_path))
        bare, *_ = read(e.render({**plan, "captions": False, "title": ""}, [], tmp_path / "bare"))
        assert len(light) == 60 and light[20] > bare[20] + 0.5          # the words are on the picture


def test_stop(film, tmp_path):
    e = edit.Editor({}, lambda *_: e.stop(), film)
    with pytest.raises(edit.Stopped):
        e.render(edit.checked({"clips": [{"start": 0, "end": 8}]}, 8), [], tmp_path)
    assert not list(tmp_path.iterdir())


def test_only_opening_needs_no_model():
    assert quick.only_opens("व्हाट्सएप खोल के", ["whatsapp"]) and quick.only_opens("open YouTube", ["youtube"])
    assert not quick.only_opens("open YouTube and play a song", ["youtube"]) and not quick.only_opens("WhatsApp खोलो", [])


def test_chat_opens_before_the_message_is_said():
    c, got = quick.Cutter(), []
    words = "व्हाट्सएप खोल के रवि को मैसेज करो कि कल मिलते हैं".split()
    for i in range(1, len(words) + 1):
        if p := c.part(" ".join(words[:i])):
            got.append((i, p))
    assert [p for _, p in got] == ["व्हाट्सएप खोल के", "रवि को मैसेज"] and got[1][0] <= 7
    assert c.final(" ".join(words)) == "करो कि कल मिलते हैं"


def test_cursor_choice():
    assert quick.cursors("multi cursor") == "multi" and quick.cursors("सिंगल कर्सर कर दो") == "single" and not quick.cursors("open cursor")


def test_whole_crew_with_sound_repair_music_and_effects(film, tmp_path, monkeypatch):
    """Everything but Claude: every worker has work, the sound stays in step with the picture, and speech stays in front."""
    said = []
    e = edit.Editor({"cursors": "multi"}, lambda n, w: said.append((n, w)), film)
    monkeypatch.setattr(edit.sounds, "library", lambda: [])
    plan = {"clean": True, "music": "upbeat", "clips": [{"start": 1, "end": 3}, {"start": 3, "end": 6, "effect": "hit"}]}
    monkeypatch.setattr(e, "_plan", lambda *_: edit.checked(plan, 8))
    render, e.premiere = e.render, True
    monkeypatch.setattr(e, "render", lambda p, w: render(p, w, tmp_path))
    out = e.run("make it lively")
    light, sound, *_ = read(out)
    assert len(light) == 150 and abs(len(sound) / 48000 - 5) < 0.05 and np.abs(sound).max() <= 1
    assert {n for n, _ in said} == set(range(len(e.crew)))
    assert np.abs(sound[24000:90000]).max() > 0.05                      # music where the film was silent
    assert e.extra.exists() and "Music and effects" in e.made[0].read_text("utf-8")


def test_repaired_sound_is_cleaner_and_not_late(tmp_path):
    import threading
    n = 48000 * 6
    t, rng = np.arange(n) / 48000, np.random.default_rng(0)
    on = np.sin(2 * np.pi * 1.7 * t) > 0.3
    speech = on * 0.15 * np.convolve(rng.normal(0, 1, n), np.ones(12) / 3.5, "same")
    x = speech + 0.004 * rng.normal(0, 1, n) + 0.05 * np.sin(2 * np.pi * 40 * t)
    edit.sounds.save(tmp_path / "a.wav", np.stack([x, x]))
    y = edit.sounds.load(edit.sounds.clean(tmp_path / "a.wav", tmp_path / "b.wav", threading.Event()), 10)[0]
    assert abs(len(y) - n) < 100
    m = min(n, len(y))
    c = np.fft.irfft(np.fft.rfft(y[:m]) * np.conj(np.fft.rfft(speech[:m])))
    late = int(np.argmax(c))
    assert min(late, m - late) < 240                                    # under 5 ms
    assert y[:m][~on[:m]].std() / y[:m][on[:m]].std() < 0.6 * x[~on].std() / x[on].std()


def test_music_and_effects():
    for mood in edit.sounds.MOODS:
        x = edit.sounds.music(mood, 7.5)
        assert x.shape == (2, 360000) and 0.3 < np.abs(x).max() <= 0.81 and np.isfinite(x).all()
    for kind in edit.sounds.EFFECTS:
        x, lead = edit.sounds.effect(kind)
        assert np.abs(x).max() <= 1 and 0 <= lead <= x.shape[1]


def test_own_song_only_when_named():
    from pathlib import Path
    files = [Path("a/Night Drive.mp3"), Path("b/x.mp3")]
    assert edit.sounds.named(files, "edit it with night drive please") == files[0] and not edit.sounds.named(files, "edit it")
