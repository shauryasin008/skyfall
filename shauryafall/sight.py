"""Reads the words in a screenshot on this PC, with Windows' own text reader. Nothing is sent anywhere.
For AIs that cannot look at pictures well or at all: every word on the screen gets a place the arrow can go to."""
import asyncio
import re
from concurrent.futures import ThreadPoolExecutor

from PIL import ImageChops, ImageStat

MOST = 120                                      # pieces of text; more would only slow the model down
_own = ThreadPoolExecutor(1, thread_name_prefix="reader")      # a thread of its own: the hands thread uses COM differently
_engine = None


async def _read(img):
    global _engine
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter
    if _engine is None:
        _engine = OcrEngine.try_create_from_user_profile_languages()
    if _engine is None:
        return []
    out = DataWriter()
    out.write_bytes(img.convert("RGBA").tobytes("raw", "BGRA"))
    got = await _engine.recognize_async(SoftwareBitmap.create_copy_from_buffer(out.detach_buffer(), BitmapPixelFormat.BGRA8, *img.size))
    return [[(w.text, w.bounding_rect.x, w.bounding_rect.y, w.bounding_rect.width, w.bounding_rect.height) for w in line.words] for line in got.lines]


def pieces(line):
    """One line may run across a whole toolbar: words far apart are separate things to click. [(text, (l, t, r, b))]"""
    out = []
    for text, x, y, w, h in line:
        box = (int(x), int(y), int(x + w), int(y + h))
        if out and x - out[-1][1][2] < 1.1 * max(h, out[-1][1][3] - out[-1][1][1]):
            old, b = out[-1]
            out[-1] = (f"{old} {text}", (b[0], min(b[1], box[1]), box[2], max(b[3], box[3])))
        else:
            out.append((text, box))
    return out


def words(img):
    """[(text, (left, top, right, bottom))] in the picture's own pixels; empty when this PC has no text reader."""
    try:
        lines = _own.submit(lambda: asyncio.run(_read(img))).result(6)
    except Exception as e:
        print("reading the screen:", type(e).__name__, flush=True)
        return []
    return [p for line in lines for p in pieces(line) if re.search(r"\w", p[0])]


def same(a, b):
    """Do two pictures of one spot still show the same thing? A changed highlight colour is fine, other words are not."""
    a, b = a.convert("L"), b.convert("L")
    return a.size == b.size and ImageStat.Stat(ImageChops.difference(a, b)).mean[0] < 28
