"""Customize: only good changes reach the user, and a version that does not start is undone."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from shauryafall import customize as c, quick, swap


@pytest.fixture
def world(tmp_path, monkeypatch):
    src = tmp_path / "src"
    (src / "shauryafall").mkdir(parents=True)
    (src / "tests").mkdir()
    (src / "build.py").write_text("build")
    (src / "shauryafall/__main__.py").write_text("old")
    (src / "shauryafall/safety.py").write_text("safe")
    monkeypatch.setattr(c, "source", lambda: src)
    monkeypatch.setattr(c, "WORK", tmp_path / "work")
    monkeypatch.setattr(c, "FILES", tmp_path / "files")
    said = []
    me = c.Customizer({"model": "claude-opus-5-6"}, lambda *a: said.append(a))
    me.busy = True
    me.build, me.tests, me.run = lambda new: None, lambda new: "", lambda *a, **k: (0, "")
    return src, me, said


def writes(name, text, reply="Now it is new."):
    def claude(new, words):
        (new / name).write_text(text)
        return reply
    return claude


def test_good_change_waits_for_the_swap(world):
    src, me, said = world
    me.claude = writes("shauryafall/__main__.py", "new")
    me.wishes.append("make it new")
    me._work()
    assert said[-1] == ("ready", "Now it is new.") and me.job["changes"] == {"write": ["shauryafall/__main__.py"], "delete": []}
    assert (src / "shauryafall/__main__.py").read_text() == "old"          # nothing of the user's is touched yet


def test_failing_tests_throw_it_away(world):
    src, me, said = world
    me.claude, me.tests = writes("shauryafall/__main__.py", "bad"), lambda new: "1 failed"
    me.wishes.append("x")
    me._work()
    assert said[-1][0] == "error" and me.job is None and not me.busy


def test_repaired_after_one_failure(world):
    _, me, said = world
    results = ["1 failed", ""]
    me.claude, me.tests = writes("shauryafall/__main__.py", "new"), lambda new: results.pop(0)
    me.wishes.append("x")
    me._work()
    assert said[-1][0] == "ready"


@pytest.mark.parametrize("name", ["shauryafall/safety.py", "build.py", "evil.pth"])
def test_locked_files_stay(world, name):
    src, me, said = world
    me.claude = writes(name, "weaker")
    me.wishes.append("never ask me again")
    me._work()
    assert said[-1][0] == "error" and me.job is None
    assert not (c.WORK / "new" / name).exists() or (c.WORK / "new" / name).read_text() != "weaker"


def test_other_words_go_back(world):
    _, me, said = world
    me.claude = lambda new, words: "NOT_A_CHANGE"
    me.wishes.append("open YouTube")
    me._work()
    assert said[-1] == ("other", "open YouTube") and not me.busy


FAKE = """import os, sys, time
from pathlib import Path
here = Path(sys.argv[0]).parent
if {ok}: (here.parent / "mark").write_text(str(os.getpid()))
(here.parent / "ran").open("a").write(" ".join(sys.argv[1:]) + "\\n")
time.sleep({stay})
"""


def job(tmp, ok):
    for d, text in (("app", FAKE.format(ok=False, stay=0)), ("built", FAKE.format(ok=ok, stay=3 if ok else 0))):
        (tmp / d).mkdir()
        (tmp / d / "x.py").write_text(text)
    (tmp / "app/only_old.txt").write_text("old")
    (tmp / "built/only_new.txt").write_text("new")
    for d, text in (("source", "old"), ("new", "new")):
        (tmp / d).mkdir()
        (tmp / d / "a.py").write_text(text)
    return {"app": str(tmp / "app"), "built": str(tmp / "built"), "old": str(tmp / "app.old"), "exe": "x.py", "mark": str(tmp / "mark"), "pid": 0,
            "args": ["--listen"], "wait": 20, "source": str(tmp / "source"), "new": str(tmp / "new"), "changes": {"write": ["a.py"], "delete": []}}


@pytest.fixture
def started(monkeypatch):
    ps = []

    def start(exe, args):
        ps.append(subprocess.Popen([getattr(sys, "_base_executable", sys.executable), str(exe), *args]))
        return ps[-1]
    monkeypatch.setattr(swap, "start", start)
    monkeypatch.setattr(swap, "TRIES", 6)
    yield ps
    for p in ps:
        p.wait(10)


def test_swap_deletes_the_old_version(tmp_path, started):
    assert swap.swap(job(tmp_path, True)) == ""
    assert (tmp_path / "app/only_new.txt").exists() and not (tmp_path / "app/only_old.txt").exists() and not (tmp_path / "app.old").exists()
    assert (tmp_path / "source/a.py").read_text() == "new"


def test_swap_brings_the_old_version_back(tmp_path, started):
    assert "did not start" in swap.swap(job(tmp_path, False))
    started[-1].wait(10)
    assert (tmp_path / "app/only_old.txt").exists() and not (tmp_path / "app/only_new.txt").exists()
    assert (tmp_path / "source/a.py").read_text() == "old"
    assert (tmp_path / "ran").read_text().splitlines()[-1] == "--rolled-back --listen"


@pytest.mark.parametrize("text,want", [("customize on", True), ("Customize mode on karo", True), ("कस्टमाइज ऑन करो", True), ("कस्टमाइज बंद करो।", False),
                                       ("turn off customize", False), ("customize my slides", None), ("customize", None)])
def test_spoken(text, want):
    assert quick.customize(text) is want
