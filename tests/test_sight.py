"""Words on the screen that Windows reports no control for: read here, clicked only while they are still there."""
from PIL import Image, ImageDraw, ImageFont

from shauryafall import sight


def drawn(*items):
    img = Image.new("RGB", (700, 200), "white")
    for text, at in items:
        ImageDraw.Draw(img).text(at, text, font=ImageFont.truetype("segoeui.ttf", 22), fill="black")
    return img


def test_reads_words_with_their_places():
    got = dict(sight.words(drawn(("Export file", (30, 40)), ("Cancel", (500, 40)))))
    if not got:                                  # a build machine may have no text reader
        return
    l, t, r, b = got["Cancel"]
    assert "Export file" in got and 480 < l < 520 and 40 <= t < b < 80


def test_far_words_are_separate():
    line = [("Save", 10, 5, 40, 18), ("as", 56, 5, 15, 18), ("Cancel", 200, 5, 60, 18)]
    assert sight.pieces(line) == [("Save as", (10, 5, 71, 23)), ("Cancel", (200, 5, 260, 23))]


def test_notices_other_words():
    a, b = drawn(("Save", (10, 10))).crop((0, 0, 70, 50)), drawn().crop((0, 0, 70, 50))
    b.paste("black", (0, 0, 70, 50))
    assert sight.same(a, a) and not sight.same(a, b)
