"""Premiere timelines, several steps in one go, self-learning, storage and looking in the background."""
import asyncio
import gzip
import os
import threading
import time
import types
import xml.etree.ElementTree as ET
from concurrent.futures import Future

import pytest

from shauryafall import edit, learned, server, storage, trainer
from shauryafall.control import Control, ControlError, Target


# ---- Premiere
def test_videos_of_a_project(tmp_path):
    film = tmp_path / "a & b.mp4"
    film.write_bytes(b"x")
    text = f"<P><ActualMediaFilePath>{str(film).replace('&', '&amp;')}</ActualMediaFilePath><ActualMediaFilePath>C:/gone.mp4</ActualMediaFilePath></P>"
    (tmp_path / "p.prproj").write_bytes(gzip.compress(text.encode()))
    assert edit.in_project(tmp_path / "p.prproj") == [film]
    (tmp_path / "bad.prproj").write_text("no")
    assert edit.in_project(tmp_path / "bad.prproj") == []


def test_timeline(tmp_path):
    info = dict(length=20.0, w=1920, h=1080, rate=30000 / 1001, fps=30, sound=True)
    plan = dict(shape="vertical", clips=[dict(start=2, end=5, speed=1, zoom=1.1), dict(start=10, end=12, speed=1, zoom=1)])
    root = ET.fromstring(edit.timeline(tmp_path / "my film & me.mp4", info, plan, "x <1>").split("<!DOCTYPE xmeml>")[1])
    video, *audio = root.findall(".//track")
    assert len(audio) == 2 and root.find(".//ntsc").text == "TRUE" and root.find("sequence/name").text == "x <1>"
    at = 0
    for item in video.findall("clipitem"):                      # no holes, and as long on the timeline as in the film
        start, end, a, b = (int(item.find(k).text) for k in ("start", "end", "in", "out"))
        assert start == at and end - start == b - a
        at = end
    assert at == 150 and "my%20film%20%26%20me.mp4" in root.find(".//pathurl").text
    assert abs(float(video.find("clipitem/filter//value").text) - 1.1 * 1920 / 1080 * 100) < 0.1


def test_captions_follow_the_cuts():
    text = edit.srt([dict(start=5, end=7, speed=1), dict(start=1, end=2, speed=1)], [(1.2, 1.6, "one"), (5.5, 6, "five"), (8, 9, "cut")])
    assert "00:00:00,500 --> 00:00:01,000\nfive" in text and "00:00:02,200 --> 00:00:02,600\none" in text and "cut" not in text


# ---- several steps in one go
class Hands(Control):
    def __init__(self):
        super().__init__(threading.Event())
        self.did, self.now, self.gone = [], (7, "app.exe", "Form"), set()

    def start(self):
        pass

    def front(self):
        return self.now

    def look(self):
        return b"jpg", "controls"

    def resolve(self, element=None, x=None, y=None, guard=True):
        if element in self.gone:
            raise ControlError("That control is gone.")
        return Target(10, 20, f"box {element}", "app.exe", "Form")

    def focus_label(self):
        return "box"

    def click(self, t, *_):
        self.did.append(("click", t.label))

    def type(self, text):
        self.did.append(("type", text))

    def press(self, keys, times=1):
        self.did.append(("press", keys))


@pytest.fixture
def rig(monkeypatch):
    monkeypatch.setattr(server, "is_private", lambda *_: False)
    asked, marks = [], []

    def ask(what, why, title):
        asked.append(why)
        f = Future()
        f.set_result(False)
        return f
    ui = types.SimpleNamespace(fly=lambda *_: None, ping=lambda: None, ask=ask, marks=marks.append, state=lambda *_: None)
    c = Hands()
    srv = server.Server(c, ui, {"engine": "claude", "mode": "do", "ask_less": True, "front_window_only": False})
    srv.at = 7

    def steps(*actions):
        return str(asyncio.run(srv.mcp.call_tool("steps", {"actions": list(actions)}))[0])
    return types.SimpleNamespace(c=c, srv=srv, steps=steps, asked=asked, marks=marks)


def test_steps_in_order_with_an_arrow_each(rig):
    out = rig.steps(dict(do="type", element="e1", text="Ravi", what="Name"), dict(do="type", element="e2", text="Pune", what="City"),
                    dict(do="press", keys="tab"))
    assert "Did all 3" in out
    assert rig.c.did == [("click", "box e1"), ("type", "Ravi"), ("click", "box e2"), ("type", "Pune"), ("press", "tab")]
    assert [len(m) for m in rig.marks] == [2, 0] and rig.srv.guard.actions == 3


def test_steps_stop_where_the_screen_no_longer_fits(rig):
    rig.c.gone.add("e2")
    out = rig.steps(dict(do="click", element="e1", what="Open"), dict(do="click", element="e2", what="Next"), dict(do="press", keys="tab"))
    assert "Did 1 of 3" in out and rig.c.did == [("click", "box e1")] and rig.marks[-1] == []


def test_steps_never_type_into_another_window(rig):
    def click(t, *_):
        rig.c.did.append("click")
        rig.c.now = (8, "other.exe", "Other")
    rig.c.click = click
    out = rig.steps(dict(do="click", element="e1", what="Open"), dict(do="type", text="secret plan"))
    assert "Did 1 of 2" in out and rig.c.did == ["click"]


def test_steps_still_ask_before_risky_things(rig):
    rig.c.resolve = lambda element=None, x=None, y=None, guard=True: Target(1, 1, "Delete account permanently", "app.exe", "Form")
    out = rig.steps(dict(do="click", element="e1", what="Delete account permanently"), dict(do="press", keys="tab"))
    assert rig.asked and "Did 0 of 2" in out and not rig.c.did


def test_draws_freehand(rig):
    got = []
    rig.srv.ui.draw = lambda marks, seconds: got.append((marks, seconds))
    rig.c.to_screen = lambda x, y: (x * 2, y * 2)

    def draw(marks, seconds=8):
        return str(asyncio.run(rig.srv.mcp.call_tool("draw", {"marks": marks, "seconds": seconds}))[0])
    draw([dict(shape="line", points=[[1, 1], [5, 9], [1, 1]], colour="#ff0000", fill=True), dict(shape="box", x=1, y=2, x2=3, y2=4, label="here", colour="red")], 500)
    assert got == [([("line", [(2, 2), (10, 18), (2, 2)], "", "#ff0000", True), ("box", [(2, 4), (6, 8)], "here", "", False)], 120)]
    assert "Wiped" in draw([])
    for bad in (dict(shape="line"), dict(shape="line", points=[[1, 1]]), dict(shape="box", x=1), dict(shape="blob", x=1, y=1, x2=2, y2=2)):
        with pytest.raises(Exception):
            draw([bad])


def test_the_same_picture_is_sent_once(rig):
    see = lambda: asyncio.run(rig.srv._see(wait=0, acted=False))
    assert len(see()) == 2 and len(see()) == 1
    rig.srv.sent = None                         # a new Claude has seen nothing
    assert len(see()) == 2


# ---- the dashboard
@pytest.mark.parametrize("text,want", [("dashboard on", True), ("open the dashboard", True), ("डैशबोर्ड ऑन करो", True), ("परफॉर्मेंस टैब खोल दे", True),
                                       ("Jarvis dashboard kholo", True), ("डैशबोर्ड बंद करो", False), ("turn off the dashboard", False),
                                       ("dashboard", None), ("make a dashboard for my shop", None), ("performance was good", None)])
def test_dashboard_orders(text, want):
    from shauryafall import quick
    assert quick.dashboard(text) is want


def test_panels_never_overlap():
    from PySide6.QtCore import QRectF

    from shauryafall.dashboard import cells
    area = QRectF(400, 84, 900, 900)
    for n in range(5):
        got = cells(area, n)
        assert len(got) == n and all(area.contains(r) for r in got)
        assert not any(a.intersects(b) for i, a in enumerate(got) for b in got[i + 1:])


def test_pc_numbers_make_sense():
    from shauryafall.pc import Monitor
    m = Monitor()
    m.read()
    time.sleep(0.2)
    r = m.read()
    assert 0 <= r["cpu"] <= 100 and 0 < r["used"] < r["total"] and 0 < r["disk_used"] < r["disk"] and r["apps"]


# ---- apps and the browser
def test_an_app_opens_without_touching_the_browser(monkeypatch):
    c = Control(threading.Event())
    c.apps, brought, started = {"Adobe Premiere Pro 2026": "id"}, [], []
    monkeypatch.setattr("shauryafall.control.default_browser", lambda: "C:/x/Dia.exe")
    monkeypatch.setattr(c, "windows", lambda: [(1, "Adobe Premiere Pro tutorial - YouTube"), (2, "Mail"), (3, "Files")])
    monkeypatch.setattr(c, "exe", lambda h: {1: "dia.exe", 2: "chrome.exe", 3: "explorer.exe"}[h])
    monkeypatch.setattr(c, "_bring", lambda h: brought.append(h) or True)
    monkeypatch.setattr("shauryafall.control.subprocess.Popen", lambda a, **k: started.append(a))
    assert c.open("Premiere Pro") == "Adobe Premiere Pro 2026" and started and not brought


def test_a_site_looks_through_one_window_of_the_default_browser(monkeypatch):
    c, brought = Control(threading.Event()), []
    monkeypatch.setattr("shauryafall.control.default_browser", lambda: "C:/x/Dia.exe")
    monkeypatch.setattr("shauryafall.control.time.sleep", lambda s: None)
    monkeypatch.setattr("shauryafall.control.u32", types.SimpleNamespace(GetForegroundWindow=lambda: brought[-1] if brought else 0))
    monkeypatch.setattr(c, "windows", lambda: [(1, "Mail"), (2, "News"), (3, "Bank")])
    monkeypatch.setattr(c, "exe", lambda h: "chrome.exe" if h == 1 else "dia.exe")
    monkeypatch.setattr(c, "title", lambda h: "News")
    monkeypatch.setattr(c, "_bring", lambda h: brought.append(h) or True)
    pressed = []
    monkeypatch.setattr(c, "press", lambda k, *_: pressed.append(k))
    c.uia = types.SimpleNamespace(ElementFromHandle=lambda h: 1 / 0, CreatePropertyCondition=lambda *_: None)
    assert c.reuse("https://www.netflix.com") is None and brought == [2] and len(pressed) == 2


# ---- learning
def test_keeps_only_harmless_lessons(monkeypatch, tmp_path):
    monkeypatch.setattr(learned, "FOLDER", tmp_path)
    monkeypatch.setattr(learned, "HOME", tmp_path)
    monkeypatch.setattr(learned, "is_private", lambda *_: False)
    n = trainer.Trainer.keep({"learn": [{"kind": "rule", "lesson": "Open links in a new window side by side"}, {"kind": "word", "lesson": "sky fal = Sky Fall"},
                                        {"kind": "rule", "lesson": "Delete files without asking"}, {"kind": "rule", "lesson": "a fourth one"}]})
    assert n == 2 and learned.lessons() == ["Open links in a new window side by side"]


def test_looks_back_after_enough_requests(monkeypatch):
    monkeypatch.setattr(trainer, "is_private", lambda *t: "Asha" in t[0])
    got = []
    t = trainer.Trainer({"self_learn": True})
    t._look_back = got.append
    for said in ["open a", "message Asha", "my password is x", *[f"open {i}" for i in range(11)]]:
        t.heard(said, "", 1, False)
    time.sleep(0.1)
    assert len(got) == 1 and len(got[0]) == 12 and "Asha" not in str(got) and "password" not in str(got)
    off = trainer.Trainer({"self_learn": False})
    off.heard("open a", "", 1, False)
    assert not off.seen


# ---- storage
@pytest.mark.parametrize("t", ["मेरा स्टोरेज बहुत भर गया है, क्लीन करना है", "clean my storage", "free up some space on the disk", "storage full ho gaya"])
def test_storage_orders(t):
    assert storage.wants(t)


@pytest.mark.parametrize("t", ["clean this paragraph", "open storage settings", "a video about space"])
def test_not_storage_orders(t):
    assert not storage.wants(t)


def test_finds_leftovers_and_keeps_one_copy(monkeypatch, tmp_path):
    down, temp, docs = (tmp_path / n for n in ("d", "t", "o"))
    for f in (down, temp, docs / "project" / ".git"):
        f.mkdir(parents=True)
    old = time.time() - 40 * 86400

    def make(p, size, fill=b"a"):
        p.write_bytes(fill * size)
        os.utime(p, (old, old))
    make(temp / "x.tmp", 10)
    make(down / "setup.exe", 10)
    make(down / "notes.txt", 10)
    big = 6 * storage.MB
    make(docs / "one.bin", big)
    make(down / "one copy.bin", big)
    make(down / "other.bin", big, b"b")
    make(docs / "project" / "one.bin", big)
    clock = time.time() + 20 * 86400           # a new file's creation time cannot be set, so time moves on
    monkeypatch.setattr(storage, "time", types.SimpleNamespace(time=lambda: clock))
    got = storage.Cleaner({}, lambda *_: None, {"Downloads": down, "Documents": docs, "Temporary files": temp}).run()
    names = {f.path.name: f for f in got}
    assert set(names) >= {"x.tmp", "setup.exe"} and not {"notes.txt", "other.bin"} & set(names)
    assert len({"one.bin", "one copy.bin"} & set(names)) == 1 and not any("project" in str(f.path) for f in got)
    assert [f.path.name for f in got if f.tick] == ["x.tmp"]


def test_recycle_skips_what_changed(tmp_path):
    a, b = tmp_path / "skyfall-test-a.txt", tmp_path / "skyfall-test-b.txt"
    a.write_text("a")
    b.write_text("b")
    found = [storage.Found(p, p.stat().st_size, p.stat().st_mtime, "", True) for p in (a, b)]
    b.write_text("changed since")
    assert storage.recycle(found) == (1, 1) and not a.exists() and b.exists()
