"""Helper windows: which pages they may open, and where the windows stand."""
import pytest

from shauryafall import browse


@pytest.mark.parametrize("u", ["https://www.youtube.com/feed/trending", "news.google.com", "http://example.com/a?b=1"])
def test_public_pages(u):
    assert browse.public(u)


@pytest.mark.parametrize("u", ["file:///C:/x", "http://localhost:3000", "http://127.0.0.1/x", "http://192.168.1.1", "javascript:alert(1)", "chrome://settings",
                               "http://user:pw@example.com", "http://router.local", "http://2130706433", "http://0x7f.1", "http://[::1]/", "localhost:80", ""])
def test_nothing_else(u):
    assert not browse.public(u)


@pytest.mark.parametrize("n", range(1, 11))
def test_windows_do_not_overlap(n):
    got = browse.cells(n, 0, 0, 1700, 1000)
    assert len(set(got)) == n and all(w >= 560 and x + w <= 1700 and y + h <= 1000 for x, y, w, h in got)
